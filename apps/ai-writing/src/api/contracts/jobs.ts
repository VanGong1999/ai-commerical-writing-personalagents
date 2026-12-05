import type { JobEvent } from "../sse.ts";
import type { BranchRetryContext, BranchRetryRequest, EditorialRevision, RetryContext } from "../types/execution.ts";
import type { KbReindexSourcesResult } from "../types/knowledge.ts";
import type { Job } from "@xiezuomanju/domain";

export type JobsApi = {
  getJob: (jobId: string) => Promise<Job>;
  getJobEvents: (jobId: string, signal?: AbortSignal) => AsyncIterable<JobEvent>;
  cancelJob: (jobId: string) => Promise<Job>;
  getKbReindexSources: (jobId: string, offset?: number) => Promise<KbReindexSourcesResult>;
  listJobs: (projectId?: string) => Promise<Job[]>;
  getRetryContext: (jobId: string) => Promise<RetryContext>;
  retryJob: (jobId: string, editorialRevision?: EditorialRevision) => Promise<Job>;
  getBranchRetryContext: (jobId:string) => Promise<BranchRetryContext>;
  retryBranchJob: (jobId:string,request:BranchRetryRequest) => Promise<Job>;
};
