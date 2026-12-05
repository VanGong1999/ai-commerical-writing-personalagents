import type { ImportCommitInput, ImportDecision } from '../../api/client';
type StorageLike=Pick<Storage,'getItem'|'setItem'>;
const key=(id:string)=>`manuscript-import:intent:v1:${id}`;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const hash=/^[0-9a-f]{64}$/;
function normalized(decisions:ImportDecision[]) {
 return decisions.map(d=>({sectionId:d.sectionId,action:d.action,...(d.targetId?{targetId:d.targetId}:{})})).sort((a,b)=>a.sectionId.localeCompare(b.sectionId));
}
export function readImportIntent(storage:StorageLike,id:string,planHash:string):ImportCommitInput|null {
 try {
  const value=JSON.parse(storage.getItem(key(id))??'null');
  if(!value || value.planHash!==planHash || !hash.test(value.planHash) || !uuid.test(value.requestId) || !Array.isArray(value.decisions) || value.decisions.length>2000)return null;
  if(!value.decisions.every((d:ImportDecision)=>d && typeof d.sectionId==='string' && /^[a-f0-9]{32}$/.test(d.sectionId) && ['create','copy','replace','skip'].includes(d.action) && (d.targetId===undefined || typeof d.targetId==='string')))return null;
  return {planHash:value.planHash,requestId:value.requestId,decisions:normalized(value.decisions)};
 }catch{return null;}
}
export function prepareImportCommit(storage:StorageLike,id:string,planHash:string,decisions:ImportDecision[],makeUuid:()=>string):{input:ImportCommitInput;persisted:boolean} {
 const current=readImportIntent(storage,id,planHash),rows=normalized(decisions);
 if(current && JSON.stringify(current.decisions)===JSON.stringify(rows))return {input:current,persisted:true};
 const input={planHash,requestId:makeUuid(),decisions:rows};
 try{storage.setItem(key(id),JSON.stringify(input));return {input,persisted:true};}catch{return {input,persisted:false};}
}

export type ImportEditorState={revision:number;planHash:string|null;projectId:string;format:'manju'|'duanju'|'short_novel'|'male_long'|'female_long'|'ip_adapt';title:string;mappings:import('../../api/client').ImportMapping[];choices:ImportDecision[];dirty:boolean};
export function writeImportEditor(storage:StorageLike,id:string,state:ImportEditorState):boolean {
 try{storage.setItem(`manuscript-import:editor:v1:${id}`,JSON.stringify(state));return true;}catch{return false;}
}
export function readImportEditor(storage:StorageLike,id:string):ImportEditorState|null {
 try{
  const state=JSON.parse(storage.getItem(`manuscript-import:editor:v1:${id}`)??'null');
  if(!state||!Number.isSafeInteger(state.revision)||state.revision<0||(state.planHash!==null&&!hash.test(state.planHash))||typeof state.projectId!=='string'||state.projectId.length>100||!['manju','duanju','short_novel','male_long','female_long','ip_adapt'].includes(state.format)||typeof state.title!=='string'||state.title.length>200||typeof state.dirty!=='boolean')return null;
  if(!Array.isArray(state.mappings)||state.mappings.length>2000||!state.mappings.every((m:import('../../api/client').ImportMapping)=>m&&typeof m.sectionId==='string'&&/^[a-f0-9]{32}$/.test(m.sectionId)&&Number.isFinite(m.number)&&typeof m.title==='string'&&m.title.length<=200&&typeof m.enabled==='boolean'))return null;
  if(!Array.isArray(state.choices)||state.choices.length>2000||!state.choices.every((d:ImportDecision)=>d&&typeof d.sectionId==='string'&&/^[a-f0-9]{32}$/.test(d.sectionId)&&['create','copy','replace','skip'].includes(d.action)&&(d.targetId===undefined||typeof d.targetId==='string')))return null;
  return state as ImportEditorState;
 }catch{return null;}
}
export type ImportTextView={sectionId:string;page:import('../../api/client').ImportTextPage;history:number[]};
export function applyImportPage(previous:ImportTextView|null,sectionId:string,page:import('../../api/client').ImportTextPage,direction:'open'|'next'|'previous'):ImportTextView {
 if(page.sectionId!==sectionId)throw Error('preview_page_mismatch');
 if(direction==='open')return {sectionId,page,history:[]};
 if(!previous||previous.sectionId!==sectionId)throw Error('preview_page_mismatch');
 if(direction==='next'){
  if(previous.page.nextOffset!==page.offset)throw Error('preview_page_mismatch');
  return {sectionId,page,history:[...previous.history,previous.page.offset]};
 }
 if(previous.history.at(-1)!==page.offset)throw Error('preview_page_mismatch');
 return {sectionId,page,history:previous.history.slice(0,-1)};
}
