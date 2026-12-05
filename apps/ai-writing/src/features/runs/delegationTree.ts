import type {RunStepItem} from '../../api/client';

export type DelegationNode = {
  runId:string; parentRunId:string; branchId:string; delegationId:string;
  inputIndex:number|null; attempt:number; task:string; agentId:string; required:boolean;
  status:string; errorCode:string; reason:string; depth:number; orphan:boolean;
  evidenceStepId:string; artifacts:Array<{id:string;version:number|null}>;
};
const TERMINAL = new Set(['succeeded','completed','done','failed','error','dead','cancelled','canceled']);
const text = (value:unknown) => typeof value === 'string' ? value : '';
type Row = {admission?:RunStepItem; outcome?:RunStepItem; first:number; parent:string; child:string};

export function buildDelegationTree(steps:RunStepItem[], rootRunId:string,
  root:{status?:string;revision?:unknown} = {}):DelegationNode[] {
  const rows = new Map<string,Row>();
  for (const step of [...steps].sort((a,b)=>a.seq-b.seq)) {
    if (step.kind !== 'subagent') continue;
    const p = step.payload || {};
    const parent = text(p.spawning_run_id || p.parent_run_id);
    const child = text(p.spawned_run_id || p.child_run_id);
    if (!parent || !child || parent === child || child === rootRunId) continue;
    const row = rows.get(child) || {first:step.seq,parent,child};
    if (row.parent !== parent) continue;
    if (p.phase === 'admitted') row.admission = step;
    if (typeof p.status === 'string') row.outcome = step;
    rows.set(child,row);
  }
  const children = new Map<string,Array<{node:DelegationNode;first:number}>>();
  for (const row of rows.values()) {
    const a = row.admission?.payload || {};
    const o = row.outcome?.payload || {};
    const p = {...a,...o};
    const stale = row.parent === rootRunId && (a.parentSteerRevision ?? null) !== (root.revision ?? null);
    const status = stale ? 'stale' : o.withheld === true ? 'withheld' : text(o.status) ||
      (TERMINAL.has(root.status || '') ? 'unconfirmed' : root.status === 'paused' ? 'paused' : 'running');
    const versions = p.outputVersions && typeof p.outputVersions === 'object' ? p.outputVersions as Record<string,unknown> : {};
    const node:DelegationNode = {
      runId:row.child,parentRunId:row.parent,branchId:text(p.branchId),delegationId:text(p.delegationId),
      inputIndex:typeof p.inputIndex === 'number' && Number.isInteger(p.inputIndex) ? p.inputIndex : null,
      attempt:typeof p.attempt === 'number' && p.attempt > 0 ? p.attempt : 1,
      task:text(p.task),agentId:text(p.agent_id || p.agentId),required:a.required !== false && p.required !== false,
      status,errorCode:text(p.errorCode || p.error_code),reason:text(p.exitReason || p.reason),depth:1,orphan:false,
      evidenceStepId:(row.outcome || row.admission)?.id || '',
      artifacts:Array.isArray(p.artifact_ids) ? [...new Set(p.artifact_ids.filter((id):id is string=>typeof id === 'string'))].map(id=>({
        id,version:typeof versions[id] === 'number' ? versions[id] as number : null,
      })) : [],
    };
    const siblings = children.get(row.parent) || [];
    siblings.push({node,first:row.first}); children.set(row.parent,siblings);
  }
  // Plan order wins over completion order. Different plans retain admission order.
  for (const siblings of children.values()) {
    const starts = new Map<string,number>();
    for (const {node,first} of siblings) if(node.delegationId) starts.set(node.delegationId,Math.min(starts.get(node.delegationId) ?? first,first));
    siblings.sort((a,b)=>a.node.delegationId && a.node.delegationId === b.node.delegationId
      ? (a.node.inputIndex ?? a.first)-(b.node.inputIndex ?? b.first) || a.first-b.first
      : (starts.get(a.node.delegationId) ?? a.first)-(starts.get(b.node.delegationId) ?? b.first) || a.first-b.first);
  }
  const result:DelegationNode[] = [];
  const visited = new Set<string>();
  const visit = (parent:string,depth:number,orphan:boolean,inheritedStatus?:string) => {
    for (const {node} of children.get(parent) || []) {
      if (visited.has(node.runId)) continue;
      visited.add(node.runId);
      const status = inheritedStatus === 'stale' || inheritedStatus === 'withheld' ? inheritedStatus
        : orphan && node.status === 'succeeded' ? 'unconfirmed' : node.status;
      result.push({...node,status,depth,orphan});
      if (depth < 32) visit(node.runId,depth+1,orphan,status);
    }
  };
  visit(rootRunId,1,false);
  // Preserve incomplete and malformed historical evidence without recursive cycles.
  for (const row of rows.values()) if (!visited.has(row.child)) visit(row.parent,1,true);
  return result;
}

export function deliveryWarnings(steps:RunStepItem[],rootRunId:string,root:{status?:string;revision?:unknown}={}) {
 if(!['succeeded','completed','done'].includes(root.status || ''))return [];
 const latest=[...steps].sort((a,b)=>b.seq-a.seq).find(s=>s.kind==='receipt'&&!s.payload?.child_run_id);
 const result=latest?.payload?.terminalResult as {runId?:unknown;status?:unknown;steerRevision?:unknown;optionalChildFailures?:unknown}|undefined;
 if(result?.runId!==rootRunId || result.status!=='succeeded' || (result.steerRevision ?? null)!==(root.revision ?? null) || !Array.isArray(result.optionalChildFailures))return [];
 const seen=new Set<string>(),warnings:Array<{runId:string;errorCode:string;reason:string}>=[];
 for(const value of result.optionalChildFailures){
  if(!value || typeof value!=='object' || Array.isArray(value))continue;
  const warning=value as Record<string,unknown>;
  if(typeof warning.runId!=='string' || !warning.runId || seen.has(warning.runId))continue;
  seen.add(warning.runId);
  warnings.push({runId:warning.runId,errorCode:text(warning.errorCode),reason:text(warning.exitReason)});
 }
 return warnings;
}
