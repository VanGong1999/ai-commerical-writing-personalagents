import {useEffect,useState,useRef} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {useNavigate} from '@tanstack/react-router';
import {Button,Modal,Select,ConfirmDialog} from '@xiezuomanju/ui';
import {FORMAT_LABELS,type Project,type ProjectFormat} from '@xiezuomanju/domain';
import {api,type ImportDraft,type ImportPlan,type ImportMapping,type ImportDecision,type ImportAction} from '../../api/client';
import {prepareImportCommit,readImportIntent,writeImportEditor,readImportEditor,applyImportPage,type ImportTextView} from './manuscriptImportState';

const LAST='manuscript-import:last:v1';
const messages:Record<string,string>={
 encoding_error_select_utf8_utf16_or_gb18030:'无法按所选编码读取，请选择 UTF-8、UTF-16 或 GB18030 后重新上传。',
 binary_or_wrong_encoding:'文件含非文本控制字符，请检查文件和编码。',unsupported_file_type:'首批支持 TXT、Markdown 和 DOCX 文件。',
 file_empty_or_too_large:'请选择非空文件，单次不超过 10 MiB。',extracted_text_too_large:'提取的正文过大，请分批导入。',too_many_sections:'单次最多 2000 节，请按卷分批导入。',
 invalid_docx:'DOCX 无法解析，请确认是完整的 Word 文档。',docx_unresolved_revisions:'文档含未确定的修订，请先在 Word 中接受或拒绝修订再导入。',
 docx_hidden_text:'文档含隐藏文字，请先在 Word 中确认可见正文并另存后导入。',docx_visibility_unsupported:'文档文字可见性无法安全确定，请另存为纯文本后导入。',
 docx_package_too_large_or_unsafe:'DOCX 包含过大的内容或不安全的结构，请另存为干净的 DOCX 或 TXT。',
 import_draft_expired:'草稿已过期，请重新上传原文件。',import_preview_changed:'预览已变化，请刷新核对后重新确认。',
 import_artifact_version_conflict:'现稿已被修改或回收，本次没有写入任何章节；请重新核对冲突。',
 import_new_chapter_conflict:'同章出现了新稿，本次没有写入任何章节；请重新核对。',
 import_project_unavailable:'目标项目已删除或不再可访问，请重新选择。',import_format_mismatch:'已有项目的体裁与导入选择不一致。',
 import_format_changed:'项目体裁已变化，请重新核对。',duplicate_import_number:'选中的目标编号有重复，请调整后再核对。',
 no_import_sections_selected:'请至少选择一节正文。',import_already_committed:'这份草稿已经导入，请刷新查看原导入结果。',
};
function friendly(error:unknown) {
 const raw=error instanceof Error?error.message:'';
 try{const data=JSON.parse(raw),code=data.detail?.code;return messages[code]??'导入未完成，请重新核对预览。原稿未被静默覆盖。';}catch{return '连接或导入未完成。可刷新核对结果后重试，同一草稿不会重复导入。';}
}
function storage(){try{return window.localStorage;}catch{return {getItem:()=>null,setItem:()=>{throw Error('unavailable')}};}}
function remember(id:string){try{storage().setItem(LAST,id);}catch{/* server draft remains available */}}

