"""One-layer compatibility and native-role defaults, before authority checks."""
from copy import deepcopy
from ...agent_colleagues import agent_id_from_bot_id,is_agent_colleague_id


def normalize_target(actor,name,args):
    args=deepcopy(args)
    if name in {'invoke_tool','tool_invoke'} and isinstance(args,dict):
        name,args=args.get('name'),args.get('args',{})
    if name=='run_agent' and isinstance(args,dict) and actor and actor.is_system and is_agent_colleague_id(actor.id):
        args['agent_id']=agent_id_from_bot_id(args.get('agent_id') or actor.id)
    elif name=='run_agent' and isinstance(args,dict) and not args.get('agent_id'):
        from ...routers.assistant import _detect_agent
        found=_detect_agent(str(args.get('instruction')or''))
        if found:args['agent_id']=found[0]
    if name=='start_async_task' and isinstance(args,dict):
        tasks=args.get('tasks')
        if isinstance(tasks,list) and tasks:
            for item in tasks:
                if isinstance(item,dict) and not (item.get('agent_id') or item.get('agentId')):item['agent_id']='orch.writing'
        elif not tasks and not args.get('agent_id') and (args.get('instruction') or args.get('goal')):
            from ...routers.assistant import _detect_agent
            found=_detect_agent(str(args.get('instruction')or args.get('goal')))
            args['agent_id']=found[0] if found else 'orch.writing'
    return name,args
