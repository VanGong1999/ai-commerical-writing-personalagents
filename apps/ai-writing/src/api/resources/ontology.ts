import type { OntologyApi } from "../contracts/ontology.ts";
import { http } from "../transport.ts";

export const ontologyApi: OntologyApi = {
  ontologySubmit: (input: {
    actionApiName: string;
    projectId: string;
    parameters?: Record<string, unknown>;
    expectedHash?: string;
    actor?: string;
  }) =>
    http<{
      ok: boolean;
      runId: string;
      actionApiName: string;
      criteria: unknown[];
      error?: string;
    }>("/ontology/actions/submit", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  ontologyQuery: (input: {
    function: string;
    projectId: string;
    parameters?: Record<string, unknown>;
  }) =>
    http<{ function: string; result: unknown }>("/ontology/query", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  ontologyObjects: (projectId: string, typeApiName?: string) =>
    http<
      {
        rid: string;
        typeApiName: string;
        status: string;
        properties: Record<string, unknown>;
        contentHash: string;
        version: number;
      }[]
    >(
      `/ontology/projects/${projectId}/objects${typeApiName ? `?typeApiName=${encodeURIComponent(typeApiName)}` : ""}`,
    ),
  ontologyRegistry: () => http<Record<string, unknown>>("/ontology/registry"),
  ontologyActionRuns: (projectId: string) =>
    http<
      {
        id: string;
        actionApiName: string;
        ok: boolean;
        actor: string;
        startedAt?: string;
        error?: string;
      }[]
    >(`/ontology/projects/${projectId}/actions`),
  ontologyScenarios: (projectId: string) =>
    http<{ rid: string; label: string; status: string; baseRids: string[] }[]>(
      `/ontology/projects/${projectId}/scenarios`,
    ),
};
