"""Reuse literal causal read bodies from the actual model-visible history."""
import copy
import json
import re
import hashlib
from .tool_call_causality import paired_calls
from .personal_read_pages import BUDGET, encoded

READS = {'read', 'read_memory', 'read_artifact'}


def target(name, args):
    if name in {'invoke_tool', 'tool_invoke'}:
        return (args.get('name'), args.get('args') or {}) if isinstance(args, dict) and isinstance(args.get('name'),str) else (None, {})
    return (name,args) if isinstance(name,str) else (None,{})


def body_key(data):
    if data.get('tool')!='read_artifact':
        return 'content'
    field=data.get('field')
    return field if isinstance(field,str) and field in {'bodyMarkdown','bodyJson'} else None


def identity(data):
    if not isinstance(data,dict) or data.get('tool') not in READS or data.get('error') or data.get('ok') is False or data.get('isError'):
        return None
    version = data.get('contentHash')
    start,end = data.get('charOffset'),data.get('endCharOffset')
    if (not isinstance(version,str) or not re.fullmatch('[a-f0-9]{64}',version)
            or data.get('offsetUnit')!='unicode_codepoint' or type(start) is not int or type(end) is not int
            or not 0<=start<=end):
        return None
    if data['tool']=='read_artifact':
        artifact=data.get('artifact')
        if (not isinstance(artifact,dict) or not isinstance(data.get('projectId'),str)
                or artifact.get('projectId')!=data['projectId'] or not isinstance(data.get('artifact_id'),str)
                or artifact.get('id')!=data['artifact_id'] or type(artifact.get('version')) is not int
                or artifact['version']<1 or body_key(data) not in {'bodyMarkdown','bodyJson'}
                or data.get('coverage')!='exact_character_page'):
            return None
        return ('artifact',data['projectId'],data['artifact_id'],artifact['version'],body_key(data),version,data.get('authorizationVersion'))
    path=data.get('path')
    if not isinstance(path,str) or not path:
        return None
    if data['tool']=='read' and data.get('contentFormat')!='raw':
        return None
    if data['tool']=='read_memory' and data.get('coverage')!='exact_character_page':
        return None
    return path,version,data.get('authorizationVersion')


