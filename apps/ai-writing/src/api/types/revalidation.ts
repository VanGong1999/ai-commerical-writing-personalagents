/** API response and input DTOs; no transport or view dependencies. */


export type RevalidationContext={sourceRunId:string;projectId:string;sourceProof:string;reason:string;unavailableArtifacts:Array<{id:string;title:string;reason:string}>;groups:Array<{
  sourceOwnerRunId:string;agentId:string|null;name:string;definitionHash:string;eligible:boolean;reason:string;
  artifacts:Array<{id:string;title:string;type:string;version:number;deliveredVersion:number;status:string}>;
}>};
export type RevalidationRequest={requestId:string;sourceOwnerRunId:string;expectedSourceProof:string;expectedDefinitionHash:string;artifactVersions:Record<string,number>};
export type RevalidationResult={groupId:string;runId:string;jobId:string;sourceRunId:string};
