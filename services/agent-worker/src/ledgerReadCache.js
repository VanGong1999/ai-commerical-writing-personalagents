import {createReadPageCache} from './readPageCache.js';

const bytes=value=>Buffer.byteLength(JSON.stringify(value),'utf8');
const reuseFields=['repeated','sparse','previousToolCallId','previousToolCallIds','textSegments','reusedRanges','overlapChars','newChars','next'];
export const ledgerTextSource=(scope,path,entry)=>JSON.stringify(['ledger',scope,path,entry.entryIndex,entry.id??null]);

/** Only entry text is reused; episode-dependent statistics always stay fresh. */
export function createLedgerReadCache(scope,limit=128,sharedTextCache){
  const legacy=createReadPageCache(limit),textCache=sharedTextCache || createReadPageCache(limit);
  return (page,id,params={})=>{
    if(bytes(page)>8192)throw new Error('ledger_read_budget_exceeded');
    if(typeof page.path!=='string'||!/^[a-f0-9]{64}$/.test(page.contentHash||'')||
       page.offsetUnit!=='unicode_codepoint'||!Array.isArray(page.entries)){
      const result=legacy(page,id,params);
      return bytes(result)<=8192?result:page;
    }
    let changed=false;
    const entries=page.entries.map(entry=>{
      if(!Number.isSafeInteger(entry.entryIndex)||entry.entryIndex<0||typeof entry.text!=='string'||
         !Number.isSafeInteger(entry.textCharOffset)||entry.textCharOffset<0||
         !Number.isSafeInteger(entry.endTextCharOffset)||entry.endTextCharOffset<=entry.textCharOffset||
         [...entry.text].length!==entry.endTextCharOffset-entry.textCharOffset)return entry;
      const cached=textCache({sourceId:ledgerTextSource(scope,page.path,entry),
        contentHash:page.contentHash,authorizationVersion:page.authorizationVersion,
        offsetUnit:'unicode_codepoint',offset:entry.textCharOffset,endCharOffset:entry.endTextCharOffset,
        text:entry.text},id,params);
      if(typeof cached.text==='string')return entry;
      const {text,...metadata}=entry;
      const result={...metadata};
      for(const key of reuseFields)if(cached[key]!==undefined)result[key]=cached[key];
      changed=true;
      return result;
    });
    if(!changed)return page;
    const result={...page,entries,entryTextReuse:true};
    // On fallback the original page contains every newly registered text span.
    // Extra body delivery only underuses the cache; it cannot create false proof.
    return bytes(result)<bytes(page)&&bytes(result)<=8192?result:page;
  };
}
