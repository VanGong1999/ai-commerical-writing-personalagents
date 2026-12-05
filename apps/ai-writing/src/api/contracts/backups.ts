import type {BackupDownload,BackupOperation,BackupResult,BackupRestoreInput,BackupStatus} from '../types/backups.ts';
export type BackupsApi = {
 getBackupStatus:()=>Promise<BackupStatus>;
 listBackups:()=>Promise<BackupOperation[]>;
 getBackup:(id:string)=>Promise<BackupOperation>;
 createBackupExport:(requestId:string)=>Promise<BackupOperation>;
 downloadBackup:(id:string)=>Promise<BackupDownload>;
 uploadBackup:(file:File)=>Promise<BackupOperation>;
 previewBackup:(id:string,expectedRevision:number)=>Promise<BackupOperation>;
 restoreBackup:(id:string,input:BackupRestoreInput)=>Promise<BackupResult>;
 discardBackup:(id:string)=>Promise<{status:string;receiptPreserved?:boolean}>;
};
