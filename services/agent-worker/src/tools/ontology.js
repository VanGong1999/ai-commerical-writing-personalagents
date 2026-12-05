/** ontology tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { typedRole } from "../typedRoleOutput.js";
import { api } from "../apiClient.js";

export function createOntologyTools(toolContext) {
  return [

    {
      name: "ontology_action",
      label: "Ontology Action",
      description:
        "提交 Writing Ontology Action（唯一写路径）。常用：UpsertObject、UpsertStoryGraph、UpsertForeshadow、AdoptObject、LogicAck、LinkExpectationToGraph、CreateScenario、MergeScenario。已映射类型（core_hook/character/episode_outline/story_graph/episode_graph/foreshadow_ledger/expectation_conflict/manuscript/master_outline/framework/character_graph）禁止绕过本工具直写。",
      parameters: Type.Object({
        actionApiName: Type.String(),
        parameters: Type.Optional(Type.Any()),
        expectedHash: Type.Optional(Type.String()),
      }),
      async execute(_toolCallId, params) {
        if (typedRole(toolContext.parentAgentId)) throw new Error("此工种使用 artifact_create 提交结构化正文，以便校验字段并关联本次运行");
        const result = await api.ontologySubmit({
          actionApiName: params.actionApiName,
          projectId: toolContext.projectId,
          actor: `agent:${toolContext.parentAgentId || "worker"}`,
          parameters: params.parameters || {},
          expectedHash: params.expectedHash,
          jobId: toolContext.jobId,
        });
        toolContext.publish({ type: "ontology_action", title: params.actionApiName });
        return {
          content: [{ type: "text", text: JSON.stringify(result) }],
          details: {},
        };
      },
    },

    {
      name: "ontology_query",
      label: "Ontology Query",
      description:
        "调用 Ontology Function：objectSet|searchAround|sliceForBible|renderObjectView|listMappedArtifactTypes。写下一集前用 sliceForBible，勿塞全文。",
      parameters: Type.Object({
        function: Type.String(),
        parameters: Type.Optional(Type.Any()),
      }),
      async execute(_toolCallId, params) {
        const result = await api.ontologyQuery({
          function: params.function,
          projectId: toolContext.projectId,
          parameters: params.parameters || {},
        });
        return {
          content: [{ type: "text", text: JSON.stringify(result) }],
          details: {},
        };
      },
    }
  ];
}
