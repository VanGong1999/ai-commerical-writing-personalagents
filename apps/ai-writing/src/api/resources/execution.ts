import type { ExecutionApi } from "../contracts/execution.ts";
import { streamJobEvents } from "../sse.ts";
import { http } from "../transport.ts";
import type { AgentRunWithJob, AgentsOverview, PolicyResumeResult, RunReplay } from "../types/execution.ts";
import type { RevalidationContext, RevalidationResult } from "../types/revalidation.ts";
import type { AgentRun, GateCheck, Job, PromptTemplate, RunDigest } from "@xiezuomanju/domain";


async function resolveJobIdForRun(run: AgentRun): Promise<string | undefined> {
  const qs = run.projectId ? `?project_id=${encodeURIComponent(run.projectId)}` : "";
  const jobs = await http<Job[]>(`/jobs${qs}`);
  const match = jobs.find(
    (j) =>
      j.resultRef === run.id ||
      (j.payload as { runId?: string })?.runId === run.id,
  );
  return match?.id;
}
export const executionApi: ExecutionApi = {
  policyResume: (input) =>
    http<PolicyResumeResult>("/agents/policy/resume", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getRun: (runId) => http<AgentRun>(`/runs/${runId}`),
  getRunDigest: (runId) => http<RunDigest>(`/runs/${encodeURIComponent(runId)}/digest`),
  getRunReplay: (runId) => http<RunReplay>(`/runs/${encodeURIComponent(runId)}/replay`),
  getRevalidationContext:runId=>http<RevalidationContext>(`/runs/${encodeURIComponent(runId)}/revalidation-context`),
  revalidateArtifacts:(runId,body)=>http<RevalidationResult>(`/runs/${encodeURIComponent(runId)}/revalidations`,{method:'POST',body:JSON.stringify(body)}),
  listPrompts: () => http<PromptTemplate[]>("/prompts"),
  validatePrompt: (input) =>
    http<GateCheck[]>("/prompts/validate", { method: "POST", body: JSON.stringify(input) }),
  async createRun(projectId, agentId, options) {
    const run = await http<AgentRunWithJob>("/runs", {
      method: "POST",
      body: JSON.stringify({
        projectId,
        agentId,
        inputJson: options?.inputJson ?? {},
        ...(options?.operatorDecision
          ? { operatorDecision: options.operatorDecision }
          : {}),
      }),
    });
    if (run.jobId) return run;
    // 兼容旧 API：未返回 jobId 时再扫一次
    let jobId: string | undefined;
    try {
      jobId = await resolveJobIdForRun(run);
    } catch {
      jobId = undefined;
    }
    return { ...run, jobId: jobId ?? null };
  },
  async *createRunAndStream(projectId, agentId, options) {
    const run = await executionApi.createRun(projectId, agentId, options);
    yield {
      type: "status",
      status: run.status,
      jobId: run.jobId ?? undefined,
      runId: run.id,
      run,
    };
    if (!run.jobId) return;
    for await (const ev of streamJobEvents(run.jobId, options?.signal)) {
      if (options?.signal?.aborted) break;
      yield { ...ev, run };
    }
  },
  startAutopilot: (projectId, body) =>
    http<{ taskGroupId: string; runIds: string[] }>(
      `/autopilot/start?project_id=${encodeURIComponent(projectId)}`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  listAgentCatalog: (format,projectId) =>
    http(`/agents/catalog?${new URLSearchParams({...format && {format}, ...projectId && {project_id:projectId}})}`),
  getAgentsOverview: (projectId) => http<AgentsOverview>(`/agents/overview?${new URLSearchParams(projectId ? {project_id:projectId} : {})}`),
  listSkills: () => http("/agents/skills"),
  getSkill: (skillId) => http(`/agents/skills/${encodeURIComponent(skillId)}`),
  getStageGraph: (format) => http(`/agents/stages/${encodeURIComponent(format)}`),
  stageLock: (body) =>
    http("/agents/stage-lock", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  steerRun: (runId, message) =>
    http(`/runs/${encodeURIComponent(runId)}/steer`, {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
};
