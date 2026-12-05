import type {BackupsApi} from '../contracts/backups.ts';
import {http,httpDownload} from '../transport.ts';
const path=(id:string)=>`/backups/${encodeURIComponent(id)}`;
export const backupsApi:BackupsApi={
 getBackupStatus:()=>http('/backups/status'),
 listBackups:()=>http('/backups'),
 getBackup:id=>http(path(id)),
 createBackupExport:requestId=>http('/backups/exports',{method:'POST',body:JSON.stringify({requestId})}),
 downloadBackup:id=>httpDownload(path(id)+'/download'),
 uploadBackup:file=>{const body=new FormData();body.append('file',file);return http('/backups/restores',{method:'POST',body});},
 previewBackup:(id,expectedRevision)=>http(path(id)+'/preview',{method:'POST',body:JSON.stringify({expectedRevision})}),
 restoreBackup:(id,input)=>http(path(id)+'/restore',{method:'POST',body:JSON.stringify(input)}),
 discardBackup:id=>http(path(id),{method:'DELETE'}),
};
