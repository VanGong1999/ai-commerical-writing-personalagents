"""Pair visible results within their declaration batch; provider IDs stay opaque."""


def paired_calls(messages):
    pairs=[]
    declaration=None;calls=[];receipts={}
    unknown=object()
    def actor(message):return getattr(message,'tool_actor_id',message.get('actorId',unknown))

    def finish():
        if declaration is None:return
        ids=[call.get('id') if isinstance(call,dict) else None for call in calls]
        if any(not isinstance(identity,str) or not identity for identity in ids) or len(set(ids))!=len(ids):return
        indexes={identity:index for index,identity in enumerate(ids)}
        pairs.extend(sorted(((declaration,indexes[identity],rows[0]) for identity,rows in receipts.items()
            if identity in indexes and len(rows)==1 and actor(messages[declaration])==actor(messages[rows[0]])),key=lambda pair:pair[2]))

    for index,message in enumerate(messages):
        if message.get('role')=='tool':
            identity=message.get('tool_call_id')
            if declaration is not None and isinstance(identity,str) and identity:
                receipts.setdefault(identity,[]).append(index)
            continue
        finish();declaration=None;calls=[];receipts={}
        if message.get('role')=='assistant' and isinstance(message.get('tool_calls'),list) and message['tool_calls']:
            declaration=index;calls=message['tool_calls']
    finish()
    return pairs
