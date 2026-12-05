import {useEffect,useRef,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {useNavigate} from '@tanstack/react-router';
import {Button,Panel} from '@xiezuomanju/ui';
import {api,type BackupOperation} from '../../api/client';
import {BackupPreview} from './BackupPreview';
import {backupError,browserBackupStorage,canRestore,clearExportIntent,prepareExport,prepareRestore,readExportIntent} from './backupState';

const LAST='writing-backup:selected:v1';
const labels:Record<string,string>={preparing:'正在生成',ready:'可用',committing:'正在恢复',committed:'已恢复',failed:'未完成',expired:'缓存过期',discarded:'缓存已清理'};
function last(){try{return browserBackupStorage().getItem(LAST)||'';}catch{return '';}}
function bytes(n:number){return n<1048576?`${(n/1024).toFixed(1)} KiB`:`${(n/1048576).toFixed(1)} MiB`;}
function date(value?:string|null){return value?new Date(value).toLocaleString():'尚未生成';}

export function BackupManager(){
 const qc=useQueryClient(),nav=useNavigate(),guard=useRef(false);
 const [id,setId]=useState(last),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[ackPlan,setAckPlan]=useState('');
 const [pendingExport,setPendingExport]=useState(()=>readExportIntent(browserBackupStorage()));
 const status=useQuery({queryKey:['backup-status'],queryFn:()=>api.getBackupStatus()});
 const operations=useQuery({queryKey:['backup-operations'],queryFn:()=>api.listBackups(),refetchInterval:query=>query.state.data?.some(row=>['preparing','committing'].includes(row.status))?3000:false});
 const current=useQuery({queryKey:['backup-operation',id],queryFn:()=>api.getBackup(id),enabled:!!id,
  refetchInterval:query=>['preparing','committing'].includes(query.state.data?.status??'')?3000:false});
 const operation=current.data??null;
 const planHash=operation?.preview?.planHash??'';
 const ack=!!planHash&&ackPlan===planHash;
 useEffect(()=>{setAckPlan('');},[id,operation?.revision,planHash]);
 useEffect(()=>{if(operation?.status==='committed')setError('');},[operation?.id,operation?.status]);
 function install(row:BackupOperation){
  qc.setQueryData(['backup-operation',row.id],row);setId(row.id);setAckPlan('');
  try{browserBackupStorage().setItem(LAST,row.id);}catch{setNotice('浏览器无法保存位置；刷新后仍可从服务器任务列表找回。');}
 }
 async function refresh(){await Promise.all([qc.invalidateQueries({queryKey:['backup-operations']}),qc.invalidateQueries({queryKey:['backup-status']}),qc.invalidateQueries({queryKey:['backup-operation']})]);}
 async function perform(action:()=>Promise<void>){
  if(guard.current)return;guard.current=true;setBusy(true);setError('');setNotice('');
  try{await action();}catch(e){setError(backupError(e));}finally{guard.current=false;setBusy(false);await refresh();}
 }
 function generate(){void perform(async()=>{
  const intent=prepareExport(browserBackupStorage());setPendingExport(intent.requestId);
  if(!intent.persisted)setNotice('浏览器无法保存请求编号；连接中断后请先刷新服务器任务列表核对。');
  const row=await api.createBackupExport(intent.requestId);install(row);
  if(row.status==='ready'||row.status==='failed'||row.status==='expired'||row.status==='discarded'){
   clearExportIntent(browserBackupStorage());setPendingExport(null);
  }
 });}
 function download(){if(!operation)return;void perform(async()=>{
  const file=await api.downloadBackup(operation.id),url=URL.createObjectURL(file.blob),anchor=document.createElement('a');
  anchor.href=url;anchor.download=file.filename;document.body.appendChild(anchor);anchor.click();anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(url),10000);setNotice('已发起下载，请确认文件已保存到设备，并保留独立副本。');
 });}
 function upload(file:File){void perform(async()=>{
  if(!file.size||file.size>(status.data?.maxPackageBytes??64*1048576)){setError('请选择非空备份包，压缩大小不超过 64 MiB。');return;}
  install(await api.uploadBackup(file));
 });}
 function restore(){if(!operation||!canRestore(operation,ack))return;void perform(async()=>{
  const intent=prepareRestore(browserBackupStorage(),operation.id,planHash,ack);
  const result=await api.restoreBackup(operation.id,intent.input);
  install(await api.getBackup(operation.id));setNotice(result.message);
  await qc.invalidateQueries({queryKey:['projects']});
 });}
 const valid=operation?.status==='ready'&&Date.parse(operation.expiresAt)>Date.now();
 return <section id="backups" aria-label="完整备份与恢复"><Panel title="完整备份与恢复">
  <div className="stack">
   <p>备份整个作者作品库：作品、全部历史版本、作者决定、相关记忆及受管理原件。先保存正在编辑的正文；未保存的浏览器草稿不在此包内，浏览器便签等请另行导出本地内容。</p>
   <p>模型与渠道凭据需单独配置；外部原件和目录授权需要重新绑定。新增的旧任务、例程和待确认动作不会自动继续；当前库已有例程等配置保留目标值。</p>
   {status.data&&<dl><dt>作品库位置</dt><dd style={{overflowWrap:'anywhere'}}>{status.data.dataLocation}</dd><dt>当前占用</dt><dd>{bytes(status.data.allocatedBytes)}</dd><dt>最近生成完整备份</dt><dd>{date(status.data.lastGeneratedAt)}</dd></dl>}
   <small>最近生成时间表示服务器已生成文件，请自行确认已下载保存。缓存保留 24 小时；清理缓存不会删除作品或已下载的文件。</small>
   {(status.isError||operations.isError||current.isError)&&<div role="alert">备份状态未读取完成，请刷新核对；现有作品不受影响。</div>}
   {error&&<div role="alert">{error}</div>}{notice&&<div role="status">{notice}</div>}
   <div className="row" style={{gap:8,flexWrap:'wrap'}}>
    <Button variant="primary" disabled={busy} onClick={generate}>{pendingExport?'核对上次生成请求':'生成完整备份'}</Button>
    <Button disabled={busy} onClick={()=>void refresh()}>刷新任务</Button>
    <label className="button" style={{cursor:busy?'wait':'pointer'}}>选择备份包以预览恢复
     <input aria-label="选择备份包" type="file" accept=".zip,application/zip" disabled={busy} style={{display:'block',maxWidth:260}} onChange={event=>{const file=event.currentTarget.files?.[0];event.currentTarget.value='';if(file)upload(file);}}/>
    </label>
   </div>
   <label>备份任务
    <select aria-label="备份任务" className="select" value={id} disabled={busy} onChange={e=>{setId(e.target.value);setError('');setNotice('');}}>
     <option value="">选择任务查看状态或恢复结果</option>
     {id&&!(operations.data??[]).some(row=>row.id===id)&&<option value={id}>当前任务</option>}
     {(operations.data??[]).map(row=><option key={row.id} value={row.id}>{row.kind==='export'?'导出':'恢复'} · {date(row.createdAt)} · {labels[row.status]}</option>)}
    </select>
   </label>
   {operation&&<div className="stack" aria-label="备份任务详情">
    <strong>{operation.kind==='export'?'导出':'恢复'}：{labels[operation.status]}</strong>
    {!!operation.packageSize&&<div>备份包 {bytes(operation.packageSize)} · 缓存期限 {date(operation.expiresAt)}</div>}
    {operation.packageHash&&<details><summary>完整性指纹</summary><code style={{overflowWrap:'anywhere'}}>{operation.packageHash}</code><p>指纹用于核对文件完整性；请妥善保存包含作品的备份包。</p></details>}
    {operation.status==='preparing'&&<p>生成结果尚未就绪。可刷新核对；若应用曾中断且任务不再推进，可清理此缓存后重新生成。</p>}
    {operation.status==='committing'&&<p>恢复结果尚未确认，请刷新核对，不要重复上传。</p>}
    {operation.status==='failed'&&<div role="alert">{backupError(new Error(JSON.stringify({detail:{code:operation.errorCode}})))}</div>}
    {operation.kind==='export'&&valid&&<Button disabled={busy} onClick={download}>下载完整备份 ZIP</Button>}
    {operation.kind==='restore'&&operation.status==='ready'&&<>
     <BackupPreview operation={operation}/>
     {!valid&&<div role="alert">此恢复缓存已过期，请重新选择原备份包。</div>}
     <Button disabled={busy||!valid} onClick={()=>void perform(async()=>{install(await api.previewBackup(operation.id,operation.revision));})}>刷新恢复预览</Button>
     <label className="row" style={{gap:8}}><input type="checkbox" aria-label="确认恢复范围" disabled={busy||!valid||!operation.preview?.canRestore} checked={ack} onChange={e=>setAckPlan(e.target.checked?operation.preview?.planHash??'':'')}/>我已核对预览：不覆盖冲突作品，保留已有例程等目标配置，新增的旧执行停用，缺失依赖由我另行补齐。</label>
     <Button variant="primary" disabled={busy||!canRestore(operation,ack)} onClick={restore}>确认恢复到当前作品库</Button>
    </>}
    {operation.status==='committed'&&<div role="status" aria-label="恢复结果">
     <strong>恢复完成</strong><p>{operation.result?.message}</p>
     {operation.result?.knowledgeIndexRebuildRequired&&<p>知识原件已恢复，检索索引需要重建。<Button onClick={()=>void nav({to:'/kb'})}>去知识库重建检索索引</Button></p>}
     <p>已新增 {operation.result?.restoredRows??0} 条记录；保留配置差异 {operation.result?.preservedConfiguration??0} 项；需核对依赖 {operation.result?.dependencyCount??0} 项。</p>
     {(operation.result?.projectIds??[]).slice(0,20).map((projectId,index)=><Button key={projectId} onClick={()=>void nav({to:'/projects/$id',params:{id:projectId}})}>打开恢复作品 {index+1}</Button>)}
     {(operation.result?.projectIds?.length??0)>20&&<Button onClick={()=>void nav({to:'/projects'})}>到项目库查看全部恢复作品</Button>}
    </div>}
    {['ready','preparing','failed','expired'].includes(operation.status)&&<Button disabled={busy} variant="ghost" onClick={()=>void perform(async()=>{await api.discardBackup(operation.id);install(await api.getBackup(operation.id));})}>清理此备份缓存</Button>}
   </div>}
  </div>
 </Panel></section>;
}
