/** API response and input DTOs; no transport or view dependencies. */


export type SaveProviderInput = {
  id?: string;
  name: string;
  baseUrl: string;
  apiKey?: string;
  models: string[];
  selectedModel?: string | null;
  enabled: boolean;
  isDefault: boolean;
  pricing?: Record<string, { input?: number; cachedInput?: number; output?: number }>;
};

export type TestProviderInput = {
  baseUrl: string;
  apiKey: string;
  model?: string;
};

export type TestProviderResult = {
  ok: boolean;
  model?: string | null;
  error?: string | null;
};
