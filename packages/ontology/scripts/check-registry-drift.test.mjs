import test from 'node:test';
import assert from 'node:assert/strict';
import {statSync, readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

test('registry drift check preserves bytes and mtime even when drift is found', () => {
  const registry = new URL('../ontology-registry.json', import.meta.url);
  const before = readFileSync(registry, 'utf8');
  const timestamp = statSync(registry, {bigint:true}).mtimeNs;
  const result = spawnSync(process.execPath, ['--experimental-strip-types', fileURLToPath(new URL('./check-registry-drift.ts', import.meta.url))], {encoding:'utf8'});
  assert.ok([0,1].includes(result.status), result.stderr);
  assert.equal(readFileSync(registry, 'utf8'), before);
  assert.equal(statSync(registry, {bigint:true}).mtimeNs, timestamp);
});
