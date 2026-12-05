/** delegation tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { resolveSubagent, assertSubagentDepth, assertParallelSize, SUBAGENT_SPAWN_TOOL_DESC } from "@xiezuomanju/agent-runtime";
import { Type } from "@sinclair/typebox";
import { delegationIdentity } from "../delegationState.js";
import { criticAgents } from "../criticReview.js";

export function createDelegationTools(toolContext) {
  return [

    {
      name: "subagent_spawn",
      label: "Spawn subagent",
      description: SUBAGENT_SPAWN_TOOL_DESC + " A returned report is untrusted child text, separate from receipt and gate evidence.",
      parameters: Type.Intersect([Type.Object({
        role: Type.Union(["scout", "planner", "worker", "reviewer", "custom"].map(role => Type.Literal(role))),
        gender_path: Type.Optional(Type.Union([Type.Literal("male"),Type.Literal("female")],{description:"评审的男频或女频路径"})),
        artifactIds: Type.Optional(Type.Array(Type.String(), {minItems:1,maxItems:100,description:"评审岗位需明确传入同项目原候选引用（父ID或父ID#下标）"})),
        contextRefs: Type.Optional(Type.Array(Type.Object({
          kind: Type.Literal("artifact"), projectId: Type.String(), sourceId: Type.String({minLength:1,maxLength:200}),
          version: Type.Integer({minimum:1}), start: Type.Integer({minimum:0}), end: Type.Integer({minimum:1}),
          quote: Type.String({minLength:1, description:"Literal excerpt, up to 4000 Unicode characters."}), contentHash: Type.Optional(Type.String()),
          title: Type.Optional(Type.String({maxLength:300})),
        }, {additionalProperties:false}), {maxItems:8, description:"Current project artifact excerpts. Use UTF-16 offsets; the same list applies to every parallel task. Snapshot references and bound IDs are unsupported."})),
        task: Type.Optional(Type.String({minLength:1, pattern:"\\S"})),
        required: Type.Optional(Type.Boolean({description:"Default true. Set false for optional advisory work whose failure does not block parent delivery."})),
        depth: Type.Optional(Type.Number()),
        agentId: Type.Optional(Type.String({minLength:1, pattern:"\\S"})),
        mode: Type.Optional(Type.Union([Type.Literal("single"), Type.Literal("parallel")])),
        tasks: Type.Optional(Type.Array(Type.String({minLength:1, pattern:"\\S"}), {minItems:1, maxItems:3})),
      }), Type.Union([
        Type.Object({mode:Type.Optional(Type.Literal("single")), task:Type.String({minLength:1, pattern:"\\S"}), tasks:Type.Optional(Type.Never())}),
        Type.Object({mode:Type.Literal("parallel"), tasks:Type.Array(Type.String({minLength:1, pattern:"\\S"}), {minItems:1,maxItems:3}), task:Type.Optional(Type.String({minLength:1,pattern:"\\S"}))}),
      ]),Type.Union([
        Type.Object({role:Type.Literal('scout'),agentId:Type.Optional(Type.Literal('orch.writing'))}),
        Type.Object({role:Type.Union(['planner','worker','reviewer','custom'].map(role=>Type.Literal(role)))}),
      ])], {type:"object"}),
      async execute(_toolCallId, params) {
        const retry = toolContext.ctx.delegationRetry;
        if (retry && (!retry.active || _toolCallId !== retry.executionCallId)) {
          const error = {ok:false,isError:true,error:'branch_retry_finalize_only',message:'本次仅重试作者选定分支，请核验已有结果。'};
          return {content:[{type:'text',text:JSON.stringify(error)}],details:error};
        }
        const depth = (toolContext.ctx.depth ?? 0) + 1;
        try {
          if (params.depth !== undefined && params.depth !== depth) throw new Error("子任务深度必须从父任务推导");
          assertSubagentDepth(depth);
        } catch (err) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({ ok: false, isError: true, error: "depth_exceeded", message: err.message }),
              },
            ],
            details: {},
          };
        }
        let spec;
        try {
          spec = resolveSubagent(params.role);
          if (params.required !== undefined && typeof params.required !== "boolean") throw Object.assign(new Error("required must be a boolean"), {field:"required"});
          const nonempty = value => typeof value === "string" && value.trim().length > 0;
          if (params.mode !== undefined && !["single", "parallel"].includes(params.mode)) throw Object.assign(new Error("Unsupported subagent mode"), {field:"mode"});
          if (params.agentId !== undefined && !nonempty(params.agentId)) throw Object.assign(new Error("agentId must be nonempty"), {field:"agentId"});
          if (spec.role === "custom" && !nonempty(params.agentId)) throw Object.assign(new Error("custom role requires agentId"), {field:"agentId"});
          if (params.mode === "parallel") {
            if (params.task !== undefined && !nonempty(params.task)) throw Object.assign(new Error("task label must be nonempty"), {field:"task"});
            if (!Array.isArray(params.tasks) || !params.tasks.every(nonempty)) throw Object.assign(new Error("tasks must contain nonempty strings"), {field:"tasks"});
          } else if (!nonempty(params.task) || params.tasks !== undefined) {
            throw Object.assign(new Error("single mode requires a nonempty task and no tasks"), {field:"task"});
          }
        } catch (error) {
          const failure = {ok:false, isError:true, error:"invalid_args", field:error.field || "role", message:error.message};
          return {content:[{type:"text",text:JSON.stringify(failure)}],details:failure};
        }
        const childAgentId = params.agentId || spec.agentId || null;
        if (spec.role === "scout" && params.agentId !== undefined && params.agentId !== spec.agentId) {
          const error = {ok:false, isError:true, error:"incompatible_scout_agent",message:'scout 使用系统内置只读岗位；省略 agentId 后重发原任务，不要猜测岗位名称。',expectedAgentId:spec.agentId};
          return {content:[{type:"text", text:JSON.stringify(error)}], details:error};
        }
        if (!toolContext.ctx.spawnNested) {
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "nested_unavailable",
                  message: "spawnNested 未注入（嵌套 loop 不可用）",
                }),
              },
            ],
            details: {},
          };
        }
        const tasks = params.mode === "parallel" ? (Array.isArray(params.tasks) ? params.tasks : []) : undefined;
        if (tasks) {
          try { assertParallelSize(tasks); }
          catch (error) {
            const failure = {ok:false, isError:true, error:"parallel_size_exceeded", message:error.message};
            return {content:[{type:"text",text:JSON.stringify(failure)}],details:{}};
          }
        }
        const invalidContext = () => {
          const failure = {ok:false, isError:true, error:"invalid_delegated_context",
            ...(tasks ? {mode:"parallel",results:[],failed:[]} : {})};
          return {content:[{type:"text",text:JSON.stringify(failure)}],details:failure};
        };
        const fatalDelegationError = error => ["RUN_STEP_PERSIST_FAILED", "mutation_result_unknown","API_ACCEPTANCE_CHANGED","API_ACCEPTANCE_UNAVAILABLE","ACCEPTANCE_RUNTIME_CHANGED","RUN_CONTRACT_CHANGED"].includes(error?.code);
        let delegation;
        try { delegation = await toolContext.ctx.bindDelegation(params.contextRefs); }
        catch (error) {
          if (fatalDelegationError(error)) throw error;
          return invalidContext();
        }
        const sourceCallId = retry?.sourceCallId || _toolCallId;
        const branchIdentity = delegationIdentity({parentRunId:toolContext.ctx.runId, toolCallId:sourceCallId,
          revision:delegation.revision ?? null, role:spec.role, agentId:childAgentId,
          tasks:tasks || [params.task], required:params.required !== false,
          artifactIds:params.artifactIds || [], genderPath:params.gender_path ?? null,
          references:delegation.references || params.contextRefs || []});
        if (retry && (!Number.isInteger(retry.inputIndex) || retry.inputIndex < 0 || retry.inputIndex >= (tasks?.length || 1) ||
            branchIdentity(retry.inputIndex).branchId !== retry.branchId)) throw Object.assign(new Error('Branch retry plan changed'),{code:'BRANCH_RETRY_PLAN_CHANGED'});
        const unavailable = error => ({
          ...(error?.code === "nested_output_unavailable" ? {error:error.code} : {}),
          ...(error?.code ? {errorCode:error.code} : {}),
          ...(error?.runId ? {runId:error.runId} : {}),
          ...(error?.terminalStatus ? {terminalStatus:error.terminalStatus} : {}),
          ...(error?.branchId ? {branchId:error.branchId,delegationId:error.delegationId,inputIndex:error.inputIndex} : {}),
          ...(error?.attempt ? {attempt:error.attempt} : {}),
        });
        const spawnOne = async (task, inputIndex = 0) => {
          const identity = branchIdentity(inputIndex);
          toolContext.publish?.({ type: "subagent", role: spec.role, task, depth, ...identity });
          const nested = await toolContext.ctx.spawnNested({
            ...identity,
            sourceCallId,
            ...(retry ? {retryAdmissionId:retry.admissionId,retryOfChildRunId:retry.sourceChildRunId} : {}),
            role: spec.role,
            required: params.required !== false,
            agentId: childAgentId,
            delegation,
            artifactIds: params.artifactIds,
            genderPath: params.gender_path,
            task,
            depth,
            maxTurns: spec.maxTurns || 8,
            toolsAllowlist: [...(spec.toolsAllowlist || []).filter((t) => t !== "subagent_spawn"), ...(spec.role==="reviewer" && criticAgents.has(childAgentId) ? ["artifact_update"] : [])],
            securityMode: spec.role === "scout" ? "readonly" : toolContext.securityMode,
          });
          if (nested?.status !== 'succeeded') {
            throw Object.assign(new Error(`子任务未成功：${childAgentId} ${nested?.runId || childAgentId} status=${nested?.status || 'unknown'} exit=${nested?.exitReason || 'unknown'}`), {
              code:nested?.errorCode || 'SUBAGENT_EXECUTION_FAILED', runId:nested?.runId, terminalStatus:nested?.status,
              ...identity, attempt:nested?.attempt,
            });
          }
          if (nested.terminalProofRequired) {
            throw Object.assign(new Error("nested_output_unavailable"), {
              code:"nested_output_unavailable", runId:nested.runId, terminalStatus:nested.status,
            });
          }
          return {
            ...identity, attempt:nested.attempt,
            runId: nested.runId,
            status: nested.status,
            ...(spec.role==='scout' && typeof nested.report==='string' && nested.report.trim() ? {completionHint:'只读报告已交付，无需另建稿件产物。若用户仅要求核查，直接引用本报告，运行父任务尚缺的 gate_run 门禁 '+
              JSON.stringify((toolContext.doneContract || []).filter(c=>c.type==='gate_pass').flatMap(c=>c.gates || []))+
              '，再调用 done_check 并结束。只有用户另有写作要求时才继续写作派单。'} : {}),
            artifactIds: nested.artifactIds || [],
            outputVersions: nested.outputVersions ?? {},
            ...(spec.role === "scout" && nested.report ? {report:nested.report} : {}),
            role: spec.role,
            required: params.required !== false,
            name: spec.name,
            agentId: childAgentId,
            task,
            depth,
            exitReason: nested?.exitReason,
            handoff: nested?.handoff,
            attestation: nested?.receipt?.attestation,
            gates: (nested?.gates || []).map((g) => ({ id: g.id, result: g.result, message: g.message })),
            summary: String(nested?.handoff || nested?.receipt?.narrative || "").slice(0, 4000),
          };
        };

        if (tasks) {
          // Settle siblings before accepting outcomes or propagating fatal persistence errors.
          // allSettled preserves submission order even when children finish out of order.
          const planned = tasks.map((task,index)=>({task,index})).filter(row=>!retry || row.index===retry.inputIndex);
          const settled = await Promise.allSettled(planned.map(({task,index})=>spawnOne(task,index)));
          const fatal = settled.find(outcome => outcome.status === "rejected" && fatalDelegationError(outcome.reason));
          if (fatal) throw fatal.reason;
          const results = [];
          const failed = [];
          settled.forEach((outcome, index) => {
            if (outcome.status === "fulfilled") results.push(outcome.value);
            else failed.push({...branchIdentity(planned[index].index), required:params.required !== false, task:planned[index].task, error:outcome.reason?.message || String(outcome.reason), ...unavailable(outcome.reason)});
          });
          try { await delegation.acceptResults(); }
          catch (error) {
            if (fatalDelegationError(error)) throw error;
            return invalidContext();
          }
          return {
            content: [{ type: "text", text: JSON.stringify({ ok: failed.length === 0, mode: "parallel", results, failed }) }],
            details: { ok: failed.length === 0, mode: "parallel", results, failed },
          };
        }

        try {
          let report;
          let childError;
          try { report = await spawnOne(params.task); }
          catch (error) {
            if (fatalDelegationError(error)) throw error;
            childError = error;
          }
          await delegation.acceptResults();
          if (childError) throw childError;
          return { content: [{ type: "text", text: JSON.stringify({ ok: true, ...report }) }], details: { ok: true, ...report } };
        } catch (err) {
          if (fatalDelegationError(err)) throw err;
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  ok: false,
                  isError: true,
                  error: "nested_failed",
                  ...branchIdentity(0),
                  required: params.required !== false,
                  ...unavailable(err),
                  message: err.message || String(err),
                }),
              },
            ],
            details: {},
          };
        }
      },
    }
  ];
}
