import {pairedCalls} from "@xiezuomanju/domain/tool-call-causality";
import {payoffLedgerAction} from '@xiezuomanju/agent-runtime';
import {createHash} from 'node:crypto';
import {nativeReadFrames} from './nativeReadContext.js';
import {normalizeToolName} from './toolNames.js';

const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const object=value=>value&&typeof value==='object'&&!Array.isArray(value);
const searches=new Set(['kb_search','memory_search','memory_grep','fs_grep','fs_find','memory_list','artifact_list']);
function target(name,args){
  name=normalizeToolName(name);
  if(!object(args))return null;
  if(name==='tool_invoke'){
    name=normalizeToolName(args.name);args=args.args || {};
    if(typeof args==='string'){try{args=JSON.parse(args);}catch{return null;}}
    if(!object(args)||name==='tool_invoke')return null;
  }
  return {name,args};
}
function causalResults(messages){
  const results=[];
  for(const [declaration,callIndex,receipt] of pairedCalls(messages)){
    const call=messages[declaration].tool_calls[callIndex],message=messages[receipt];
    if(message.failedRead)continue;
    try{
      const args=typeof call.function?.arguments==='string'?JSON.parse(call.function.arguments):call.function?.arguments || {};
      if(object(args))results.push({name:call.function?.name,args,id:call.id,text:message.content});
    }catch{/* Invalid arguments cannot prove a read. */}
  }
  return results;
}

function candidates(name,args,data){
  if(!searches.has(name))return null;
  if(name==='memory_grep'&&Array.isArray(data.files)){
    if(!data.files.every(file=>object(file)&&Array.isArray(file.matches)&&file.matches.every(object)))return null;
    return data.files.flatMap(file=>file.matches.map(match=>({...match,path:file.path})));
  }
  if(name==='memory_list'&&Array.isArray(data.files))return data.files;
  if(name==='fs_find'&&Array.isArray(data.paths))return data.paths;
  if(name==='artifact_list'&&Array.isArray(data.artifacts)){
    if(!data.artifacts.every(object))return null;
    return data.artifacts.flatMap(row=>Array.isArray(row.matches)?row.matches.filter(object).map(match=>({...match,id:row.id,version:row.version})):[row]);
  }
  if(Array.isArray(data))return data;
  if(Array.isArray(data.hits))return data.hits;
  return null;
}
function locator(value,depth=0){
  if(value===undefined||value===null||typeof value==='string'||typeof value==='boolean'||typeof value==='number')return value;
  if(depth>=4)throw Error('unmeasured_locator');
  if(Array.isArray(value)){
    if(value.length>32)throw Error('unmeasured_locator');
    return value.map(item=>locator(item,depth+1));
  }
  const keys=Object.keys(value).sort();
  if(keys.length>32)throw Error('unmeasured_locator');
  return Object.fromEntries(keys.map(key=>[key,locator(value[key],depth+1)]));
}
function candidateIdentities(row){
  if(typeof row==='string')return [['path',row]];
  if(!object(row))return [];
  const source=row.docId ?? row.sourceId ?? row.path ?? row.id;
  if(typeof source!=='string'||!source)return [];
  const base=[source,row.source,row.version,row.contentHash,row.updatedAt,row.field];
  // snippets is authoritative; snippet/position are only a first-item mirror.
  if(Array.isArray(row.snippets)&&row.snippets.some(item=>object(item)&&typeof item.text==='string'))
    return row.snippets.filter(item=>object(item)&&typeof item.text==='string').map(item=>
      [...base,locator(item.locator),item.text]);
  return [[...base,row.offset,row.endOffset,row.charOffset,row.endCharOffset,row.line,row.column,
    locator(row.position),locator(row.locator),row.readHint?.offset,row.readHint?.expectedHash,
    row.text,row.snippet,row.preview]];
}

const emptyHint='连续读取/检索没有新增证据。核对来源、索引就绪和版本，改用短唯一词或请作者指定章节；空结果不能证明原文不存在。不要原样重复查找。';
const repeatedHint='当前同版本范围没有新增原文。复用已有引用，改读未覆盖范围/章节；原文已压缩时用 reread=true恢复。全文校对按实际next游标分块，不要原样重复读取。';
export const readAdvancesWork=progress=>Boolean(progress&&(progress.newUnits>0||progress.newCandidates>0||progress.status==='intentional_reread'));

