/** artifact-comparison tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { allPassed, runGateBattery } from "@xiezuomanju/agent-runtime";

export function createArtifactComparisonTools(toolContext) {
  return [

    {
      name: "diff_artifacts",
      label: "Diff artifacts",
      description: "Compare two artifact markdown bodies",
      parameters: Type.Object({
        leftId: Type.String(),
        rightId: Type.String(),
      }),
      async execute(_toolCallId, params) {
        const rows = await api.listArtifacts(toolContext.projectId);
        const left = rows.find((r) => r.id === params.leftId);
        const right = rows.find((r) => r.id === params.rightId);
        const a = String(left?.bodyMarkdown || "");
        const b = String(right?.bodyMarkdown || "");
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({
                leftLen: a.length,
                rightLen: b.length,
                deltaChars: b.length - a.length,
                same: a === b,
              }),
            },
          ],
          details: {},
        };
      },
    },

    {
      name: "similarity_heuristic",
      label: "Similarity heuristic",
      description: "Char n-gram overlap score then SimilarityRisk gate",
      parameters: Type.Object({
        source: Type.String(),
        draft: Type.String(),
        threshold: Type.Optional(Type.Number()),
      }),
      async execute(_toolCallId, params) {
        function grams(s, n = 2) {
          const t = String(s || "").replace(/\s+/g, "");
          const set = new Set();
          for (let i = 0; i <= t.length - n; i++) set.add(t.slice(i, i + n));
          return set;
        }
        const A = grams(params.source);
        const B = grams(params.draft);
        const shared = [...A].filter(g => B.has(g));
        const inter = shared.length;
        const score = A.size && B.size ? inter / A.size : null;
        const checks = runGateBattery("SimilarityRisk", {
          score,
          threshold: params.threshold ?? 0.72,
        });
        return {
          content: [
            {
              type: "text",
              text: JSON.stringify({ score, sourceBigrams:A.size, draftBigrams:B.size, sharedBigrams:inter, sample:shared.slice(0, 6), advisory:true, passed: allPassed(checks), checks }),
            },
          ],
          details: {},
        };
      },
    }
  ];
}
