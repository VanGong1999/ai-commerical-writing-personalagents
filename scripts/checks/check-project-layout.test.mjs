import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { execFileSync } from 'node:child_process';
import { checkProjectLayout } from './check-project-layout.mjs';

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'project-layout-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  execFileSync('git', ['init', '--quiet', root]);
  const write = (path, body = '') => { mkdirSync(dirname(join(root,path)), { recursive: true }); writeFileSync(join(root,path), body); };
  write('scripts/checks/project-layout-limits.json', '{}');
  write('scripts/script-migrations.json', '{}');
  write('package.json', JSON.stringify({ scripts: {} }));
  for (const path of ['services/api/app/backups/operations.py', 'services/api/app/personal_agent/registry.py',
    'services/agent-worker/src/tools.js', 'apps/ai-writing/src/api/transport.ts',
    'docs/engineering/project-layout.zh-CN.md', 'docs/engineering/retrospective.zh-CN.md']) write(path);
  return { root, write, failures: () => checkProjectLayout(root).failures };
}
test('rejects large new files and growth of registered legacy files', t => {
  const f = fixture(t);
  assert.deepEqual(f.failures(), []);
  f.write('src/large.ts', '// line\n'.repeat(1000));
  assert.ok(f.failures().some(s => s.includes('1001 lines > 1000')));
  f.write('scripts/checks/project-layout-limits.json', JSON.stringify({ 'src/large.ts': { maxLines: 1001, reason: 'Registered existing module' } }));
  assert.deepEqual(f.failures(), []);
  f.write('src/large.ts', '// line\n'.repeat(1001));
  assert.ok(f.failures().some(s => s.includes('1002 lines > 1001')));
});
test('rejects full copies and API imports back into feature code', t => {
  const f = fixture(t);
  const body = '// source\n'.repeat(100);
  f.write('src/a.ts', body); f.write('src/b.ts', body);
  f.write('apps/ai-writing/src/api/reverse.ts', "import { x } from '../features/page';\n");
  const failures = f.failures();
  assert.ok(failures.some(s => s.includes('complete source copy')));
  assert.ok(failures.some(s => s.includes('API layer imports a feature')));
});
test('rejects stale migrated executables and broken package commands', t => {
  const f = fixture(t);
  f.write('scripts/script-migrations.json', JSON.stringify({ 'scripts/old.py': 'scripts/acceptance/old.py' }));
  f.write('scripts/old.py');
  f.write('package.json', JSON.stringify({ scripts: { check: 'node scripts/checks/missing.mjs' } }));
  const failures = f.failures();
  assert.ok(failures.some(s => s.includes('obsolete executable')));
  assert.ok(failures.some(s => s.includes('missing canonical migrated script')));
  assert.ok(failures.some(s => s.includes('package script check')));
});
