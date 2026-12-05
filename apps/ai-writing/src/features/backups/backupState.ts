import type {BackupRestoreInput} from '../../api/types/backups.ts';
type Store={getItem:(key:string)=>string|null;setItem:(key:string,value:string)=>void;removeItem?:(key:string)=>void};
const UUID=/^[a-f\d]{8}-[a-f\d]{4}-[a-f\d]{4}-[a-f\d]{4}-[a-f\d]{12}$/i,HASH=/^[a-f\d]{64}$/;
const EXPORT='writing-backup:export:v1',RESTORE='writing-backup:restore:v1:';
function read(store:Store,key:string):unknown{try{return JSON.parse(store.getItem(key)||'null');}catch{return null;}}
function write(store:Store,key:string,value:unknown){try{store.setItem(key,JSON.stringify(value));return true;}catch{return false;}}
export function readExportIntent(store:Store){const value=read(store,EXPORT);return typeof value==='string'&&UUID.test(value)?value:null;}
export function prepareExport(store:Store,uuid=()=>crypto.randomUUID()){
 const requestId=readExportIntent(store)??uuid();return {requestId,persisted:write(store,EXPORT,requestId)};
}
export function clearExportIntent(store:Store){try{store.removeItem?.(EXPORT);}catch{/* server operation remains recoverable */}}
export function prepareRestore(store:Store,id:string,planHash:string,acknowledged:boolean,uuid=()=>crypto.randomUUID()){
 if(!UUID.test(id)||!HASH.test(planHash)||!acknowledged)throw Error('请核对当前预览并确认恢复范围');
 const previous=read(store,RESTORE+id) as BackupRestoreInput|null;
 const input:BackupRestoreInput=previous&&previous.planHash===planHash&&previous.acknowledgeDependencies===true&&UUID.test(previous.requestId)
  ? {requestId:previous.requestId,planHash,acknowledgeDependencies:true}
  : {requestId:uuid(),planHash,acknowledgeDependencies:true};
 return {input,persisted:write(store,RESTORE+id,input)};
}
type Candidate={kind:string;status:string;expiresAt:string;preview?:{planHash?:string;canRestore?:boolean;conflictCount?:number}|null};
export function canRestore(value:Candidate|null,acknowledged:boolean,now=Date.now()){
 return !!(value&&acknowledged&&value.kind==='restore'&&value.status==='ready'&&Date.parse(value.expiresAt)>now&&
  value.preview?.canRestore===true&&value.preview.conflictCount===0&&HASH.test(value.preview.planHash||''));
}
const errors:Record<string,string>={
 backup_target_changed:'作品库已变化，尚未恢复；请刷新预览重新核对。',backup_preview_changed:'预览已变化，请刷新后重新核对。',
 backup_expired:'备份缓存已过期，请重新选择保存的备份包。',backup_cache_limit:'备份缓存已满，请清理不再需要的缓存后重试。',
 backup_cache_corrupted:'缓存完整性校验未通过，请重新上传原备份包。',backup_already_committed:'此任务已经恢复，请核对任务结果。',
 backup_schema_mismatch:'备份版本与当前应用不兼容，请使用对应版本或先升级应用。',schema_changed:'数据结构已变化，暂时不能处理此备份。',
 backup_identity_conflict:'存在同一身份或编号的数据冲突；现有作品未被覆盖。',backup_acknowledgment_required:'请先核对并确认恢复范围。',
 archive_limit:'文件超出备份限额，请选择受支持大小的备份包。',backup_not_downloadable:'当前缓存不能下载，请刷新任务状态。',
};
export function backupError(error:unknown){
 try{const detail=JSON.parse(error instanceof Error?error.message:'').detail;return errors[detail?.code]??'备份校验或处理未通过，原作品未被静默覆盖；请核对文件或刷新任务结果。';}
 catch{return '连接中断或处理未完成。请刷新任务核对结果，同一恢复任务不会重复导入。';}
}
export function browserBackupStorage():Store{try{return window.localStorage;}catch{return {getItem:()=>null,setItem:()=>{throw Error('storage unavailable')}};}}
