import {Badge} from '@xiezuomanju/ui';
import type {RunStepItem} from '../../api/client';
import {buildDelegationTree} from './delegationTree';
import {BranchRetryButton} from './BranchRetryButton';

const LABELS:Record<string,string> = {running:'执行中',paused:'随父任务暂停',succeeded:'已完成',failed:'失败',cancelled:'已取消',
  unconfirmed:'结果未核验',withheld:'结果未接收',stale:'授权版本已变更'};

export function DelegationTree({steps,runId,status,revision,jobId}:{steps:RunStepItem[];runId:string;status?:string;revision?:unknown;jobId?:string|null}) {
  const nodes = buildDelegationTree(steps,runId,{status,revision});
  if (!nodes.length) return null;
  return <section aria-label="子任务分支" className="panel" style={{padding:12,overflowWrap:'anywhere'}}>
    <strong>子任务分支</strong>
    <p className="faint">按委派顺序展示。未核验或未接收的结果需要先检查执行证据。</p>
    <ol style={{listStyle:'none',padding:0}}>
      {nodes.map(node=><li key={node.runId} style={{marginLeft:Math.min(node.depth-1,5)*16,marginTop:8}}>
        <details>
          <summary>
            <Badge tone={node.status==='succeeded'?'ok':node.status==='failed'?'fail':'warn'}>{LABELS[node.status] || node.status}</Badge>{' '}
            {node.inputIndex!==null?`分支 ${node.inputIndex+1} · `:''}
            {node.task.slice(0,120) || node.agentId || '历史子任务'} · {node.required?'必需':'可选'} · 第 {node.attempt} 次尝试
          </summary>
          {node.reason?<p>{node.reason}</p>:null}
          {node.task.length>120?<pre style={{whiteSpace:'pre-wrap'}}>{node.task}</pre>:null}
          {node.errorCode?<p>失败类型：<code>{node.errorCode}</code></p>:null}
          {node.orphan?<p>上级记录不完整，请核查完整轨迹。</p>:null}
          <p className="faint">执行：{node.runId}</p>
          {node.branchId?<p className="faint">分支：{node.branchId}</p>:null}
          {node.artifacts.length?<ul aria-label="分支产物">{node.artifacts.map(a=><li key={a.id}>{a.id}{a.version!==null?` · 版本 ${a.version}`:' · 版本未记录'}</li>)}</ul>:null}
          {node.evidenceStepId?<a href={`#run-step-${node.evidenceStepId}`}>定位执行证据</a>:null}
          {jobId&&['failed','dead','cancelled'].includes(status || '')&&node.depth===1&&node.branchId&&['failed','cancelled'].includes(node.status)?<BranchRetryButton
            jobId={jobId} runId={runId} branchId={node.branchId} childRunId={node.runId}/>:null}
        </details>
      </li>)}
    </ol>
  </section>;
}
