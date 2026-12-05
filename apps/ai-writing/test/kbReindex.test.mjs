import test from 'node:test';import assert from 'node:assert/strict';
import { reindexSummary } from '../src/features/jobs/kbReindex.ts';
test('bulk summary exposes partial completion and cached sources',()=>{
 assert.equal(reindexSummary(JSON.stringify({total:3,reindexed:1,failed:1,revoked:1,pending:0,cached:0})),'已更新 1/3 篇；失败 1，来源失效 1，待处理 0');
 assert.equal(reindexSummary(JSON.stringify({total:2,reindexed:2,failed:0,revoked:0,pending:0,cached:1})),'已更新 2/2 篇，复用 1 篇');
 assert.equal(reindexSummary('{"total":2,"reindexed":1}'),'已更新 1/2 篇；失败 0，来源失效 0，待处理 1');
});
test('malformed or impossible source counts never appear as success',()=>{
 for(const value of ['',null,'{}','[]','not json','{"total":1,"reindexed":2}','{"total":2,"reindexed":"2"}','{"total":1,"reindexed":1,"cached":2}'])assert.equal(reindexSummary(value),null);
});
