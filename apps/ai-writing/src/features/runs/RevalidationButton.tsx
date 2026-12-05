import {useRef,useState} from 'react';
import {useQueryClient} from '@tanstack/react-query';
import {Button,Modal} from '@xiezuomanju/ui';
import {api,type RevalidationContext,type RevalidationRequest,type RevalidationResult} from '../../api/client';

function message(error:unknown){
 const text=error instanceof Error?error.message:String(error);
 try{const value=JSON.parse(text);return String(value.detail?.message || value.message || text);}catch{return text;}
}
export function RevalidationButton({runId}:{runId:string}){
 const cache=useQueryClient(),request=useRef<RevalidationRequest|null>(null);
 const [open,setOpen]=useState(false),[pending,setPending]=useState(false),[error,setError]=useState('');
 const [context,setContext]=useState<RevalidationContext|null>(null),[selected,setSelected]=useState(''),[reviewed,setReviewed]=useState(false);
 const [result,setResult]=useState<RevalidationResult|null>(null);
 const storageKey='xzm.revalidation.pending:'+runId;
 const group=context?.groups.find(g=>g.sourceOwnerRunId===selected);
 async function refresh(){
  if(request.current)return;
  setPending(true);setError('');setReviewed(false);setResult(null);
  try{
   const saved=sessionStorage.getItem(storageKey);
   if(saved){request.current=JSON.parse(saved) as RevalidationRequest;setSelected(request.current.sourceOwnerRunId);setReviewed(true);}
   const value=await api.getRevalidationContext(runId);setContext(value);
   if(!request.current)setSelected(value.groups.find(g=>g.eligible)?.sourceOwnerRunId || '');
  }catch(e){setError(message(e));}finally{setPending(false);}
 }
 async function submit(){
  if(pending)return;
  setPending(true);setError('');
  try{
   if(!request.current){
    if(!context || !group?.eligible || !reviewed)return;
    const next={requestId:crypto.randomUUID(),sourceOwnerRunId:group.sourceOwnerRunId,expectedSourceProof:context.sourceProof,
     expectedDefinitionHash:group.definitionHash,artifactVersions:Object.fromEntries(group.artifacts.map(a=>[a.id,a.version]))};
    // Save the idempotency key before sending, so a reload can retry an uncertain response.
    sessionStorage.setItem(storageKey,JSON.stringify(next));request.current=next;
   }
   const response=await api.revalidateArtifacts(runId,request.current);setResult(response);
   sessionStorage.removeItem(storageKey);request.current=null;
   await Promise.all([['taskGroups'],['jobs'],['instances']].map(queryKey=>cache.invalidateQueries({queryKey})));
  }catch(e){
   const text=e instanceof Error?e.message:String(e);
   try{if(JSON.parse(text).detail?.code==='revalidation_selection_changed'){sessionStorage.removeItem(storageKey);request.current=null;setReviewed(false);}}catch{/* Retain the same request when the response is uncertain. */}
   setError(message(e));
  }finally{setPending(false);}
 }
 return <>
  <Button size="sm" onClick={()=>{setOpen(true);if(!request.current)void refresh();}}>重新验收稿件</Button>
  <Modal open={open} title="按当前岗位规则重新验收" description="选择已保存稿件的确切版本，只读验收，不覆盖原任务或原稿。会调用模型并计入用量。"
   onOpenChange={value=>{if(!pending)setOpen(value);}}>
   <p>来源任务：{runId}</p>
   {context?.reason?<p>{context.reason}</p>:null}
   {context?.unavailableArtifacts?.length?<ul aria-label="缺失的原交付稿件">{context.unavailableArtifacts.map(a=><li key={a.id}>{a.title} · {a.reason}</li>)}</ul>:null}
   {context?.groups.map(item=><label key={item.sourceOwnerRunId} style={{display:'block',marginBottom:12}}>
    <input type="radio" name={'revalidation-'+runId} value={item.sourceOwnerRunId} checked={selected===item.sourceOwnerRunId}
     disabled={pending||!!request.current||!item.eligible||!!result} onChange={()=>{setSelected(item.sourceOwnerRunId);setReviewed(false);}}/>
    {item.name || '原交付岗位'} · {item.artifacts.length} 份稿件
    {!item.eligible?<p>{item.reason}</p>:null}
    <ul>{item.artifacts.map(a=><li key={a.id}>{a.title || a.id} · 当前 v{a.version}{a.version!==a.deliveredVersion?`（原交付 v${a.deliveredVersion}，内容已变更）`:''}</li>)}</ul>
   </label>)}
   {!result?<label><input type="checkbox" checked={reviewed} disabled={pending||!!request.current||!group?.eligible}
    onChange={event=>setReviewed(event.target.checked)}/>我已核对所选稿件及当前版本，同意启动只读验收。</label>:null}
   {error?<p role="alert">{error}</p>:null}
   {result?<div role="status"><p>已创建独立验收任务，原任务与原稿保留。</p><a href="/runs">查看验收任务</a><p>新任务：{result.runId}</p></div>:<div className="row" style={{gap:8,marginTop:12}}>
    <Button disabled={pending||!!request.current} onClick={()=>void refresh()}>刷新版本</Button>
    <Button variant="primary" loading={pending} disabled={pending||(!request.current&&(!group?.eligible||!reviewed))} onClick={()=>void submit()}>
     {request.current?'重新提交同一验收请求':'确认这些版本并开始验收'}
    </Button>
   </div>}
  </Modal>
 </>;
}
