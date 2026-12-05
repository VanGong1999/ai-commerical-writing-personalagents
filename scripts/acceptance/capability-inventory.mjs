/** Read actual registered contracts. No server, jobs, tools, or models are executed. */
import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { listAgents } from '../../packages/agent-runtime/src/registry.ts';
import { createWritingTools } from '../../services/agent-worker/src/tools.js';
import { buildProviderTool } from '../../services/agent-worker/src/toolSchema.js';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
let cached;
export function liveCapabilityInventory() {
  if (cached) return cached;
  const context = { projectId: 'contract-inventory', publish() {} };
  createWritingTools(context);
  const localPython = resolve(root, 'services/api/.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const python = process.env.CAP_PYTHON || (existsSync(localPython) ? localPython : 'python3');
  const personal = JSON.parse(execFileSync(python, ['-c',
    'import json; from app.personal_agent.catalog import SUPERVISOR_TOOLS_ALL; print(json.dumps(SUPERVISOR_TOOLS_ALL, ensure_ascii=False))'], {
    cwd: root, encoding: 'utf8', timeout: 15000,
    env: { ...process.env, PYTHONPATH: resolve(root, 'services/api') },
  }));
  cached = { worker: { agents: listAgents(), tools: context._allToolsCatalog.map(buildProviderTool) }, personal };
  return cached;
}
