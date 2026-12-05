/** API response and input DTOs; no transport or view dependencies. */



export type Inspiration = {
  id: string;
  userId: string;
  level: "notion" | "idea" | "concept" | "topic" | string;
  sourceText: string;
  candidates: Array<{
    title?: string;
    logline?: string;
    scores?: Record<string, number>;
    format?: string;
    risk?: string[];
    [key: string]: unknown;
  }>;
  tags: string[];
  formatHint?: string | null;
  createdAt: string;
  updatedAt: string;
};

export type CreateInspirationInput = {
  level?: "notion" | "idea" | "concept" | "topic";
  sourceText: string;
  tags?: string[];
  formatHint?: string | null;
};

export type SwapPlan = {
  id: string;
  userId: string;
  projectId?: string | null;
  sourceDocId?: string | null;
  degree: string;
  mappingJson: Array<Record<string, unknown>>;
  createdAt: string;
  updatedAt: string;
};

export type ComposeSwapResult = {
  degree: string;
  base: { docId: string; title: string };
  sources: Array<{ docId: string; title: string; usedFor: string[] }>;
  mapping: Array<{
    key: string;
    label: string;
    source: string;
    target: string;
    sourceDocId?: string | null;
    sourceDocTitle?: string | null;
    swappable: boolean;
  }>;
  swapPlanId?: string | null;
};

export type CreateSwapPlanInput = {
  projectId?: string | null;
  sourceDocId?: string | null;
  degree?: "one" | "two";
  mappingJson?: Array<Record<string, unknown>>;
};
