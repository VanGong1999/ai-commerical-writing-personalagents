import {createHash} from 'node:crypto';
import {nativeReadFrames} from './nativeReadContext.js';

export function promptBudgetLimit(agent,configured=process.env.AGENT_MAX_PROMPT_TOKENS) {
 const value=configured===undefined||configured==='' ? (agent?.doneContract?.length>4?350000:400000) : Number(configured);
 if(!Number.isSafeInteger(value)||value<0)throw Object.assign(Error('累计输入预算配置无效，请设置非负整数。'),{code:'INVALID_PROMPT_BUDGET',retryable:false});
 return value;
}
export function budgetWarning({used,limit,turn,maxTurns}) {
 const reason=Number.isFinite(limit)&&limit>=0&&used>=limit*.8 ? 'prompt_budget'
  : Number.isFinite(maxTurns)&&maxTurns-turn<=2 ? 'turn_budget' : null;
 if(!reason)return null;
 return {reason,message:{role:'system',content:'【预算收尾】本任务接近输入预算或回合上限。优先核对已有交付及剩余验收；不要扩展任务或无必要地重复读取。无法完整完成时，明确已完成内容、实际读取范围、未覆盖/未验收部分及下一步；未知范围保持未知。只按原任务保存必要内容，不为收尾额外创建稿件，不把部分结果称为全部完成。'}};
}
const hash=value=>createHash('sha256').update(value).digest('hex');
function mergeRanges(ranges) {
 const out=[];
 for(const [start,end] of ranges.sort((a,b)=>a[0]-b[0])) {
  const last=out.at(-1);
  if(last&&start<=last[1])last[1]=Math.max(last[1],end);else out.push([start,end]);
 }
 return out;
}
export function budgetHandoff({runId,reason,phase,used,limit,turn,maxTurns,messages=[],scope,artifacts}) {
 const sources=new Map();
 for(const frame of nativeReadFrames(messages,scope))if(!frame.ambiguous)for(const view of frame.views) {
  if(!view.literals.length)continue;
  const sourceKey=hash(view.profile),key=sourceKey+':'+frame.id;
  const source=sources.get(key)||{sourceKey,toolCallId:frame.id,contentHash:view.normalized.contentHash,
   offsetUnit:view.normalized.offsetUnit,ranges:[],...(typeof frame.data.path==='string'&&frame.data.path.length<=512?{path:frame.data.path}:{})};
  source.ranges=mergeRanges([...source.ranges,...view.literals.map(page=>[page.offset,page.endCharOffset])]);
  if(source.ranges.length>16){source.ranges=source.ranges.slice(-16);source.truncated=true;}
  sources.set(key,source);
  if(sources.size>128)sources.delete(sources.keys().next().value);
 }
 const metadata=(Array.isArray(artifacts)?artifacts:[]).filter(row=>typeof row?.id==='string'&&row.id.length<=200&&
  Number.isSafeInteger(row.version)&&row.version>=1&&typeof row.type==='string'&&row.type.length<=80)
  .map(row=>({id:row.id,version:row.version,type:row.type}));
 const result={version:1,runId,phase,reason,complete:false,
  message:'已保存阶段交接；读取范围仅是当前可观察证据，未覆盖范围与剩余验收尚未确认。最终交付状态以验收回执为准。',
  budget:{unit:'weighted_prompt_units',used,limit,turn,maxTurns,turnLimitScope:'attempt',promptLimitScope:'run'},
  artifactState:Array.isArray(artifacts)?'observed_versions_only':'unavailable',artifacts:metadata.slice(0,32),
  coverage:{scope:'current_visible_literal_ranges',uncovered:'unknown',sources:[...sources.values()].slice(-32),
   truncated:sources.size>32||[...sources.values()].some(row=>row.truncated)},
  next:'先核对已保存产物及版本和原始工具回执，再为未覆盖范围建立更小的新任务；不得直接重放写入或用本交接替代验收。'};
 if(metadata.length>32)result.artifactsTruncated=true;
 return boundBudgetHandoff(result);
}

export function boundBudgetHandoff(payload) {
 const result={...payload,coverage:{...payload.coverage,sources:[...(payload.coverage?.sources || [])]},artifacts:[...(payload.artifacts || [])]};
 while(Buffer.byteLength(JSON.stringify(result),'utf8')>8192&&(result.coverage.sources.length||result.artifacts.length)) {
  if(result.coverage.sources.length){result.coverage.sources.shift();result.coverage.truncated=true;}
  else{result.artifacts.pop();result.artifactsTruncated=true;}
 }
 if(Buffer.byteLength(JSON.stringify(result),'utf8')>8192)
  throw Object.assign(Error('阶段交接标识超过大小上限，已停止写入。'),{code:'BUDGET_HANDOFF_TOO_LARGE',retryable:false});
 return result;
}

export function previousBudgetHandoff(steps,runId) {
 return steps.findLast(step=>step.kind==='budget_handoff'&&step.payload?.runId===runId&&
  !step.payload.recoveryBoundary&&(!step.payload.child_run_id||step.payload.child_run_id===runId));
}
