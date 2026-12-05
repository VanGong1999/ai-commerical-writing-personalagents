/** Provider IDs are unique inside a batch; correlation never spans declarations. */
type ProtocolMessage = {role?:unknown;tool_calls?:unknown;tool_call_id?:unknown;actorId?:unknown};
type Pair=[number,number,number];

export function pairedCalls(messages:ProtocolMessage[]):Pair[] {
  const pairs:Pair[]=[];
  let declaration:number|null=null;
  let calls:unknown[]=[];
  let receipts=new Map<string,number[]>();
  const unknown=Symbol('implicit actor');
  const actor=(message:ProtocolMessage)=>Object.hasOwn(message,'actorId') ? message.actorId : unknown;
  const finish=()=>{
    if (declaration===null) return;
    const ids=calls.map(call=>call && typeof call==='object' ? (call as {id?:unknown}).id : undefined);
    if (ids.some(id=>typeof id!=='string'||!id)||new Set(ids).size!==ids.length) return;
    const indexes=new Map(ids.map((id,index)=>[id,index]));
    const round:Pair[]=[];
    for (const [id,rows] of receipts) {
      const call=indexes.get(id);
      if (call!==undefined && rows.length===1 && actor(messages[declaration])===actor(messages[rows[0]])) round.push([declaration,call,rows[0]]);
    }
    pairs.push(...round.sort((a,b)=>a[2]-b[2]));
  };
  messages.forEach((message,index)=>{
    if (message.role==='tool') {
      const id=message.tool_call_id;
      if (declaration!==null && typeof id==='string' && id) receipts.set(id,[...(receipts.get(id)||[]),index]);
      return;
    }
    finish();declaration=null;calls=[];receipts=new Map();
    if (message.role==='assistant' && Array.isArray(message.tool_calls) && message.tool_calls.length) {
      declaration=index;calls=message.tool_calls;
    }
  });
  finish();return pairs;
}

