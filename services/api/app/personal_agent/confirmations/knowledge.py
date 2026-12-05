"""Dedicated self-report admission; worker tool names never grant API tools."""
from fastapi import HTTPException
from ...knowledge_colleague import colleague, resolve_agent, validate_reference_ids, selected_references
from ...context_refs import refs_from_evidence
from ..catalog import SUPERVISOR_TOOLS_ALL


def validated_self_dispatch(session, conv, identity, name, args, action, evidence):
    if (name != 'run_agent' or not identity or args.get('agent_id') != identity
            or args.get('project_id') != conv.project_id or action.get('editable') is not False
            or not isinstance(action.get('knowledgeSources'), list)):
        raise HTTPException(409, detail={'code':'confirmation_knowledge_changed'})
    actor = colleague(session, identity, conv.user_id, conv.project_id)
    if actor.trust_level<=0 or not (actor.execution or {}).get('enabled'):
        raise HTTPException(409, detail={'code':'confirmation_knowledge_changed'})
    validate_reference_ids(actor.execution, [('kb_doc',doc) for doc in action['knowledgeSources']])
    refs = refs_from_evidence(evidence or [])
    if set(action['knowledgeSources']) != {ref.get('sourceId') for ref in refs}:
        raise HTTPException(409, detail={'code':'confirmation_knowledge_sources_changed'})
    if refs:
        selected_references(session, actor, conv.project_id, refs)
    if not resolve_agent(session, identity, conv.project_id, conv.user_id).get('custom'):
        raise HTTPException(409, detail={'code':'confirmation_knowledge_changed'})
    return actor, [tool for tool in SUPERVISOR_TOOLS_ALL if tool['function']['name']=='run_agent']
