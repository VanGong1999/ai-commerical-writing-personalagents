import {pairedCalls} from "@xiezuomanju/domain/tool-call-causality";
import {artifactTextSource} from './artifactReadPages.js';
import {normalizeToolName} from './toolNames.js';
import {ledgerTextSource} from './ledgerReadCache.js';
import {payoffLedgerAction} from '@xiezuomanju/agent-runtime';

const bytes=value=>Buffer.byteLength(typeof value==='string'?value:JSON.stringify(value),'utf8');
const reads=new Set(['kb_read','memory_get','bible_read','fs_read','payoff_ledger_read','payoff_ledger','artifact_list']);
const integer=value=>Number.isSafeInteger(value)&&value>=0;
export const rawTextSource=(scope,path)=>JSON.stringify([path.startsWith('/memories/')?'memory':'vfs',...scope,path]);
const profile=page=>JSON.stringify([page.sourceId,page.contentHash,page.authorizationVersion??null,page.offsetUnit]);

function view(data,{sourceId,start,end,text,entryIndex,packet=data}){
  if(typeof sourceId!=='string'||!/^[a-f0-9]{64}$/.test(data.contentHash||'')||
     !['unicode_codepoint','UTF-16'].includes(data.offsetUnit)||!integer(start)||!integer(end)||end<start)return null;
  const segments=typeof text==='string'?[{offset:start,endCharOffset:end,text}]:data.textSegments || [];
  if(!Array.isArray(segments))return null;
  let cursor=start;
  const normalized={sourceId,contentHash:data.contentHash,authorizationVersion:data.authorizationVersion,
    offsetUnit:data.offsetUnit,offset:start,endCharOffset:end};
  const literals=[];
  for(const segment of segments){
    if(!segment||!integer(segment.offset)||!integer(segment.endCharOffset)||segment.offset<cursor||
       segment.endCharOffset> end||segment.endCharOffset<segment.offset||typeof segment.text!=='string'||
       (data.offsetUnit==='UTF-16'?segment.text.length:[...segment.text].length)!==segment.endCharOffset-segment.offset)return null;
    if(segment.endCharOffset>segment.offset)literals.push({...normalized,offset:segment.offset,endCharOffset:segment.endCharOffset,text:segment.text});
    cursor=segment.endCharOffset;
  }
  let required=[];
  if(data.repeated){
    const ids=[...new Set([data.previousToolCallId,...(Array.isArray(data.previousToolCallIds)?data.previousToolCallIds:[])].filter(id=>typeof id==='string'&&id))];
    if(end>start&&!ids.length)return null;
    required=[{start,end,ids}];
  }else if(data.sparse){
    if(!Array.isArray(data.reusedRanges))return null;
    for(const ref of data.reusedRanges){
      if(!ref||!integer(ref.offset)||!integer(ref.endCharOffset)||ref.offset<start||ref.endCharOffset>end||
         ref.endCharOffset<=ref.offset||typeof ref.previousToolCallId!=='string'||!ref.previousToolCallId)return null;
      required.push({start:ref.offset,end:ref.endCharOffset,ids:[ref.previousToolCallId]});
    }
  }
  if(typeof text!=='string'&&!literals.length&&!required.length)return null;
  return {profile:profile(normalized),normalized,literals,required,entryIndex,packet};
}

function views(name,data,scope,args){
  if(name==='artifact_list'){
    if(!Array.isArray(data.artifacts))return [];
    return data.artifacts.flatMap(row=>{
      if(!row||typeof row.id!=='string'||!Number.isSafeInteger(row.version)||row.version<1)return [];
      return ['markdown','json'].flatMap(field=>{
        const packet=row.bodyCoverage?.[field];
        if(!packet||packet.offsetUnit!=='UTF-16'||packet.sourceId!==artifactTextSource(scope,row,field))return [];
        const key=field==='markdown'?'bodyMarkdown':'bodyJsonText';
        const text=typeof row[key]==='string'?row[key]:field==='json'&&Object.hasOwn(row,'bodyJson')?JSON.stringify(row.bodyJson):undefined;
        const result=view(packet,{sourceId:packet.sourceId,start:packet.offset,end:packet.end,text,packet});
        return result?[result]:[];
      });
    });
  }
  if(name==='kb_read'){
    const result=view(data,{sourceId:data.sourceId,start:data.offset,end:data.endCharOffset,text:data.text});
    return result?[result]:[];
  }
  if(['memory_get','bible_read','fs_read'].includes(name)){
    if(typeof data.path!=='string'||name==='fs_read'&&data.contentFormat!=='raw')return [];
    const result=view(data,{sourceId:rawTextSource(scope,data.path),start:data.charOffset,end:data.endCharOffset,text:data.content});
    return result?[result]:[];
  }
  if(['payoff_ledger_read','payoff_ledger'].includes(name)){
    if(name==='payoff_ledger'&&!['load','audit'].includes(payoffLedgerAction(args)))return [];
    if(typeof data.path!=='string'||!Array.isArray(data.entries))return [];
    return data.entries.flatMap(entry=>{
      if(!entry||!integer(entry.entryIndex))return [];
      const result=view({...entry,contentHash:data.contentHash,authorizationVersion:data.authorizationVersion,
        offsetUnit:data.offsetUnit},{sourceId:ledgerTextSource(scope,data.path,entry),
        start:entry.textCharOffset,end:entry.endTextCharOffset,text:entry.text,entryIndex:entry.entryIndex,packet:entry});
      return result?[result]:[];
    });
  }
  return [];
}

