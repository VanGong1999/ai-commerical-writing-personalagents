"""Typed, complete plan receipts. Recording a plan never starts its tasks."""
from __future__ import annotations

import json
from typing import get_args

from jsonschema import Draft202012Validator
from .schemas import CreateProjectIn

PLAN_BUDGET = 6000
_label = {'type':'string','minLength':1,'maxLength':500,'pattern':r'[^\s\uFEFF]'}
PLAN_PROPERTIES = {
    'goal': {**_label,'maxLength':2000},
    'format': {'type':'string','enum':list(get_args(CreateProjectIn.model_fields['format'].annotation))},
    'steps': {'type':'array','maxItems':64,'items':{
        'type':'object','properties':{
            'stage':{**_label,'maxLength':200},'name':dict(_label),
            'agents':{'type':'array','maxItems':32,'uniqueItems':True,
                      'items':{'type':'string','minLength':1,'maxLength':200,'pattern':r'[^\s\uFEFF]'}},
            'requiresAck':{'type':'boolean'},
        },'anyOf':[{'required':['stage']},{'required':['name']}],
        'additionalProperties':True,
    }},
}
PLAN_REQUIRED = ['goal']
PLAN_PARAMETERS = {'type':'object','properties':PLAN_PROPERTIES,'required':PLAN_REQUIRED,'additionalProperties':False}
_validator = Draft202012Validator(PLAN_PARAMETERS)


def _encoded(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def _failure(code):
    result={'tool':'plan','ok':False,'error':code,'message':(
        '完整计划超过6000 UTF8字节，请减少步骤或扩展说明后重试；本次未更新计划。'
        if code=='plan_response_too_large' else
        '阶段模板暂不可用，请稍后重试或明确提供步骤；本次未更新计划。'
        if code=='plan_format_unavailable' else
        '计划参数无效，请按Schema修正阶段名称、agents数组及requiresAck布尔值；本次未更新计划。')}
    return _encoded(result),result


def plan_result(args, graphs):
    """Return the exact accepted plan or a bounded error; never truncate it."""
    try:
        if not _validator.is_valid(args):
            return _failure('invalid_plan')
        steps=args.get('steps') or []
        fmt=args.get('format','')
        if not steps and fmt:
            try:
                graphs=graphs() if callable(graphs) else graphs
            except (OSError,ValueError,TypeError):
                return _failure('plan_format_unavailable')
            if not isinstance(graphs,dict):
                return _failure('plan_format_unavailable')
            if not graphs.get(fmt):
                return _failure('plan_format_unavailable')
            steps=[{'stage':s['id'],'name':s['name'],'agents':s.get('agentIds',[]),
                    'requiresAck':s.get('requiresUserAck',False)} for s in graphs.get(fmt,[])]
            if not _validator.is_valid({**args,'steps':steps}):
                return _failure('invalid_plan')
        result={'tool':'plan','ok':True,'goal':args['goal'],'format':fmt,'steps':steps,'executionStatus':'planned'}
        text=_encoded(result)
        if len(text.encode('utf-8'))>PLAN_BUDGET:
            return _failure('plan_response_too_large')
        return text,result
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        return _failure('invalid_plan')


def bounded_plan_receipt(text):
    """Only actual causal plan results may opt out of lossy micro-compaction."""
    try:
        if len(text.encode('utf-8'))>PLAN_BUDGET:return False
        value=json.loads(text)
        if not isinstance(value,dict) or value.get('tool')!='plan' or value.get('ok') is not True or value.get('executionStatus')!='planned':
            return False
        args={key:value[key] for key in ('goal','steps')}
        if value.get('format'):args['format']=value['format']
        return _validator.is_valid(args)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        return False
