/** API response and input DTOs; no transport or view dependencies. */
import type { ProjectFormat } from "@xiezuomanju/domain";


export type ImportSection = {sectionId:string;title:string;number:number;sourceNumber:number|null;volumeTitle:string|null;start:number;end:number;bodyHash:string;preview:string};
export type ImportTarget = {id:string;title:string;version:number;status:string;bodyHash:string;sameBody:boolean;number:number|null;preview:string;sameOrigin:boolean};
export type ImportPlanSection = ImportSection & {enabled:boolean;targets:ImportTarget[];defaultAction:ImportAction};
export type ImportAction = "create"|"copy"|"replace"|"skip";
export type ImportDecision = {sectionId:string;action:ImportAction;targetId?:string};
export type ImportMapping = {sectionId:string;number:number;title:string;enabled:boolean};
export type ImportPlan = {planHash:string;revision:number;projectId:string|null;format:ProjectFormat;title:string;sections:ImportPlanSection[]};
export type ImportResult = {importId:string;projectId:string;format:ProjectFormat;created:number;replaced:number;skipped:number;excluded:number;message:string;rows:Array<{sectionId:string;number:number;title:string;action:string;artifactId:string|null;version:number|null}>};
export type ImportDraft = {id:string;filename:string;encoding:string;splitMode:string;sourceHash:string;textHash:string;status:string;revision:number;sourceDeleted:boolean;sections:ImportSection[];warnings:string[];plan:ImportPlan|null;result:ImportResult|null;createdAt:string;expiresAt:string};
export type ImportPreviewInput = {expectedRevision:number;projectId?:string;format:ProjectFormat;title:string;mappings:ImportMapping[]};
export type ImportCommitInput = {planHash:string;requestId:string;decisions:ImportDecision[]};
export type ImportTextPage = {sectionId:string;content:string;offset:number;endOffset:number;totalChars:number;nextOffset:number|null;contentHash:string};
