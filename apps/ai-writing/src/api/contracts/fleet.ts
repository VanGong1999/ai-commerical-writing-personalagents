import type { FleetCreateInput, FleetCreateResult, FleetListItem, FleetState } from "../types/fleet.ts";

export type FleetApi = {
  createFleet: (input: FleetCreateInput) => Promise<FleetCreateResult>;
  getFleet: (fleetId: string) => Promise<FleetState>;
  listFleets: (projectId: string) => Promise<{ fleets: FleetListItem[]; count: number }>;
  confirmFleetMerge: (
    fleetId: string,
    body?: { note?: string; accept?: boolean },
  ) => Promise<FleetState>;
};