/** A bounded, model-visible evidence diagnostic. It never stops or replays tools. */
export function createReadProgressTracker(scope){
  const coverage=new Map(),groups=new Map(),seenCandidates=new Set();
  const capped=(map,key,value)=>{
    map.delete(key);map.set(key,value);
    while(map.size>128)map.delete(map.keys().next().value);
  };
  function inspect(rawName,rawArgs,text,id){
    const call=target(rawName,rawArgs);
    if(!call||typeof text!=='string'||Buffer.byteLength(text,'utf8')>65536)return null;
    const {name,args}=call;
    if(name==='payoff_ledger'&&!['load','audit'].includes(payoffLedgerAction(args)))return null;
    let data;
    try{data=JSON.parse(text);}catch{return null;}
    if((!object(data)&&!Array.isArray(data))||data.error||data.isError||data.ok===false)return null;
    const pair=[{role:'assistant',tool_calls:[{id,function:{name,arguments:JSON.stringify(args)}}]},
      {role:'tool',tool_call_id:id,content:text}];
    const frame=nativeReadFrames(pair,scope)[0];
    let key,newUnits=0,totalUnits=0,newCandidates=0,empty=false,units=[];
    if(frame?.views.length){
      const profiles=[...new Set(frame.views.map(view=>view.profile))].sort();
      key=digest(['read',profiles]);
      units=[...new Set(frame.views.map(view=>view.normalized.offsetUnit))];
      for(const view of frame.views){
        totalUnits+=view.normalized.endCharOffset-view.normalized.offset;
        let ranges=coverage.get(view.profile) || [];
        for(const literal of view.literals){
          let cursor=literal.offset,already=0;
          for(const [start,end] of ranges){
            if(end<=cursor||start>=literal.endCharOffset)continue;
            already+=Math.max(0,Math.min(end,literal.endCharOffset)-Math.max(start,cursor));
            cursor=Math.max(cursor,end);
          }
          newUnits+=literal.endCharOffset-literal.offset-already;
          const merged=[];
          for(const interval of [...ranges,[literal.offset,literal.endCharOffset]].sort((a,b)=>a[0]-b[0])){
            const last=merged.at(-1);
            if(last&&interval[0]<=last[1])last[1]=Math.max(last[1],interval[1]);else merged.push([...interval]);
          }
          ranges=merged.slice(-256);
        }
        capped(coverage,view.profile,ranges);
      }
      empty=totalUnits===0;
    }else{
      // Ledger emptiness has no per-entry views, but is still an exact read.
      if(['payoff_ledger_read','payoff_ledger'].includes(name)&&Array.isArray(data.entries)&&data.entries.length===0&&typeof data.contentHash==='string'){
        key=digest(['ledger-empty',scope,data.path,data.contentHash,args.entryId,args.entryIndex,args.status,args.overdueOnly]);empty=true;
      }else{
        const rows=candidates(name,args,data);
        if(rows===null||rows.length===0&&data.errors?.length)return null;
        const family=['memory_search','memory_grep'].includes(name)?'memory_search':name;
        key=digest(['lookup',scope,family,args.path,args.category,args.type,args.artifactId,args.bodyField]);
        // Candidate identity is independent of lookup filters and result order.
        const identities=rows.flatMap(candidateIdentities).map(identity=>digest(['candidate',scope,family,identity]));
        if(rows.length>0&&!identities.length)return null;
        const state=groups.get(key) || {streak:0};
        for(const candidate of identities){
          if(!seenCandidates.has(candidate)){newCandidates++;seenCandidates.add(candidate);}
        }
        while(seenCandidates.size>2048)seenCandidates.delete(seenCandidates.values().next().value);
        capped(groups,key,state);empty=rows.length===0;
      }
    }
    const state=groups.get(key) || {streak:0};
    const intentional=args.reread===true&&Boolean(frame?.views.some(view=>view.literals.some(literal=>literal.endCharOffset>literal.offset)));
    const advancing=newUnits>0||newCandidates>0;
    state.streak=advancing||intentional?0:state.streak+1;capped(groups,key,state);
    return {schema:'read-progress-v1',scopeKey:key,status:intentional?'intentional_reread':empty?'empty':advancing?'new_evidence':'no_new_evidence',
      newUnits,totalUnits,newCandidates,offsetUnits:units,noNewStreak:state.streak,
      ...(state.streak>=3&&state.streak%3===0?{hint:empty?emptyHint:repeatedHint}:{})};
  }
  function observe(...args){
    try{return inspect(...args);}catch{return null;} // Diagnostics must not fail a completed tool.
  }
  return {observe,restore(messages){coverage.clear();groups.clear();seenCandidates.clear();for(const row of causalResults(messages))observe(row.name,row.args,row.text,row.id);}};
}
