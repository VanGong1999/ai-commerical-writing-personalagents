import type { JobsApi } from "../contracts/jobs.ts";
import { streamJobEvents } from "../sse.ts";
import { http } from "../transport.ts";
import type { KbReindexSourcesResult } from "../types/knowledge.ts";
import type { Job } from "@xiezuomanju/domain";

export const jobsApi: JobsApi = {
  getJob: (jobId) => http<Job>(`/jobs/${jobId}`),
  getJobEvents: (jobId, signal) => streamJobEvents(jobId, signal),
  cancelJob: (jobId) =>
    http<Job>(`/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" }),
  getKbReindexSources: (jobId, offset = 0) => http<KbReindexSourcesResult>(`/jobs/${jobId}/kb-sources?offset=${offset}&limit=100`),
  listJobs: (projectId) =>
    http(`/jobs${projectId ? `?projectId=${encodeURIComponent(projectId)}` : ""}`),
  getRetryContext: (jobId) => http(`/jobs/${encodeURIComponent(jobId)}/retry-context`),
  retryJob: (jobId, editorialRevision) =>
    http(`/jobs/${encodeURIComponent(jobId)}/retry`, { method: "POST",
      ...(editorialRevision ? {body: JSON.stringify({ editorialRevision })} : {}) }),
  getBranchRetryContext: jobId => http(`/jobs/${encodeURIComponent(jobId)}/branch-retry-context`),
  retryBranchJob: (jobId,branchRetry) => http(`/jobs/${encodeURIComponent(jobId)}/retry`,{method:'POST',body:JSON.stringify({branchRetry})}),
};