function hasReference(packet){
  return packet&&typeof packet==='object'&&(
    packet.repeated&&(typeof packet.previousToolCallId==='string'||Array.isArray(packet.previousToolCallIds))||
    packet.sparse&&Array.isArray(packet.reusedRanges)&&packet.reusedRanges.length>0);
}

/** Causal read frames only; excerpts, summaries and ambiguous IDs cannot seed. */
export function nativeReadFrames(messages,scope){
  let pending=new Map(),group=-1;
  const frames=[],validReceipts=new Set(pairedCalls(messages).map(pair=>pair[2]));
  for(let index=0;index<messages.length;index++){
    const message=messages[index];
    if(message.role==='assistant'&&Array.isArray(message.tool_calls)){
      pending=new Map();group=index;
      for(const call of message.tool_calls){
        try{
          let name=normalizeToolName(call.function?.name),args=call.function?.arguments || {};
          if(typeof args==='string')args=JSON.parse(args);
          if(!args||typeof args!=='object'||Array.isArray(args))continue;
          if(name==='tool_invoke'){
            if(typeof args.name!=='string')continue;
            name=normalizeToolName(args.name);args=args.args || {};
            if(typeof args==='string')args=JSON.parse(args);
            if(!args||typeof args!=='object'||Array.isArray(args))continue;
          }
          pending.set(call.id,{name,args});
        }catch{/* Invalid arguments do not prove an executed read. */}
      }
    }else if(message.role==='tool'){
      const id=message.tool_call_id,call=pending.get(id);pending.delete(id);
      if(!call||typeof id!=='string'||!id)continue;
      if(message.failedRead)continue;
      if(!reads.has(call.name)||typeof message.content!=='string'||bytes(message.content)>8192)continue;
      if(call.name==='payoff_ledger'&&!['load','audit'].includes(payoffLedgerAction(call.args)))continue;
      try{
        const data=JSON.parse(message.content);
        if(!data||typeof data!=='object'||Array.isArray(data))continue;
        if(data.error!=='read_evidence_compacted'&&(data.error||data.ok===false||data.isError))continue;
        const decoded=views(call.name,data,scope,call.args);
        const refs=[data,...(Array.isArray(data.entries)?data.entries:[]),
          ...(Array.isArray(data.artifacts)?data.artifacts.flatMap(row=>Object.values(row?.bodyCoverage||{})):[])].filter(hasReference);
        const unprovenReference=refs.some(packet=>!decoded.some(v=>v.packet===packet));
        if(decoded.length||refs.length||data.error==='read_evidence_compacted')
          frames.push({id,index,group,message,data,views:decoded,unprovenReference});
      }catch{/* Truncated tool JSON must be reread, never restored as coverage. */}
    }else pending=new Map();
  }
  return frames.map(frame=>({...frame,ambiguous:!validReceipts.has(frame.index)}));
}

function covered(required,records){
  let cursor=required.start;
  for(const record of records.filter(r=>required.ids.includes(r.id)).sort((a,b)=>a.start-b.start)){
    if(record.start>cursor)break;
    cursor=Math.max(cursor,record.end);
    if(cursor>=required.end)return true;
  }
  return cursor>=required.end;
}

/** Adjust only the model view. Same-batch parallel reads may refer forward. */
function verifyOnce(messages,scope){
  const frames=nativeReadFrames(messages,scope),literal=frames.filter(frame=>!frame.ambiguous).flatMap(frame=>frame.views.flatMap(v=>
    v.literals.map(page=>({id:frame.id,group:frame.group,profile:v.profile,start:page.offset,end:page.endCharOffset}))));
  const changed=new Map();
  for(const frame of frames){
    if(frame.data.error==='read_evidence_compacted')continue;
    const missing=frame.views.flatMap(v=>v.required.filter(ref=>!covered(ref,literal.filter(old=>
      old.group<=frame.group&&old.profile===v.profile))).map(ref=>({...ref,...(v.entryIndex!==undefined?{entryIndex:v.entryIndex}:{})})));
    if(frame.unprovenReference)missing.push({reason:'unversioned_or_invalid_reference'});
    if(!missing.length)continue;
    let data={...frame.data,ok:false,error:'read_evidence_compacted',needsReread:true,repeated:false,
      readComplete:false,complete:false,missingReadEvidence:missing,
      next:'先前正文已离开本次模型上下文，不能视为完整阅读；用同一路径/条目和范围加reread=true恢复原文。'};
    if(bytes(data)>8192)delete data.missingReadEvidence;
    if(bytes(data)>8192)data={ok:false,error:'read_evidence_compacted',needsReread:true,complete:false,
      next:'原文已离开上下文；按本次工具调用的路径/条目和范围加reread=true重新读取。'};
    changed.set(frame.index,{...frame.message,content:JSON.stringify(data)});
  }
  return changed.size?messages.map((message,index)=>changed.get(index)||message):messages;
}

export function verifyNativeReadReferences(messages,scope){
  let current=messages;
  // Dropping a near-budget sparse packet can remove its new literal segments.
  // Settle dependent references against the final view, not an earlier pass.
  for(let pass=0;pass<=messages.length;pass++){
    const next=verifyOnce(current,scope);
    if(next===current)return current;
    current=next;
  }
  return current;
}
