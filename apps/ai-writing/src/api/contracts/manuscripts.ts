import type { ImportCommitInput, ImportDraft, ImportPlan, ImportPreviewInput, ImportResult, ImportTextPage } from "../types/manuscripts.ts";

export type ManuscriptsApi = {
  createManuscriptImport: (file:File,encoding:string,splitMode:string)=>Promise<ImportDraft>;
  getManuscriptImport: (id:string)=>Promise<ImportDraft>;
  listManuscriptImports: ()=>Promise<Array<{id:string;filename:string;status:string;createdAt:string}>>;
  previewManuscriptImport: (id:string,input:ImportPreviewInput)=>Promise<ImportPlan>;
  commitManuscriptImport: (id:string,input:ImportCommitInput)=>Promise<ImportResult>;
  getImportSection: (id:string,sectionId:string,offset?:number)=>Promise<ImportTextPage>;
  deleteManuscriptImportSource: (id:string)=>Promise<{sourceDeleted:boolean}>;
  discardManuscriptImport: (id:string)=>Promise<{status:string}>;
};
