import {isAcceptanceFailure} from './apiAcceptanceContext.js';

export function memoryLookupRows(value){
  if(!Array.isArray(value)||value.some(row=>!row||typeof row!=='object'||Array.isArray(row)||
      row.content!=null&&typeof row.content!=='string')||
      value.length>0&&!value.some(row=>typeof row.path==='string'&&row.path)){
    throw Object.assign(Error('invalid_memory_lookup_response'),{code:'invalid_memory_lookup_response',retryable:false});
  }
  return value;
}

/** No transport text, query, response body or credential belongs in this receipt. */
export function memoryLookupFailure(tool,error,signal){
  if(isAcceptanceFailure(error)||error?.code==='RUN_STEP_PERSIST_FAILED')throw error;
  signal?.throwIfAborted();
  if(error?.name==='AbortError'||error?.code==='ABORT_ERR')throw error;
  const invalid=error?.code==='invalid_memory_lookup_response';
  const inferred=/^([1-5][0-9]{2})(?:\s|$)/.exec(String(error?.message || ''));
  const status=Number.isInteger(error?.status)&&error.status>=100&&error.status<=599?error.status:inferred?Number(inferred[1]):undefined;
  const retryable=invalid?false:typeof error?.retryable==='boolean'?error.retryable:status>=400&&status<500?[408,425,429].includes(status):true;
  const retry=Number(error?.retryAfter);
  const data={ok:false,isError:true,tool,error:invalid?'invalid_memory_lookup_response':'memory_lookup_unavailable',
    source:'memory',sourceState:invalid?'invalid_response':'unavailable',sideEffect:false,retryable,
    ...(status?{sourceStatus:status}:{}),
    ...(Number.isFinite(retry)&&retry>0?{retryAfter:Math.min(3600,Math.ceil(retry))}:{}),
    next:invalid?'记忆服务返回结构不匹配；核对API版本后再试。这不是空命中，不要据此推断原文不存在。':
      '记忆来源暂不可检索；核对服务状态后再试。这不是空命中，不要据此推断原文不存在，也不要原样连续重试。'};
  return {content:[{type:'text',text:JSON.stringify(data)}],details:data,isError:true};
}
