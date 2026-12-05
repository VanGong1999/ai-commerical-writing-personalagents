import type { SystemApi } from "../contracts/system.ts";
import { http } from "../transport.ts";

export const systemApi: SystemApi = {
  listActivity: (projectId, limit) => {
    const sp = new URLSearchParams();
    if (projectId) sp.set("projectId", projectId);
    if (limit) sp.set("limit", String(limit));
    return http(`/activity?${sp}`);
  },
  fsLs: (path = "/") => http(`/fs/ls?path=${encodeURIComponent(path)}`),
  reset() {
    /* no-op */
  },
};