def bodies(data, call_id):
    source = identity(data)
    if source is None:
        return []
    start, end = data['charOffset'], data['endCharOffset']
    if isinstance(data.get(body_key(data)), str):
        segments = [{'offset':start, 'endCharOffset':end, 'text':data[body_key(data)]}]
    else:
        segments = data.get('textSegments') or []
    if not isinstance(segments, list):
        return []
    found = []
    cursor = start
    for segment in segments:
        if not isinstance(segment, dict):
            return []
        a, b, text = segment.get('offset'), segment.get('endCharOffset'), segment.get('text')
        if (type(a) is not int or type(b) is not int or not start <= cursor <= a <= b <= end
                or not isinstance(text, str) or len(text) != b-a):
            return []
        if a < b:
            try:body_hash=hashlib.sha256(json.dumps([source,a,b,text],ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
            except (ValueError,TypeError,RecursionError):return []
            found.append({'source':source,'start':a,'end':b,'text':text,'id':call_id,'bodyHash':body_hash})
        cursor = b
    return found


def valid_packet(data):
    if not isinstance(data,dict) or data.get('tool') not in READS:
        return False
    if data.get('error') == 'read_evidence_compacted' and data.get('needsReread') is True and data.get('complete') is False:
        return True  # An explicit missing-evidence error makes no body claim.
    if identity(data) is None:
        return False
    start,end = data['charOffset'],data['endCharOffset']
    if isinstance(data.get(body_key(data)),str):
        return len(data[body_key(data)]) == end-start
    refs = data.get('reusedRanges')
    segments = data.get('textSegments') or []
    if data.get('reuseVersion') != 1 or not isinstance(refs,list) or not refs or not isinstance(segments,list):
        return False
    if len(bodies(data,'validation')) != len(segments):
        return False
    return all(isinstance(r,dict) and type(r.get('offset')) is int and type(r.get('endCharOffset')) is int
               and start <= r['offset'] < r['endCharOffset'] <= end
               and isinstance(r.get('previousToolCallId'),str) and bool(r['previousToolCallId'])
               and ('previousBodyHash' not in r or isinstance(r['previousBodyHash'],str) and re.fullmatch('[0-9a-f]{64}',r['previousBodyHash'])) for r in refs)


def causal_results(messages):
    """Only unambiguous results inside their own declaration round are evidence."""
    found=[]
    for declaration,call_index,index in paired_calls(messages):
        call=messages[declaration]['tool_calls'][call_index]
        message=messages[index]
        if message.get('failedRead'):continue
        function=call.get('function') or {}
        if not isinstance(function,dict):continue
        try:
            args=function.get('arguments') or '{}'
            args=json.loads(args) if isinstance(args,str) else args
            if not isinstance(args,dict):continue
            name,args=target(function.get('name'),args)
            if not isinstance(name,str) or not isinstance(args,dict):continue
            text=message.get('content') or ''
            if not isinstance(text,str) or len(text.encode('utf-8'))>BUDGET:continue
            data=json.loads(text)
        except (ValueError,TypeError,RecursionError,UnicodeError):continue
        if isinstance(data,dict) and data.get('tool')==name:
            found.append((index,call['id'],name,args,data))
    return found


def frames(messages):
    return [(index,call_id,data) for index,call_id,name,args,data in causal_results(messages)
            if name in READS and valid_packet(data)]


def reuse_tool_result(name, args, text, detail, history):
    name, args = target(name, args)
    if name not in READS or not isinstance(args, dict) or args.get('reread') is True or identity(detail) is None:
        return text, detail
    if not isinstance(detail.get(body_key(detail)), str) or not history:
        return text, detail
    start, end, body = detail['charOffset'], detail['endCharOffset'], detail[body_key(detail)]
    if len(body) != end-start or start == end:
        return text, detail
    records = [record for _, call_id, data in frames(history) for record in bodies(data, call_id)
               if record['source'] == identity(detail) and record['start'] < end and record['end'] > start]
    # Check overlapping literal characters as well as the whole-source hash.
    records = [record for record in records if
               record['text'][max(start,record['start'])-record['start']:min(end,record['end'])-record['start']]
               == body[max(start,record['start'])-start:min(end,record['end'])-start]]
    cursor, gaps, refs = start, [], []
    for record in sorted(records, key=lambda r:(r['start'],-r['end'])):
        a, b = max(start,record['start']), min(end,record['end'])
        if b <= cursor:
            continue
        if a > cursor:
            gaps.append((cursor,a))
        refs.append({'offset':max(cursor,a),'endCharOffset':b,'previousToolCallId':record['id'],'previousBodyHash':record['bodyHash']})
        cursor = b
    if cursor < end:
        gaps.append((cursor,end))
    if not refs:
        return text, detail
    result = {key:value for key,value in detail.items() if key != body_key(detail)}
    result.update(reuseVersion=1, reusedRanges=refs, newChars=sum(b-a for a,b in gaps),
                  overlapChars=sum(r['endCharOffset']-r['offset'] for r in refs),
                  next='复用实际上下文中的已读原文；正文不可见时用相同参数加reread=true。')
    if gaps:
        result.update(sparse=True,textSegments=[{'offset':a,'endCharOffset':b,'text':body[a-start:b-start]} for a,b in gaps])
    else:
        result.update(repeated=True)
    rendered = encoded(result)
    if len(rendered.encode()) < len(text.encode()) and len(rendered.encode()) <= BUDGET:
        return rendered, result
    return text, detail


def _missing_read_evidence(data,missing):
    result={**data,'ok':False,'error':'read_evidence_compacted','needsReread':True,
        'repeated':False,'complete':False,'readComplete':False,'missingReadEvidence':missing,
        'next':'原文引用无法核验或已离开上下文，不能认为已读完整；用相同路径/范围和reread=true重新读取。'}
    if len(encoded(result).encode())>BUDGET:result.pop('missingReadEvidence',None)
    if len(encoded(result).encode())>BUDGET:
        result={'tool':data['tool'],'ok':False,'error':'read_evidence_compacted','needsReread':True,
            'repeated':False,'complete':False,'readComplete':False,
            'next':'原文证据无法核验；按本次工具调用的路径/条目和范围加reread=true恢复。'}
    return result


def verify_visible_references(messages):
    """Annotate missing evidence in the model view; never rewrite author history."""
    visible,replacements,seen=[],{},{}
    decoded={row[0]:row for row in causal_results(messages)}
    protocol={receipt:messages[receipt]['tool_call_id'] for _,_,receipt in paired_calls(messages)}
    for index,message in enumerate(messages):
        row=decoded.get(index)
        if row is not None:
            _,call_id,name,_,data=row
            if name in READS:
                reference_claim=data.get('reuseVersion')==1 or data.get('repeated') is True or data.get('sparse') is True or 'reusedRanges' in data
                missing=[]
                if reference_claim and data.get('error')!='read_evidence_compacted':
                    claimed={key:value for key,value in data.items() if key!=body_key(data)}
                    if not valid_packet(claimed):missing=[{'reason':'invalid_read_reference'}]
                    else:
                        for reference in data['reusedRanges']:
                            a,b=reference['offset'],reference['endCharOffset']
                            if not any(old['id']==reference['previousToolCallId'] and old['source']==identity(data)
                                and (old['bodyHash']==reference['previousBodyHash'] if 'previousBodyHash' in reference else seen.get(old['id'])==1)
                                and old['start']<=a and old['end']>=b for old in visible):missing.append(reference)
                if missing:
                    data=_missing_read_evidence(data,missing)
                    changed=copy.copy(message);changed['content']=encoded(data);replacements[index]=changed
                if valid_packet(data):visible.extend(bodies(data,call_id))
        if index in protocol:
            call_id=protocol[index];seen[call_id]=seen.get(call_id,0)+1
    return [replacements.get(i,message) for i,message in enumerate(messages)] if replacements else messages
