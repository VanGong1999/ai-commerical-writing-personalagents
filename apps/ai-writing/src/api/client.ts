/** Public typed API. Each resource method has one implementation under resources/. */
export type * from "./types/index.ts";
export type { ApiClient } from "./contracts/index.ts";
export { formatLabel } from "./format-labels.ts";
import type { ApiClient } from "./contracts/index.ts";
import { backupsApi } from './resources/backups.ts';
import { assembleApiClients } from "./assembly.ts";
import { automationApi } from "./resources/automation.ts";
import { botsApi } from "./resources/bots.ts";
import { conversationsApi } from "./resources/conversations.ts";
import { crawlerApi } from "./resources/crawler.ts";
import { evaluationApi } from "./resources/evaluation.ts";
import { executionApi } from "./resources/execution.ts";
import { filesApi } from "./resources/files.ts";
import { fleetApi } from "./resources/fleet.ts";
import { jobsApi } from "./resources/jobs.ts";
import { knowledgeApi } from "./resources/knowledge.ts";
import { manuscriptsApi } from "./resources/manuscripts.ts";
import { memoryApi } from "./resources/memory.ts";
import { ontologyApi } from "./resources/ontology.ts";
import { projectsApi } from "./resources/projects.ts";
import { referencesApi } from "./resources/references.ts";
import { settingsApi } from "./resources/settings.ts";
import { systemApi } from "./resources/system.ts";
import { tasksApi } from "./resources/tasks.ts";
import { workbenchApi } from "./resources/workbench.ts";

export const api: ApiClient = assembleApiClients(
  backupsApi,
  automationApi,
  botsApi,
  conversationsApi,
  crawlerApi,
  evaluationApi,
  executionApi,
  filesApi,
  fleetApi,
  jobsApi,
  knowledgeApi,
  manuscriptsApi,
  memoryApi,
  ontologyApi,
  projectsApi,
  referencesApi,
  settingsApi,
  systemApi,
  tasksApi,
  workbenchApi,
);
