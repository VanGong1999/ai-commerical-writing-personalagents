
export type OntologyApi = {
  ontologySubmit: (input: {
    actionApiName: string;
    projectId: string;
    parameters?: Record<string, unknown>;
    expectedHash?: string;
    actor?: string;
  }) => Promise<{
    ok: boolean;
    runId: string;
    actionApiName: string;
    criteria: unknown[];
    error?: string;
  }>;
  ontologyQuery: (input: {
    function: string;
    projectId: string;
    parameters?: Record<string, unknown>;
  }) => Promise<{ function: string; result: unknown }>;
  ontologyObjects: (projectId: string, typeApiName?: string) => Promise<
    {
      rid: string;
      typeApiName: string;
      status: string;
      properties: Record<string, unknown>;
      contentHash: string;
      version: number;
    }[]
  >;
  ontologyRegistry: () => Promise<Record<string, unknown>>;
  ontologyActionRuns: (projectId: string) => Promise<
    {
      id: string;
      actionApiName: string;
      ok: boolean;
      actor: string;
      startedAt?: string;
      error?: string;
    }[]
  >;
  ontologyScenarios: (projectId: string) => Promise<
    { rid: string; label: string; status: string; baseRids: string[] }[]
  >;
};
