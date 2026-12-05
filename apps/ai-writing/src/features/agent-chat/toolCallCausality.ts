import {pairedCalls} from "@xiezuomanju/domain/tool-call-causality";
export {pairedCalls};

type Message={id:string;role:string;botId?:string|null;toolCalls?:unknown;actions?:Record<string,unknown>[];content?:string};
export function toolResultsByDeclaration(messages:Message[]) {
  const protocol=messages.map(message=>({role:message.role,tool_calls:message.toolCalls,actorId:message.botId??null,
    tool_call_id:message.actions?.find(action=>action.type==='tool_result'||action.type==='confirm_pending'||action.type==='paused_for_confirm')?.tool_call_id}));
  const result=new Map<string,Map<string,string>>();
  for (const [declaration,,receipt] of pairedCalls(protocol)) {
    const key=messages[declaration].id;
    const values=result.get(key)||new Map<string,string>();
    values.set(String(protocol[receipt].tool_call_id),messages[receipt].content||'');result.set(key,values);
  }
  return result;
}
