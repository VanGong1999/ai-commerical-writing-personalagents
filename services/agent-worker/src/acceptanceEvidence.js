import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {readFileSync,readdirSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {resolve,dirname,join} from 'node:path';
import {loadSkill} from '@xiezuomanju/agent-runtime';

const root=fileURLToPath(new URL('../../../',import.meta.url));
// Explicit native acceptance dependency boundary. Whole-module hashes are
// conservative: changing an unrelated function in one of these modules also
// requires revalidation. This is not a claim about remote Python code versions.
function acceptanceSources(){
 const paths=['pnpm-lock.yaml','packages/agent-runtime/tool-policies.json','packages/ontology/ontology-registry.json',
  'packages/agent-runtime/package.json','packages/domain/package.json','services/agent-worker/package.json'];
 const walk=dir=>{
  for(const item of readdirSync(resolve(root,dir),{withFileTypes:true})){
   const path=dir+'/'+item.name;
   if(item.isDirectory())walk(path);
   else if(/\.(?:js|ts)$/.test(item.name)&&!item.name.includes('.test.'))paths.push(path);
  }
 };
 for(const dir of ['services/agent-worker/src','packages/agent-runtime/src','packages/domain/src'])walk(dir);
 return paths.sort();
}
export const ACCEPTANCE_SOURCES=acceptanceSources();
const digest=value=>createHash('sha256').update(typeof value==='string'||Buffer.isBuffer(value)?value:JSON.stringify(value)).digest('hex');
const skillValue=skill=>({name:skill?.name,description:skill?.description,body:skill?.body,gates:skill?.gates,locks:skill?.locks});
const changed=(message,components=[])=>Object.assign(new Error(message),{code:'RUN_CONTRACT_CHANGED',retryable:false,changedComponents:components});
function skillPath(path){
 if(typeof path!=='string'||path.startsWith('/')||/[\\%]|(?:^|\/)\.{1,2}(?:\/|$)/.test(path)||!path.endsWith('/SKILL.md'))
  throw changed('Skill 版本来源无效，旧成功结果不能复用。',['skills']);
 return path.replace(/^skills\//,'');
}

export function skillReadVersions(events){
 const seen=new Map();
 for(const event of events){
  const p=event.payload;
  if(event.type!=='tool_result'||p?.name!=='skill_read'||p.status==='error')continue;
  let value;try{value=JSON.parse(p.result);}catch{throw changed('无法核对已读取 Skill 的版本。',['skills']);}
  if(value?.isError||value?.ok===false)continue;
  if(typeof value?.body!=='string')throw changed('缺少已读取 Skill 的正文证明。',['skills']);
  const path=skillPath(value.relativePath),hash=digest(skillValue(value));
  if(seen.has(path)&&seen.get(path)!==hash)throw changed('同次执行使用了不同版本的 Skill，请按当前规则重新验收。',['skills']);
  seen.set(path,hash);
 }
 return [...seen].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([path,hash])=>({path,hash}));
}

const zodRoots=Object.fromEntries([
 ['worker',import.meta.url],['domain',new URL('../../../packages/domain/src/nines-workflow.ts',import.meta.url).href],
].map(([name,url])=>[name,dirname(createRequire(url).resolve('zod/package.json'))]));
function installedRuntime(){
 const hashes=new Map();
 const dependencies=Object.fromEntries(Object.entries(zodRoots).map(([owner,dir])=>{
  if(!hashes.has(dir)){
   const files=[];
   const walk=relative=>{
    for(const item of readdirSync(join(dir,relative),{withFileTypes:true})){
     const name=relative?relative+'/'+item.name:item.name;
     if(item.isDirectory())walk(name);
     else if(/\.(?:js|mjs|cjs)$/.test(item.name)||name==='package.json')files.push([name,digest(readFileSync(join(dir,name)))]);
    }
   };
   walk('');
   hashes.set(dir,{version:JSON.parse(readFileSync(join(dir,'package.json'),'utf8')).version,
    hash:digest(files.sort(([a],[b])=>a<b?-1:a>b?1:0))});
  }
  return [owner,hashes.get(dir)];
 }));
 return{node:process.versions.node,v8:process.versions.v8,icu:process.versions.icu,zod:dependencies};
}

export function createAcceptanceEnvironment({sources,
 read=path=>readFileSync(resolve(root,path)),readSkill=path=>loadSkill('skills/'+path),runtime=installedRuntime}={}){
 const readSources=()=>{
  try{return (sources || acceptanceSources()).map(path=>[path,digest(read(path))]);}
  catch{throw Object.assign(new Error('本地验收实现来源不可读，无法证明当前执行版本。'),{code:'ACCEPTANCE_RUNTIME_CHANGED',retryable:false});}
 };
 const loaded=readSources(),validatorsHash=digest(loaded),loadedRuntime=runtime(),runtimeHash=digest(loadedRuntime);
 const capture=(agent,skill,skills=[],enforcement={enforceDoneContract:true})=>{
  if(digest(readSources())!==validatorsHash||digest(runtime())!==runtimeHash)
   throw Object.assign(new Error('验收源码已变化，但进程仍持有旧模块；请重启 Worker 后核对已有成果。'),{code:'ACCEPTANCE_RUNTIME_CHANGED',retryable:false});
  if(!agent?.id||!Array.isArray(agent.doneContract)||typeof skill?.body!=='string')throw changed('岗位验收来源缺失。');
  for(const item of skills){
   if(!item||typeof item.hash!=='string'||digest(skillValue(readSkill(skillPath(item.path))))!==item.hash)
    throw changed('已读取 Skill 的当前版本发生变化，旧成功结果不能复用。',['skills']);
  }
  const proof={version:1,agentId:agent.id,roleHash:digest({id:agent.id,tools:agent.tools,doneContract:agent.doneContract,skillPath:agent.skillPath}),
   skillHash:digest(skillValue(skill)),validatorsHash,runtime:loadedRuntime,runtimeHash,enforcement,skills};
  return {...proof,hash:digest(proof)};
 };
 const assert=(proof,agent,skill,enforcement={enforceDoneContract:true})=>{
  if(!proof||proof.version!==1||!Array.isArray(proof.skills))throw changed('缺少版本化验收来源证明，旧成功结果不能复用。');
  const {hash,...body}=proof;
  if(digest(body)!==hash)throw changed('验收来源证明内容与指纹不一致。');
  const current=capture(agent,skill,proof.skills,enforcement);
  if(current.hash!==proof.hash){
   const components=['agentId','roleHash','skillHash','validatorsHash','runtimeHash','enforcement','skills'].filter(key=>JSON.stringify(proof[key])!==JSON.stringify(current[key]));
   throw changed('岗位 Skill、Schema、Gate 或工具验收环境已变化；保留旧成果，请按当前规则重新验收。',components);
  }
  return current;
 };
 return{capture,assert};
}
const environment=createAcceptanceEnvironment();
export const captureAcceptance=(agent,skill,skills=[],enforcement)=>environment.capture(agent,skill,skills,enforcement);
export const assertAcceptance=(proof,agent,skill,enforcement)=>environment.assert(proof,agent,skill,enforcement);
export function currentAgentSkill(agent){
 if(!agent?.skillPath)throw changed('当前岗位缺少可核对的 Skill 来源。');
 try{return loadSkill(agent.skillPath);}catch{throw changed('岗位 Skill 来源不可读。',['skills']);}
}
