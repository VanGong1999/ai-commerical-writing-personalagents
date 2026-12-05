import {useRef,useState} from 'react';
import {useQueryClient} from '@tanstack/react-query';
import {Button,Modal,toast} from '@xiezuomanju/ui';
import {api,type BranchRetryContext,type BranchRetryRequest} from '../../api/client';

export function BranchRetryButton({jobId,runId,branchId,childRunId}:{jobId:string;runId:string;branchId:string;childRunId:string}) {
  const cache=useQueryClient();
  const [open,setOpen]=useState(false),[pending,setPending]=useState(false),[error,setError]=useState('');
  const [context,setContext]=useState<BranchRetryContext|null>(null);
  const [reviewed,setReviewed]=useState(false);
  const request=useRef<BranchRetryRequest|null>(null);
  const branch=context?.branches.find(b=>b.branchId===branchId && b.sourceChildRunId===childRunId);
  async function refresh() {
    setPending(true);setError('');setContext(null);request.current=null;setReviewed(false);
    try {setContext(await api.getBranchRetryContext(jobId));}
    catch(e){setError(e instanceof Error?e.message:String(e));}
    finally {setPending(false);}
  }
  async function submit() {
    if (!request.current) {
      if (!branch || !context || (!branch.eligible && !(branch.resumeEligible&&reviewed))) return;
      request.current={requestId:crypto.randomUUID(),branchId,sourceChildRunId:childRunId,
        expectedOutcomeId:branch.expectedOutcomeId,expectedLeaseVersion:context.expectedLeaseVersion,
        ...(branch.resumeEligible ? {retainedArtifactVersions:branch.retainedArtifactVersions} : {})};
    }
    setPending(true);setError('');
    try {
      await api.retryBranchJob(jobId,request.current);
      await Promise.all([['taskGroups'],['instances'],['jobs'],['run',runId],['runReplay',runId]].map(queryKey=>cache.invalidateQueries({queryKey})));
      request.current=null;setOpen(false);toast.ok(branch?.resumeEligible?'已提交候选恢复，沿用已有稿件继续修订和校验':'已提交所选分支重试，其他成功分支保留');
    } catch(e){setError(e instanceof Error?e.message:String(e));}
    finally {setPending(false);}
  }
  return <>
    <Button size="sm" onClick={()=>{setOpen(true);void refresh();}}>只重试此分支</Button>
    <Modal open={open} title={branch?.resumeEligible?'沿用已有候选并恢复分支':'重试选中的失败分支'} description="只执行这个分支，保留其他成功分支。父任务仍需重新验收。"
      onOpenChange={value=>{if(!pending)setOpen(value);}}>
      {pending&&!context?<p>核对任务状态与来源版本…</p>:null}
      {branch?<p style={{whiteSpace:'pre-wrap'}}>{branch.task}</p>:null}
      {context&&!branch?<p>此分支已有后续尝试，请刷新任务轨迹。</p>:null}
      {branch&&!branch.eligible?<p>{branch.reason}</p>:null}
      {branch?.retainedArtifacts?.length?<ul aria-label="已保留产物">{branch.retainedArtifacts.map(a=><li key={a.id}>
        {a.title||a.id} · 版本 {a.version} · <a href={`/projects/${encodeURIComponent(a.projectId)}`} target="_blank" rel="noreferrer">打开项目核对</a>
      </li>)}</ul>:null}
      {branch?.resumeEligible?<label style={{display:'flex',gap:8,alignItems:'flex-start'}}>
        <input type="checkbox" checked={reviewed} disabled={pending} onChange={event=>setReviewed(event.target.checked)}/>
        我已核对以上候选版本，同意沿用原稿修订并重新校验。
      </label>:null}
      {branch?.artifactVersionPins&&Object.keys(branch.artifactVersionPins).length?<details><summary>本次来源与保留成果的版本</summary><ul>
        {Object.entries(branch.artifactVersionPins).map(([id,version])=><li key={id}>{id} · 版本 {version}</li>)}
      </ul></details>:null}
      {error?<p role="alert">{error}</p>:null}
      <div className="row" style={{gap:8}}>
        <Button disabled={pending} onClick={()=>void refresh()}>刷新状态</Button>
        <Button variant="primary" loading={pending} disabled={pending||(!branch?.eligible&&!(branch?.resumeEligible&&reviewed)&&!request.current)} onClick={()=>void submit()}>
          {error&&request.current?'重新提交同一请求':branch?.resumeEligible?'确认沿用这些版本并继续':'确认只重试此分支'}
        </Button>
      </div>
    </Modal>
  </>;
}
