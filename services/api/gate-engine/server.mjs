// Pure, versioned JSON-lines RPC. No database, network, model, or tool execution.
import { createInterface } from 'node:readline';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {getAgent} from '../../../packages/agent-runtime/src/registry.ts';
import {revalidationPolicy} from '../../../packages/agent-runtime/src/revalidation.ts';
const root=new URL('../../../',import.meta.url);
const hash=value=>createHash('sha256').update(typeof value==='string'||Buffer.isBuffer(value)?value:JSON.stringify(value)).digest('hex');
const paths=['packages/domain/src/gateRules.ts','packages/domain/src/gates.ts','packages/agent-runtime/src/gates.ts','packages/agent-runtime/src/gates.extended.ts'].sort();
const controlPaths=['packages/agent-runtime/src/registry.ts','packages/agent-runtime/src/revalidation.ts'];
const sourceState=()=>({sharedHash:hash(paths.map(path=>[path,hash(readFileSync(new URL(path,root)))])),entryHash:hash(readFileSync(new URL(import.meta.url))),
 controlHash:hash(controlPaths.map(path=>[path,hash(readFileSync(new URL(path,root)))]))});
const loaded=sourceState();
const identity={version:1,sharedHash:loaded.sharedHash,sourceHash:hash(loaded),runtime:{node:process.versions.node,v8:process.versions.v8,icu:process.versions.icu}};
import * as domain from '../../../packages/domain/src/gates.ts';
import * as basic from '../../../packages/agent-runtime/src/gates.ts';
import * as extended from '../../../packages/agent-runtime/src/gates.extended.ts';

const functions = Object.assign(Object.create(null), domain, basic, extended);
for await (const line of createInterface({input:process.stdin, crlfDelay:Infinity})) {
  let request;
  try {
    request = JSON.parse(line);
    if (request.version !== 1 || !Number.isSafeInteger(request.id) ||
        !Array.isArray(request.args) || !['__acceptance__','__revalidation_policy__'].includes(request.function) && (!Object.hasOwn(functions, request.function) ||
        typeof functions[request.function] !== 'function')) throw new Error('Unsupported gate request');
    if(JSON.stringify(sourceState())!==JSON.stringify(loaded))throw new Error('Gate sources changed after loading; restart engine');
    const agent=request.function==='__revalidation_policy__'?getAgent(request.args[0]):undefined;
    const result = request.function==='__acceptance__'?identity:request.function==='__revalidation_policy__'?
      {id:agent?.id || null,name:agent?.name || '',...revalidationPolicy(agent)}:functions[request.function](...request.args);
    process.stdout.write(JSON.stringify({version:1,id:request.id,ok:true,result})+'\n');
  } catch (error) {
    process.stdout.write(JSON.stringify({version:1,id:request?.id ?? null,ok:false,
      error:{code:'gate_evaluation_error',message:String(error?.message || error)}})+'\n');
  }
}
