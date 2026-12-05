import type { ReferencesApi } from "../contracts/references.ts";
import { http } from "../transport.ts";

export const referencesApi: ReferencesApi = {
  getContextArtifactText: (artifactId) => http(`/context/artifacts/${encodeURIComponent(artifactId)}/text`),
  resolveContextRefs: (refs) => http("/context/resolve", { method: "POST", body: JSON.stringify({refs}) }),
};
