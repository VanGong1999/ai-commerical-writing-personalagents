import {createHash} from 'node:crypto';
const size=value=>Buffer.byteLength(JSON.stringify(value),'utf8');
const next='复用前次同版本覆盖区间；正文已压缩时传 reread=true。';

/** Per-run references; callers must fetch and recheck authorization/version first. */
export function createReadPageCache(limit=128) {
  const pages=new Map(),ranges=[];
  return (page,id,{reread=false}={})=>{
    const {text,...metadata}=page;
    if(typeof text==='string'&&typeof page.sourceId==='string'&&/^[a-f0-9]{64}$/.test(page.contentHash || '')&&
       ['unicode_codepoint','UTF-16'].includes(page.offsetUnit)&&Number.isSafeInteger(page.offset)&&page.offset>=0&&
       Number.isSafeInteger(page.endCharOffset)&&page.endCharOffset>page.offset&&(page.offsetUnit==='UTF-16'?text.length:[...text].length)===page.endCharOffset-page.offset){
      const source=JSON.stringify([page.sourceId,page.contentHash,page.authorizationVersion ?? null,page.offsetUnit]);
      const records=ranges.filter(r=>r.source===source&&r.start<page.endCharOffset&&r.end>page.offset);
      const intervals=records.map(r=>[Math.max(r.start,page.offset),Math.min(r.end,page.endCharOffset)]).sort((a,b)=>a[0]-b[0]);
      let overlap=0,last=page.offset;
      for(const [start,end] of intervals){overlap+=Math.max(0,end-Math.max(start,last));last=Math.max(last,end);}
      if(!reread&&overlap===page.endCharOffset-page.offset){
        const single=[...records].reverse().find(r=>r.start<=page.offset&&r.end>=page.endCharOffset);
        const refs=single?[single]:records;
        const previousToolCallIds=[...new Set(refs.map(r=>r.id))];
        const result={...metadata,repeated:true,previousToolCallId:previousToolCallIds[0],
          ...(previousToolCallIds.length>1?{previousToolCallIds}:{}),next};
        // Very small pages can cost less than a verbose list of references.
        if(size(result)<size(page)&&size(result)<=8192)return result;
      }
      if(!reread&&overlap>0&&overlap<page.endCharOffset-page.offset){
        const gaps=[],reusedRanges=[];
        let cursor=page.offset;
        for(const record of [...records].sort((a,b)=>a.start-b.start||b.end-a.end)){
          const start=Math.max(page.offset,record.start),end=Math.min(page.endCharOffset,record.end);
          if(end<=cursor)continue;
          if(start>cursor)gaps.push([cursor,start]);
          reusedRanges.push({offset:Math.max(cursor,start),endCharOffset:end,previousToolCallId:record.id});
          cursor=end;
        }
        if(cursor<page.endCharOffset)gaps.push([cursor,page.endCharOffset]);
        const chars=page.offsetUnit==='UTF-16'?text.split(''):[...text];
        const textSegments=gaps.map(([start,end])=>({offset:start,endCharOffset:end,
          text:chars.slice(start-page.offset,end-page.offset).join('')}));
        const result={...metadata,sparse:true,textSegments,reusedRanges,
          overlapChars:overlap,newChars:page.endCharOffset-page.offset-overlap,next};
        if(size(result)<size(page)&&size(result)<=8192){
          // Only newly delivered text belongs to this call. Covered spans must
          // keep pointing at the earlier call that actually supplied them.
          for(const [start,end] of gaps)ranges.push({source,start,end,id});
          while(ranges.length>limit)ranges.shift();
          return result;
        }
      }
      ranges.push({source,start:page.offset,end:page.endCharOffset,id});
      if(ranges.length>limit)ranges.shift();
      const result={...page,overlapChars:overlap,newChars:page.endCharOffset-page.offset-overlap};
      return size(result)<=8192?result:page;
    }
    if(typeof text==='string')return page;
    const key=createHash('sha256').update(JSON.stringify(page)).digest('hex');
    const previous=pages.get(key);
    if(!previous||reread)pages.set(key,id);
    if(pages.size>limit)pages.delete(pages.keys().next().value);
    if(!previous||reread)return page;
    const {content,text:rawText,entries,overdue,...rest}=page;
    return {...rest,repeated:true,previousToolCallId:previous,
      next:'复用前次同版本同范围结果；若前次正文已压缩，使用相同查询并传 reread=true。'};
  };
}
