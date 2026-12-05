"""Canonical native-tool effects shared with the Node executor."""
import json
from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=1)
def _manifest():
    locations=[parent/'packages/agent-runtime/tool-policies.json' for parent in Path(__file__).resolve().parents]
    locations.append(Path('/packages/agent-runtime/tool-policies.json'))
    path=next((p for p in locations if p.is_file()),None)
    if not path:raise RuntimeError('Native tool policy manifest is missing')
    value=json.loads(path.read_text())
    if value.get('version')!=1 or value.get('unknownEffect')!='artifact_write' or not isinstance(value.get('tools'),dict):
        raise RuntimeError('Invalid native tool policy manifest')
    for name,policy in value['tools'].items():
        if policy.get('risk') not in {'read','write','meta'} or policy.get('effect') not in {'none','artifact_write','memory_write','job_enqueue','external_api'}:
            raise RuntimeError('Invalid native tool policy: '+name)
    return value

def tool_policy(name):
    canonical=str(name or '').strip().replace('.','_').lower()
    return _manifest()['tools'].get(canonical)

def declared_tool_effect(name,args=None):
    policy=tool_policy(name)
    if not policy:return _manifest()['unknownEffect']
    if policy.get('actionField'):
        if not isinstance(args,dict):return policy['effect']
        entries=args.get(policy['entriesField'])
        if entries is not None and not isinstance(entries,list):return policy['effect']
        if policy['entriesField'] in args and entries is None:return policy['effect']
        action=args.get(policy['actionField'])
        if policy['actionField'] not in args:action=policy['nonemptyEntriesAction'] if entries else policy['defaultAction']
        if isinstance(action,str) and action in policy['validActions'] and action in policy['readActions']:return 'none'
    return policy['effect']

def native_read_tool_names():
    return frozenset(name for name,policy in _manifest()['tools'].items() if policy['risk']=='read')

def native_tool_names():
    return tuple(_manifest()['tools'])
