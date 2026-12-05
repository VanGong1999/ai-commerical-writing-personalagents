import test from 'node:test';
import assert from 'node:assert/strict';
import { assembleApiClients } from '../src/api/assembly.ts';

test('resource assembly preserves the original functions and return values', () => {
  const listProjects = () => ['project'];
  const getConversation = () => ({ id: 'conversation' });
  const api = assembleApiClients({ listProjects }, { getConversation });
  assert.equal(api.listProjects, listProjects);
  assert.equal(api.getConversation, getConversation);
  assert.deepEqual(api.listProjects(), ['project']);
  assert.deepEqual(Object.keys(api).sort(), ['getConversation', 'listProjects']);
});

test('a repeated method cannot silently replace another resource implementation', () => {
  const first = { getProject: () => 'first' };
  assert.throws(() => assembleApiClients(first, { getProject: () => 'second' }), /Duplicate API method: getProject/);
  assert.equal(first.getProject(), 'first');
});

test('duplicate detection uses own keys rather than inherited object methods', () => {
  const toString = () => 'resource';
  assert.equal(assembleApiClients({ toString }).toString(), 'resource');
  assert.throws(() => assembleApiClients({ toString }, { toString }), /Duplicate API method/);
});
