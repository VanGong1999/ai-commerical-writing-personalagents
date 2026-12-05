/** project tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";

export function createProjectTools(toolContext) {
  return [

    {
      name: "project_get",
      label: "Get project",
      description: "Fetch current project metadata",
      parameters: Type.Object({}),
      async execute() {
        const p = await api.getProject(toolContext.projectId);
        return { content: [{ type: "text", text: JSON.stringify(p) }], details: {} };
      },
    }
  ];
}
