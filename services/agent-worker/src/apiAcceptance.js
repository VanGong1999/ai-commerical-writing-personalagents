import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {currentApiAcceptance,acceptanceFailure,poisonApiAcceptance,isAcceptanceFailure} from './apiAcceptanceContext.js';
const root=new URL('../../../',import.meta.url);
const hash=value=>createHash('sha256').update(typeof value==='string'||Buffer.isBuffer(value)?value:JSON.stringify(value)).digest('hex');
const canonical=value=>Array.isArray(value)?value.map(canonical):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(key=>[key,canonical(value[key])])):value;
const paths=['packages/domain/src/gateRules.ts','packages/domain/src/gates.ts','packages/agent-runtime/src/gates.ts','packages/agent-runtime/src/gates.extended.ts'].sort();
export function sharedGateHash(){return hash(paths.map(path=>[path,hash(readFileSync(new URL(path,root)))]));}
const loadedShared=sharedGateHash();
const hex=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
export function validateApiAcceptance(proof){
 const bad=()=>{throw acceptanceFailure('API_ACCEPTANCE_UNAVAILABLE','API 未提供完整、可验证的验收版本。请检查 API/Gate 状态。');};
 if(!proof||proof.version!==1||!hex(proof.hash)||!hex(proof.python?.sourceHash)||!hex(proof.gate?.sourceHash)||!hex(proof.gate?.sharedHash)||proof.gate?.version!==1||!proof.python.runtime||proof.python.runtime.importPolicy?.mode!=='source-isolated-v1'||!proof.gate.runtime)bad();
 const {hash:digest,...body}=proof;if(hash(canonical(body))!==digest)bad();
 if(sharedGateHash()!==loadedShared||proof.gate.sharedHash!==loadedShared||['node','v8','icu'].some(key=>proof.gate.runtime[key]!==process.versions[key]))
  throw acceptanceFailure('API_ACCEPTANCE_CHANGED','API 与 Worker 的共享 Gate 规则或 Node 运行版本不一致，请统一部署版本后重试。');
 return proof;
}
export async function loadApiAcceptance(api){
 try{return validateApiAcceptance(await api.getAcceptanceEnvironment());}
 catch(error){throw poisonApiAcceptance(isAcceptanceFailure(error)?error:acceptanceFailure('API_ACCEPTANCE_UNAVAILABLE','无法核对 API 验收版本，已停止执行，请检查 API/Gate 服务。'));}
}
export async function recheckApiAcceptance(api){
 const expected=currentApiAcceptance()?.proof;
 if(!expected)throw acceptanceFailure('API_ACCEPTANCE_UNAVAILABLE','缺少本次执行的 API 验收版本。');
 const current=await loadApiAcceptance(api);
 if(current.hash!==expected.hash)throw poisonApiAcceptance(acceptanceFailure('API_ACCEPTANCE_CHANGED','API 验收版本在执行中发生变化，旧成果已保留，请按当前版本重新核对。'));
 return current;
}
export function assertApiReceipt(result,expected=currentApiAcceptance()?.proof){
 if(!expected)return; // Local-only validation helpers do not attest a remote process.
 if(result?.receipt?.apiAcceptance?.hash!==expected.hash)
  throw acceptanceFailure('RUN_CONTRACT_CHANGED','成功收据缺少当前 API 验收版本，或远端规则已变化；旧交付暂不复用。');
 validateApiAcceptance(result.receipt.apiAcceptance);
}
