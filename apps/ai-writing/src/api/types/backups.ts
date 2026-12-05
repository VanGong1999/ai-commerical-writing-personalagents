export type BackupSummary = {
 projects:number; artifacts:number; versions:number; memories:number; documents:number;
 dependencyCount:number;knowledgeIndexRebuildRequired:boolean; sourceCreatedAt:string; projectTitles:string[]; scope:string;
};
export type BackupDependency = {kind:string;status?:string;name?:string;id?:string;reason?:string;table?:string;column?:string;targetTable?:string;targetId?:string};
export type BackupPreview = {
 planHash:string;targetHash:string;canRestore:boolean;conflictCount:number;
 conflicts:Array<{table:string;reason:string;id?:string;count?:number}>;
 insertCount:number;preservedConfiguration:number;preservedMetadata:number;dependencyCount:number;knowledgeIndexRebuildRequired:boolean;dependencies:BackupDependency[];
};
export type BackupResult = {
 operationId:string;packageHash:string;projectIds:string[];restoredRows:number;preservedConfiguration:number;preservedMetadata:number;
 dependencyCount:number;knowledgeIndexRebuildRequired:boolean;executionStopped:boolean;message:string;
};
export type BackupOperation = {
 id:string;kind:'export'|'restore';status:'preparing'|'ready'|'committing'|'committed'|'failed'|'expired'|'discarded';
 packageHash:string|null;packageSize:number;summary:Partial<BackupSummary>;preview:Partial<BackupPreview>|null;
 result:Partial<BackupResult>|null;revision:number;errorCode:string|null;
 createdAt:string;expiresAt:string;completedAt:string|null;
};
export type BackupStatus = {dataLocation:string;allocatedBytes:number;lastGeneratedAt:string|null;maxPackageBytes:number;note:string};
export type BackupRestoreInput = {requestId:string;planHash:string;acknowledgeDependencies:true};
export type BackupDownload = {blob:Blob;filename:string};
