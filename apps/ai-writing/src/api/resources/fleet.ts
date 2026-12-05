import type { FleetApi } from "../contracts/fleet.ts";
import { http } from "../transport.ts";
import type { FleetCreateResult, FleetListItem, FleetState } from "../types/fleet.ts";

export const fleetApi: FleetApi = {
  createFleet: (input) =>
    http<FleetCreateResult>("/agents/fleet", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getFleet: (fleetId) => http<FleetState>(`/agents/fleet/${encodeURIComponent(fleetId)}`),
  listFleets: (projectId) =>
    http<{ fleets: FleetListItem[]; count: number }>(
      `/agents/fleets?projectId=${encodeURIComponent(projectId)}`,
    ),
  confirmFleetMerge: (fleetId, body) =>
    http<FleetState>(`/agents/fleet/${encodeURIComponent(fleetId)}/confirm-merge`, {
      method: "POST",
      body: JSON.stringify(body ?? { accept: true }),
    }),
};
