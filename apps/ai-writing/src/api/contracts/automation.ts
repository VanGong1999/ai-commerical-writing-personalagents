import type { ScheduledTask, TaskProposal } from "@xiezuomanju/domain";

export type AutomationApi = {
  listProposals: () => Promise<TaskProposal[]>;
  approveProposal: (id: string) => Promise<TaskProposal>;
  dismissProposal: (id: string) => Promise<TaskProposal>;
  listScheduled: () => Promise<ScheduledTask[]>;
  patchScheduled: (id: string, enabled: boolean) => Promise<ScheduledTask>;
  deleteScheduled: (id: string) => Promise<{ status: string }>;
  patchScheduledPrompt: (
    id: string,
    patch: { enabled?: boolean; prompt?: string },
  ) => Promise<ScheduledTask>;
  createScheduled: (input: {
    botId?:string; prompt?:string;
    id?: string;
    name: string;
    cronOrInterval: string;
    enabled?: boolean;
    ownerScope?: string;
    description?: string;
    payloadTemplate?: Record<string, unknown>;
  }) => Promise<ScheduledTask>;
};
