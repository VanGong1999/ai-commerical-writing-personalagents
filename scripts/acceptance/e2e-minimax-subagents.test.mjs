import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

test('live subagent smoke enters through the API and verifies persisted delegation evidence',async()=>{
  const folder=await mkdtemp(join(tmpdir(),'subagents-smoke-'));
  let submitted;
  const result={ok:true,status:'succeeded',runId:'child',artifactIds:['artifact'],outputVersions:{artifact:1}};
  const server=createServer(async(req,res)=>{
    let body=''; for await(const chunk of req) body+=chunk;
    let data;
    if(req.method==='POST' && req.url==='/api/v1/projects') data={id:'project'};
    else if(req.method==='POST' && req.url==='/api/v1/runs') {submitted=JSON.parse(body);data={id:'parent',projectId:'project',agentId:'orch.writing'};}
    else if(req.url==='/api/v1/runs/parent') data={id:'parent',status:'succeeded'};
    else if(req.url==='/api/v1/runs/parent/replay') data={steps:[
      {kind:'tool_call',payload:{id:'spawn',name:'subagent_spawn',args:{role:'custom',agentId:'topic.logline_title'}}},
      {kind:'tool_result',payload:{id:'spawn',name:'subagent_spawn',status:'done',result:JSON.stringify(result)}},
      {kind:'subagent',payload:{phase:'admitted',spawning_run_id:'parent',spawned_run_id:'child'}},
      {kind:'tool_call',payload:{child_run_id:'child',name:'skill_read',args:{name:'deliver/logline'}}},
      {kind:'tool_result',payload:{child_run_id:'child',status:'done',artifactWrite:{id:'artifact',projectId:'project',version:1}}},
      {kind:'run_end',payload:{child_run_id:'child',status:'succeeded'}},
    ]};
    else if(req.url==='/api/v1/projects/project/artifacts') data=[{id:'artifact',createdByRunId:'child',type:'logline',version:1}];
    else {res.writeHead(404);res.end(req.url);return;}
    res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try {
    const child=spawn(process.execPath,['scripts/acceptance/e2e-minimax-subagents.mjs'],{env:{...process.env,E2E_PARENT_RUN_ID:'',E2E_API_BASE:`http://127.0.0.1:${server.address().port}`,E2E_SUBAGENT_REPORT:join(folder,'report.json')},stdio:['ignore','pipe','pipe']});
    let output='';child.stdout.on('data',chunk=>output+=chunk);child.stderr.on('data',chunk=>output+=chunk);
    const code=await new Promise(resolve=>child.on('close',resolve));
    assert.equal(code,0,output);
    assert.equal(submitted?.agentId,'orch.writing');
    assert.match(output,/PASS subagent_spawn/);
  } finally {server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await rm(folder,{recursive:true,force:true});}
});
