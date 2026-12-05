// Deterministic unit-test identity. Real-provider acceptance uses the actual API endpoint.
import {createHash} from 'node:crypto';
import {api} from '../../src/apiClient.js';
import {sharedGateHash} from '../../src/apiAcceptance.js';
const canonical=x=>Array.isArray(x)?x.map(canonical):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
export function apiProof(){
 const body={version:1,python:{sourceHash:'a'.repeat(64),runtime:{python:'unit-fixture',importPolicy:{mode:'source-isolated-v1'}}},gate:{version:1,sharedHash:sharedGateHash(),sourceHash:'b'.repeat(64),runtime:{node:process.versions.node,v8:process.versions.v8,icu:process.versions.icu}}};
 return {...body,hash:createHash('sha256').update(JSON.stringify(canonical(body))).digest('hex')};
}
export function installApiAcceptance(t){t.mock.method(api,'getAcceptanceEnvironment',async()=>apiProof());}