export default function ManuscriptImportDialog({open,onOpenChange,initialProject}:{open:boolean;onOpenChange:(open:boolean)=>void;initialProject?:Project}) {
 const qc=useQueryClient(),nav=useNavigate();
 const projects=useQuery({queryKey:['projects','import-targets'],queryFn:()=>api.listProjects(),enabled:open});
 const drafts=useQuery({queryKey:['manuscript-import-drafts'],queryFn:()=>api.listManuscriptImports(),enabled:open});
 const [draft,setDraft]=useState<ImportDraft|null>(null),[plan,setPlan]=useState<ImportPlan|null>(null);
 const [projectId,setProjectId]=useState(initialProject?.id??''),[format,setFormat]=useState<ProjectFormat>(initialProject?.format??'male_long'),[title,setTitle]=useState(initialProject?.title??'');
 const [encoding,setEncoding]=useState('auto'),[splitMode,setSplitMode]=useState('auto'),[file,setFile]=useState<File|null>(null);
 const [mappings,setMappings]=useState<ImportMapping[]>([]),[choices,setChoices]=useState<Record<string,ImportDecision>>({});
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[dirty,setDirty]=useState(false),[accepted,setAccepted]=useState(false),[storageWarning,setStorageWarning]=useState(false);
 const [page,setPage]=useState(0),[textView,setTextView]=useState<ImportTextView|null>(null);
 const [closeWarning,setCloseWarning]=useState(false),[deleteSourceOpen,setDeleteSourceOpen]=useState(false),[staleEditor,setStaleEditor]=useState<ReturnType<typeof readImportEditor>>(null);
 const textPage=textView?.page??null;
 const [recoverId,setRecoverId]=useState('');
 const busyRef=useRef(false);
 const [lossAction,setLossAction]=useState<'close'|'reset'>('close');
 const pendingChanges=dirty||Object.values(choices).some(c=>c.action!==plan?.sections.find(s=>s.sectionId===c.sectionId)?.defaultAction||!!c.targetId);
 function install(value:ImportDraft,retainConfig=false) {
  setDraft(value);setPlan(value.plan);setPage(0);setTextView(null);setStaleEditor(null);setDirty(!value.plan);setAccepted(false);
  setMappings((value.plan?.sections??value.sections).map(s=>({sectionId:s.sectionId,number:s.number,title:s.title,enabled:'enabled' in s?Boolean(s.enabled):true})));
  if(value.plan){setProjectId(value.plan.projectId??'');setFormat(value.plan.format);setTitle(value.plan.title);}
  else if(!retainConfig && !initialProject)setTitle(value.filename.replace(/\.[^.]+$/,''));
  const restored=value.plan?readImportIntent(storage(),value.id,value.plan.planHash):null;
  setChoices(Object.fromEntries((restored?.decisions??[]).map(d=>[d.sectionId,d])));
  const editor=readImportEditor(storage(),value.id);
  if(editor&&value.status!=='committed'&&editor.mappings.length===value.sections.length&&editor.mappings.every(m=>value.sections.some(s=>s.sectionId===m.sectionId))){
   if(editor.revision===value.revision&&editor.planHash===(value.plan?.planHash??null))applyEditor(editor);
   else if(editor.dirty)setStaleEditor(editor);
  }
  remember(value.id);
 }
 function applyEditor(editor:NonNullable<ReturnType<typeof readImportEditor>>){setProjectId(editor.projectId);setFormat(editor.format);setTitle(editor.title);setMappings(editor.mappings);setChoices(Object.fromEntries(editor.choices.map(d=>[d.sectionId,d])));setDirty(editor.dirty);setAccepted(false);}
 function persistEditor(){
  if(!draft||draft.status==='committed')return true;
  return writeImportEditor(storage(),draft.id,{revision:draft.revision,planHash:plan?.planHash??null,projectId,format,title,mappings,choices:Object.values(choices),dirty});
 }
 function close(){if(busy)return;if(pendingChanges&&!persistEditor()){setLossAction('close');setCloseWarning(true);return;}persistEditor();onOpenChange(false);}
 function resetFile(force=false){if(!force&&pendingChanges&&!persistEditor()){setLossAction('reset');setCloseWarning(true);return;}persistEditor();setDraft(null);setPlan(null);setMappings([]);setChoices({});setDirty(false);setAccepted(false);setFile(null);setTextView(null);setError('');try{window.localStorage.removeItem(LAST)}catch{/* server record remains */}}
 async function loadSection(sectionId:string,offset=0,direction:'open'|'next'|'previous'='open'){
  if(!draft)return;
  await run(async()=>{const next=await api.getImportSection(draft.id,sectionId,offset);setTextView(applyImportPage(textView,sectionId,next,direction));});
 }
 async function run(action:()=>Promise<void>) {if(busyRef.current)return;busyRef.current=true;setBusy(true);setError('');try{await action();}catch(e){setError(friendly(e));}finally{busyRef.current=false;setBusy(false);}}
 useEffect(()=>{
  if(!open)return;
  let last:string|null=null;try{last=storage().getItem(LAST);}catch{/* use server list */}
  if(last && !initialProject)void run(async()=>install(await api.getManuscriptImport(last!)));
 },[open]);
 useEffect(()=>{
  if(!open || !pendingChanges || !draft)return;
  const warn=(event:BeforeUnloadEvent)=>{if(!persistEditor()){event.preventDefault();event.returnValue='';}};window.addEventListener('beforeunload',warn);return ()=>window.removeEventListener('beforeunload',warn);
 },[open,pendingChanges,draft,projectId,format,title,mappings,choices,plan]);
 useEffect(()=>{
  if(!plan||!draft||draft.status==='committed'||dirty)return;
  const decisions=plan.sections.map(s=>choices[s.sectionId]??{sectionId:s.sectionId,action:s.defaultAction});
  const intent=prepareImportCommit(storage(),draft.id,plan.planHash,decisions,()=>crypto.randomUUID());
  if(!intent.persisted)setStorageWarning(true);
 },[plan,choices,dirty,draft?.id,draft?.status]);
 useEffect(()=>{if(draft&&draft.status!=='committed'&&!persistEditor())setStorageWarning(true);},[draft?.id,draft?.revision,draft?.status,plan,projectId,format,title,mappings,choices,dirty]);
 const rows=mappings.slice(page*25,(page+1)*25),result=draft?.result;
 const invalidChoices=plan?.sections.some(s=>s.enabled && choices[s.sectionId]?.action==='replace' && !s.targets.some(t=>t.id===choices[s.sectionId]?.targetId));
 function update(id:string,patch:Partial<ImportMapping>){setMappings(values=>values.map(v=>v.sectionId===id?{...v,...patch}:v));setDirty(true);setAccepted(false);}
 async function preview(){
  if(!draft)return;
  if(mappings.some(m=>!Number.isSafeInteger(m.number)||m.number<1||!m.title.trim())){setError('请填写有效的目标编号和标题。');return;}
  await run(async()=>{
   const next=await api.previewManuscriptImport(draft.id,{expectedRevision:draft.revision,...(projectId?{projectId}:{}),format,title,mappings});
   setPlan(next);setDraft({...draft,revision:next.revision,plan:next});setDirty(false);setAccepted(false);setChoices({});
  });
 }
 async function confirm(){
  if(!draft || !plan || dirty || !accepted)return;
  await run(async()=>{
   const decisions=plan.sections.map(s=>choices[s.sectionId]??{sectionId:s.sectionId,action:s.defaultAction});
   const prepared=prepareImportCommit(storage(),draft.id,plan.planHash,decisions,()=>crypto.randomUUID());setStorageWarning(!prepared.persisted);
   const completed=await api.commitManuscriptImport(draft.id,prepared.input);
   setDraft({...draft,status:'committed',result:completed});setDirty(false);
   await Promise.all([qc.invalidateQueries({queryKey:['projects']}),qc.invalidateQueries({queryKey:['artifacts']}),qc.invalidateQueries({queryKey:['project',completed.projectId]}),qc.invalidateQueries({queryKey:['manuscript-import-drafts']})]);
  });
 }
 return <><ConfirmDialog open={closeWarning} onOpenChange={setCloseWarning} title="舍弃未保存的导入配置？" description="浏览器无法保存当前编号和标题。源文件和上次服务端预览仍保留，关闭将舍弃本地修改。" confirmLabel="舍弃本地修改并关闭" danger onConfirm={()=>{setCloseWarning(false);if(lossAction==='reset')resetFile(true);else onOpenChange(false)}}/><ConfirmDialog open={deleteSourceOpen} onOpenChange={setDeleteSourceOpen} title="删除应用留存的导入原文件？" description="删除原文件和预览文字，作品正文、历史版本与导入回执仍保留。此应用中的原件副本将无法恢复。" confirmLabel="删除导入原文件" danger onConfirm={()=>{setDeleteSourceOpen(false);if(draft)void run(async()=>{await api.deleteManuscriptImportSource(draft.id);install(await api.getManuscriptImport(draft.id))})}}/><Modal open={open} onOpenChange={value=>{if(!value)close()}} title="导入作品" description="先核对分章和同章冲突，再导入为可编辑草稿；不会调用 AI 改写或自动采纳。" width={1080}
  footer={<div className="row" style={{gap:8,flexWrap:'wrap'}}>
   <Button disabled={busy} onClick={close}>关闭</Button>
   {draft && !result && <Button disabled={busy} onClick={()=>{if(pendingChanges&&!persistEditor()){setError('当前修改尚未保存，浏览器存储不可用。请先重新核对预览。');return;}void run(async()=>install(await api.getManuscriptImport(draft.id)))}}>刷新核对结果</Button>}
   {draft && !result && <Button disabled={busy} onClick={()=>resetFile()}>重新选择文件</Button>}
   {draft && !result && <Button disabled={busy} onClick={()=>void preview()}>{busy?'处理中…':'重新核对预览'}</Button>}
   {plan && !result && <Button variant="primary" disabled={busy||dirty||!accepted||!!invalidChoices} onClick={()=>void confirm()}>确认导入草稿</Button>}
   {result && <Button variant="primary" onClick={()=>{onOpenChange(false);void nav({to:'/projects/$id',params:{id:result.projectId}})}}>进入创作台继续编辑</Button>}
  </div>}>
  <div className="stack" style={{gap:14}}>
   {error && <div role="alert" className="help-callout help-callout--warn">{error}</div>}
   {storageWarning && <p role="status">浏览器恢复存储不可用。服务端草稿和导入结果仍保留，可从草稿列表恢复。</p>}
   {result ? <section aria-label="导入结果">
    <h3>导入完成</h3><p>新增 {result.created} · 替换 {result.replaced} · 跳过 {result.skipped} · 未选 {result.excluded}</p>
    <p>{result.message}</p>
    <ul>{result.rows.map(r=><li key={r.sectionId}>第 {r.number} 节 {r.title}：{({create:'已新增',copy:'另存草稿',replace:'已替换并保留旧版',skip:'已跳过',excluded:'未选入'} as Record<string,string>)[r.action]}{r.version?`，导入时 v${r.version}`:''}</li>)}</ul>
    <div className="row" style={{gap:8}}><Button onClick={()=>resetFile()}>导入另一份作品</Button>{!draft?.sourceDeleted&&<Button disabled={busy} onClick={()=>setDeleteSourceOpen(true)}>删除导入原文件</Button>}{draft?.sourceDeleted&&<span>应用留存的原文件与预览文字已删除，作品正文和导入回执仍保留。</span>}</div>
   </section>:<>
    <fieldset disabled={busy} style={{border:0,padding:0,margin:0}}>
     <div className="row" style={{gap:12,flexWrap:'wrap'}}>
      <label>目标项目<Select aria-label="导入目标项目" value={projectId} onChange={e=>{const id=e.target.value;setProjectId(id);const p=projects.data?.find(p=>p.id===id);if(p){setFormat(p.format);setTitle(p.title)}else if(draft)setTitle(draft.filename.replace(/\.[^.]+$/,''));setDirty(true);setAccepted(false)}}><option value="">新建作品项目</option>{projects.data?.map(p=><option key={p.id} value={p.id}>{p.title}</option>)}</Select></label>
      <label>体裁<Select aria-label="导入体裁" value={format} disabled={!!projectId} onChange={e=>{setFormat(e.target.value as ProjectFormat);setDirty(true);setAccepted(false)}}>{Object.entries(FORMAT_LABELS).map(([id,label])=><option key={id} value={id}>{label}</option>)}</Select></label>
      <label>作品标题<input aria-label="导入作品标题" value={title} maxLength={200} disabled={!!projectId} onChange={e=>{setTitle(e.target.value);setDirty(true);setAccepted(false)}}/></label>
     </div>
     {!draft && <>
      <div className="row" style={{gap:12,flexWrap:'wrap',marginTop:12}}>
       <label>文件<input aria-label="作品文件" type="file" accept=".txt,.md,.docx" onChange={e=>{const f=e.target.files?.[0]??null;setFile(f);if(f&&!projectId)setTitle(f.name.replace(/\.[^.]+$/,''))}}/></label>
       <label>编码<Select aria-label="导入编码" value={encoding} onChange={e=>setEncoding(e.target.value)}><option value="auto">自动（UTF-8 / BOM）</option><option value="utf-8">UTF-8</option><option value="utf-16">UTF-16</option><option value="gb18030">GB18030 / GBK</option></Select></label>
       <label>分章方式<Select aria-label="分章方式" value={splitMode} onChange={e=>setSplitMode(e.target.value)}><option value="auto">自动识别章 / 集 / 场</option><option value="numbered">编号标题</option><option value="markdown">Markdown 标题</option><option value="whole">整份保留为一节</option></Select></label>
       <Button variant="primary" disabled={!file} onClick={()=>file&&void run(async()=>{install(await api.createManuscriptImport(file,encoding,splitMode),true);await qc.invalidateQueries({queryKey:['manuscript-import-drafts']})})}>解析并预览</Button>
      </div><p className="muted">TXT、Markdown、DOCX；单文件最多 10 MiB、2000 节。不会删除原文件，DOCX 的格式和图片不会转为正文。</p>
     </>}
     {!!drafts.data?.length && !draft && <div className="row" style={{gap:8}}><Select aria-label="恢复导入草稿" value={recoverId} onChange={e=>setRecoverId(e.target.value)}><option value="">选择服务端草稿或导入结果</option>{drafts.data.map(d=><option key={d.id} value={d.id}>{d.filename} · {d.status==='committed'?'已导入':'草稿'} · {new Date(d.createdAt).toLocaleString()}</option>)}</Select><Button disabled={!recoverId} onClick={()=>void run(async()=>install(await api.getManuscriptImport(recoverId)))}>恢复草稿</Button></div>}
    </fieldset>
    {draft && <>
     <p><strong>{draft.filename}</strong> · {draft.encoding} · 共 {mappings.length} 节，已选 {mappings.filter(s=>s.enabled).length} 节。修改编号或标题后需重新核对预览。</p>
     {draft.warnings.length>0 && <div className="help-callout" aria-label="导入提示">{draft.warnings.map((w,i)=><p key={i}>{w}</p>)}</div>}
     {staleEditor&&<div role="status" className="help-callout">服务端预览已有更新。旧的本地配置仍保留，请明确恢复后重新核对。<Button disabled={busy} onClick={()=>{applyEditor({...staleEditor,dirty:true,choices:[]});setStaleEditor(null)}}>恢复本地配置并重新核对</Button></div>}
     {dirty && <p role="status">预览尚未保存或已修改，请重新核对后确认导入。</p>}
     <fieldset disabled={busy} style={{border:0,padding:0,margin:0}}>
      <div style={{overflowX:'auto'}}><table className="table" aria-label="分章导入预览"><thead><tr><th>导入</th><th>目标编号</th><th>标题 / 原文范围</th><th>同章现稿与处理</th></tr></thead><tbody>{rows.map(m=>{
       const source=draft.sections.find(s=>s.sectionId===m.sectionId)!;const section=plan?.sections.find(s=>s.sectionId===m.sectionId);const choice=choices[m.sectionId]??{sectionId:m.sectionId,action:section?.defaultAction??'create'};
       return <tr key={m.sectionId}><td><input aria-label={`选择第${source.number}节`} type="checkbox" checked={m.enabled} onChange={e=>update(m.sectionId,{enabled:e.target.checked})}/></td>
        <td><input aria-label={`目标编号${source.number}`} type="number" min={1} max={1000000} step={1} style={{width:85}} value={m.number} onChange={e=>update(m.sectionId,{number:Number(e.target.value)})}/></td>
        <td><input aria-label={`章节标题${source.number}`} maxLength={200} value={m.title} onChange={e=>update(m.sectionId,{title:e.target.value})}/><div className="muted">{source.volumeTitle??'未标卷'} · {source.end-source.start} 字</div><Button variant="ghost" onClick={()=>void loadSection(m.sectionId)}>查看本节原文</Button></td>
        <td>{!section||dirty?<span>待核对</span>:<><p>{section.targets.length?section.targets.map((t,i)=>`候选${i+1} · 第${t.number??'?'}节 ${t.title} · v${t.version}${t.sameOrigin?'（已导入来源）':''}${t.sameBody?'（正文相同）':''}`).join('；'):'没有同章现稿'}</p>
         <Select aria-label={`冲突处理${source.number}`} value={choice.action} disabled={!m.enabled} onChange={e=>{const action=e.target.value as ImportAction;setChoices({...choices,[m.sectionId]:{sectionId:m.sectionId,action,...(action==='replace'&&section.targets.length===1?{targetId:section.targets[0].id}:{})}});setAccepted(false)}}>
          {!section.targets.length&&<option value="create">新增草稿</option>}<option value="skip">跳过，保留现稿</option><option value="copy">另存草稿，保留现稿</option>{!!section.targets.length&&<option value="replace">替换所选版本，保留旧版</option>}
         </Select>{choice.action==='replace'&&<Select aria-label={`替换目标${source.number}`} value={choice.targetId??''} onChange={e=>{setChoices({...choices,[m.sectionId]:{...choice,targetId:e.target.value}});setAccepted(false)}}><option value="">选择明确版本</option>{section.targets.map((t,i)=><option key={t.id} value={t.id}>候选{i+1} · 第{t.number??'?'}节 {t.title} · v{t.version} · {t.preview||'空正文'} · {t.id.slice(-8)}</option>)}</Select>}</>}
        </td></tr>;
      })}</tbody></table></div>
      <div className="row" style={{gap:8,marginTop:10}}><Button disabled={page===0} onClick={()=>setPage(page-1)}>上一页</Button><span>{page*25+1}–{Math.min((page+1)*25,mappings.length)} / {mappings.length}</span><Button disabled={(page+1)*25>=mappings.length} onClick={()=>setPage(page+1)}>下一页</Button></div>
      {textPage&&textView&&<section aria-label="本节原文预览"><p>{draft.sections.find(s=>s.sectionId===textView.sectionId)?.title} · 本节原文 {textPage.offset+1}–{textPage.endOffset} / {textPage.totalChars} 字</p><pre style={{whiteSpace:'pre-wrap',maxHeight:240,overflow:'auto',padding:12,background:'var(--panel)'}}>{textPage.content}</pre><div className="row" style={{gap:8}}><Button disabled={!textView.history.length} onClick={()=>void loadSection(textView.sectionId,textView.history.at(-1)!,'previous')}>原文上一页</Button><Button disabled={textPage.nextOffset===null} onClick={()=>void loadSection(textView.sectionId,textPage.nextOffset!,'next')}>原文下一页</Button></div></section>}
      {plan&&!dirty&&<label style={{display:'block',marginTop:14}}><input type="checkbox" aria-label="已核对导入预览" checked={accepted} onChange={e=>setAccepted(e.target.checked)}/> 已核对分章、编码和冲突处理；导入为草稿。替换会保留旧版，并使原签阅需要重新核对。</label>}
     </fieldset>
    </>}
   </>}
  </div>
 </Modal></>;
}
