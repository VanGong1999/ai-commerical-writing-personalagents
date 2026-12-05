import {createHash} from 'node:crypto';

const bytes=value=>Buffer.byteLength(JSON.stringify(value),'utf8');
export const artifactTextSource=(scope,row,field)=>JSON.stringify(['artifact',scope,row.id,row.version,field]);
export const artifactTextHash=text=>createHash('sha256').update(text).digest('hex');

/** Build first, fit the complete envelope, then register evidence. Never skip rows. */
export function boundedArtifactPacket(build,count,bodyLimit,{hasBodies=true}={}){
  const full=build(count,bodyLimit);
  if(bytes(full)<=8192)return full;
  const minimum=hasBodies?2:bodyLimit;
  let low=0,high=count;
  while(low<high){
    const middle=Math.ceil((low+high)/2);
    if(bytes(build(middle,minimum))<=8192)low=middle;else high=middle-1;
  }
  if(low>0){
    const take=low;
    low=minimum;high=bodyLimit;
    while(low<high){
      const middle=Math.ceil((low+high)/2);
      if(bytes(build(take,middle))<=8192)low=middle;else high=middle-1;
    }
    const result=build(take,low);
    if(bytes(result)<=8192)return result;
  }
  return {ok:false,error:'artifact_page_budget_exceeded',
    next:'单条稿件元数据超出读取预算；请缩短标题或元数据，再用精确 artifactId 和 bodyField 定向读取。'};
}

const reuseFields=['repeated','sparse','previousToolCallId','previousToolCallIds','textSegments','reusedRanges','overlapChars','newChars','next'];
/** Only replace field text, keeping fresh receipts and exact field pagination. */
export function reuseArtifactPacket(page,cache,id,params){
  if(bytes(page)>8192)throw Error('artifact_read_budget_exceeded');
  let changed=false;
  const artifacts=page.artifacts?.map(row=>{
    const result={...row,bodyCoverage:{...row.bodyCoverage}};
    for(const field of ['markdown','json']){
      const coverage=row.bodyCoverage?.[field];
      const key=field==='markdown'?'bodyMarkdown':'bodyJsonText';
      const text=typeof row[key]==='string'?row[key]:field==='json'&&Object.hasOwn(row,'bodyJson')?JSON.stringify(row.bodyJson):undefined;
      if(!coverage||typeof text!=='string')continue;
      const cached=cache({sourceId:coverage.sourceId,contentHash:coverage.contentHash,
        authorizationVersion:coverage.authorizationVersion,offsetUnit:coverage.offsetUnit,
        offset:coverage.offset,endCharOffset:coverage.end,text},id,params);
      if(typeof cached.text==='string')continue;
      changed=true;
      delete result[key];
      if(field==='json')delete result.bodyJson;
      result.bodyCoverage[field]={...coverage};
      for(const key of reuseFields)if(cached[key]!==undefined)result.bodyCoverage[field][key]=cached[key];
    }
    return result;
  });
  if(!changed)return page;
  const result={...page,artifacts,artifactTextReuse:true};
  // Original bodies are a superset of newly registered literals on fallback.
  return bytes(result)<bytes(page)&&bytes(result)<=8192?result:page;
}
