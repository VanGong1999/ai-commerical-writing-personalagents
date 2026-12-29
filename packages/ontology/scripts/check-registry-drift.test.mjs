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

test('published workflow and short-drama schemas survive registry generation', () => {
  const registry = JSON.parse(readFileSync(new URL('../ontology-registry.json', import.meta.url)));
  const declared = [...registry.objectTypes, ...registry.valueTypes, ...registry.structs];
  const exported = new Set(declared.map(item => item.schemaExport));
  for (const file of ['nines-workflow.ts', 'duanju-charlie.ts']) {
    const source = readFileSync(new URL('../../domain/src/' + file, import.meta.url), 'utf8');
    const names = file === 'nines-workflow.ts'
      ? [...source.matchAll(/export\s*\{([^}]+)\}/g)].flatMap(m => m[1].match(/\b\w+Schema\b/g) || [])
      : [...source.matchAll(/export const (\w+Schema)\s*=/g)].map(m => m[1]);
    assert.ok(names.length > 10);
    for (const name of names) assert.ok(exported.has(name), name);
  }
  assert.ok(registry.structs.some(item => item.schemaExport === 'Instruction7WSchema'));
});
