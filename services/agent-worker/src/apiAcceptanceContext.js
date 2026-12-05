import {AsyncLocalStorage} from 'node:async_hooks';
const context=new AsyncLocalStorage();
export const currentApiAcceptance=()=>context.getStore();
export function acceptanceFailure(code,message){return Object.assign(new Error(message),{code,retryable:false});}
export function isAcceptanceFailure(error){return ['API_ACCEPTANCE_CHANGED','API_ACCEPTANCE_UNAVAILABLE','ACCEPTANCE_RUNTIME_CHANGED','RUN_CONTRACT_CHANGED'].includes(error?.code);}
export function poisonApiAcceptance(error){const active=context.getStore();if(active&&isAcceptanceFailure(error))active.failure=error;return error;}
export function assertApiAcceptanceActive(){const error=context.getStore()?.failure;if(error)throw error;}
export function apiAcceptanceHeaders(path=''){
 assertApiAcceptanceActive();
 const proof=context.getStore()?.proof;
 return proof&&path!=='/acceptance/environment'?{'X-XZM-Acceptance-Hash':proof.hash}:{};
}
export function withApiAcceptance(proof,run){return context.run({proof},run);}
