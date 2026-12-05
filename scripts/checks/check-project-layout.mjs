/** Repository structure contract. No service startup, file writes, or model calls. */
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export function checkProjectLayout(root) {
const read = path => readFileSync(resolve(root, path), 'utf8');
const limits = JSON.parse(read('scripts/checks/project-layout-limits.json'));
const moves = JSON.parse(read('scripts/script-migrations.json'));
const files = [...new Set(execFileSync('git', ['ls-files', '-co', '--exclude-standard', '-z'], { cwd: root, encoding: 'utf8' }).split('\0'))]
  .filter(path => /\.(?:py|[cm]?js|tsx?)$/.test(path) && existsSync(resolve(root, path)));
const failures = [];
const bodies = new Map();
for (const path of files) {
  const source = read(path);
  const count = source.split('\n').length;
  const limit = limits[path]?.maxLines ?? 1000;
  if (count > limit) failures.push(`${path}: ${count} lines > ${limit}; split by responsibility before adding code`);
  if (/^scripts\/[^/]+\.(?:py|[cm]?js)$/.test(path)) failures.push(`${path}: executable scripts belong in a purpose directory`);
  if (count >= 100) {
    const hash = createHash('sha256').update(source.trim()).digest('hex');
    if (bodies.has(hash)) failures.push(`${path}: complete source copy of ${bodies.get(hash)}`);
    bodies.set(hash, path);
  }
  if (/^apps\/ai-writing\/src\/api\//.test(path) && /from\s+['"][^'"]*\/features\//.test(source)) failures.push(`${path}: API layer imports a feature`);
}
for (const [old, current] of Object.entries(moves)) {
  if (existsSync(resolve(root, old))) failures.push(`${old}: obsolete executable still exists alongside ${current}`);
  if (!existsSync(resolve(root, current))) failures.push(`${current}: missing canonical migrated script`);
}
for (const [name, command] of Object.entries(JSON.parse(read('package.json')).scripts)) {
  for (const match of command.matchAll(/(?:node|bash|python3?)\s+(?:--[^\s]+\s+)*(scripts\/[^\s]+)/g)) {
    if (!existsSync(resolve(root, match[1]))) failures.push(`package script ${name}: missing ${match[1]}`);
  }
}
for (const required of ['services/api/app/backups/operations.py', 'services/api/app/personal_agent/registry.py',
  'services/agent-worker/src/tools.js', 'apps/ai-writing/src/api/transport.ts',
  'docs/engineering/project-layout.zh-CN.md', 'docs/engineering/retrospective.zh-CN.md']) {
  if (!existsSync(resolve(root, required))) failures.push(`${required}: missing authoritative entry`);
}
for (const path of Object.keys(limits)) {
  if (!files.includes(path)) failures.push(`${path}: remove stale size exception`);
  else if (read(path).split('\n').length <= 1000) failures.push(`${path}: no longer needs a size exception`);
}
return { failures, sources: files.length, migrations: Object.keys(moves).length, exceptions: Object.keys(limits).length };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const result = checkProjectLayout(resolve(dirname(fileURLToPath(import.meta.url)), '../..'));
  if (result.failures.length) {
    process.stderr.write(result.failures.join('\n') + '\n');
    process.exitCode = 1;
  } else console.log(`Structure checked: ${result.sources} sources, ${result.migrations} migrated scripts; ${result.exceptions} existing large files have explicit ceilings.`);
}
