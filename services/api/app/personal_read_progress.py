"""Diagnose only literal evidence in the actual model-visible JSON read history."""
import hashlib
import json
from collections import OrderedDict

from .personal_read_pages import BUDGET, encoded
from .personal_vfs_discovery import DISCOVERY_PROPERTIES,discovery_candidates
from .personal_read_reuse import READS, bodies, causal_results, identity, target, valid_packet

_EMPTY='连续读取没有新增证据。核对来源、版本和索引，改用短唯一词或请作者指定章节；空结果不能证明原文不存在。不要原样重复查找。'
_REPEAT='当前同版本范围没有新增原文。复用已有引用，改读未覆盖范围；原文已压缩或确需重新校对时用reread=true。全文阅读按实际next游标分块。'


def fingerprint(value):
    return hashlib.sha256(encoded(value).encode('utf-8')).hexdigest()


class ReadProgressMessage(dict):
    source_slot='read_progress'


class ReadProgressContext(list):
    read_progress_omitted=True


class _Tracker:
    def __init__(self):
        self.coverage=OrderedDict()
        self.groups=OrderedDict()
        self.candidates=OrderedDict()
        self.latest=None

    @staticmethod
    def put(store,key,value,limit=128):
        store.pop(key,None);store[key]=value
        while len(store)>limit:
            store.popitem(last=False)

    def observe(self,name,args,data):
        if not isinstance(args,dict) or not isinstance(data,dict) or data.get('tool')!=name or data.get('error') or data.get('ok') is False or data.get('isError'):
            return None
        new_units=total=found=0
        literal=[]
        if name in READS and valid_packet(data) and identity(data) is not None:
            key=fingerprint(['read',identity(data)])
            total=data['endCharOffset']-data['charOffset']
            ranges=self.coverage.get(key,[])
            literal=bodies(data,'current')
            for body in literal:
                already=sum(max(0,min(b,body['end'])-max(a,body['start'])) for a,b in ranges)
                new_units+=body['end']-body['start']-already
                merged=[]
                for a,b in sorted([*ranges,(body['start'],body['end'])]):
                    if merged and a<=merged[-1][1]:
                        merged[-1]=(merged[-1][0],max(merged[-1][1],b))
                    else:
                        merged.append((a,b))
                ranges=merged[-256:]
            self.put(self.coverage,key,ranges)
            empty=total==0
        elif name in DISCOVERY_PROPERTIES:
            candidates=discovery_candidates(data,name)
            if candidates is None:return None
            key=fingerprint(['discovery',name,data.get('path'),data.get('projectId')])
            for candidate in candidates:
                candidate=fingerprint(candidate)
                if candidate not in self.candidates:
                    found+=1;self.put(self.candidates,candidate,True,2048)
            empty=not candidates and data.get('complete') is True
        else:
            rows=data.get('files') if name=='read_memory' else data.get('artifacts') if name=='list_artifacts' else None
            if not isinstance(rows,list) or data.get('errors'):
                return None
            if not all(isinstance(row,dict) for row in rows):
                return None
            key=fingerprint(['directory',name,data.get('projectId')])
            identifiers=[]
            for row in rows:
                source=row.get('path') if name=='read_memory' else row.get('id')
                if not isinstance(source,str) or not source:
                    continue
                identifiers.append(fingerprint([name,source,row.get('version'),row.get('hash'),row.get('updated_at'),row.get('updatedAt')]))
            if rows and not identifiers:
                return None
            for candidate in identifiers:
                if candidate not in self.candidates:
                    found+=1;self.put(self.candidates,candidate,True,2048)
            empty=not rows
        intentional=args.get('reread') is True and bool(literal)
        streak=0 if new_units or found or intentional else self.groups.get(key,0)+1
        self.put(self.groups,key,streak)
        value={'tool':name,'schema':'read-progress-v1','scopeKey':key,'status':'intentional_reread' if intentional else 'empty' if empty else 'new_evidence' if new_units or found else 'no_new_evidence',
               'newUnits':new_units,'totalUnits':total,'newCandidates':found,
               'offsetUnits':['unicode_codepoint'] if name in READS and identity(data) is not None else [],'noNewStreak':streak}
        if streak>=3 and streak%3==0:
            value['hint']=_EMPTY if empty else ('连续检索没有新增候选。复用已有位置，使用readHint核对原文，或按nextCursor搜索未覆盖范围；不要原样重复调用。' if name in DISCOVERY_PROPERTIES else _REPEAT)
        self.latest=value
        return value

    def restore(self,messages):
        for _,_,name,args,data in causal_results(messages):
            if name in DISCOVERY_PROPERTIES and (data.get('error') or data.get('ok') is False):self.latest=None
            self.observe(name,args,data)


def diagnose_read_result(name,args,text,history,*,call_id=None):
    try:
        expected,_=target(name,args)
        if not isinstance(call_id,str) or not call_id or not isinstance(text,str) or len(text.encode('utf-8'))>BUDGET:
            return None
        paired=[*history,{'role':'tool','tool_call_id':call_id,'content':text}]
        current=next((row for row in causal_results(paired) if row[0]==len(history) and row[1]==call_id and row[2]==expected),None)
        if current is None:
            return None
        _,_,actual,args,data=current
        tracker=_Tracker();tracker.restore(history)
        return tracker.observe(actual,args,data)
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        return None  # Diagnostics cannot fail a completed tool.


def prepare_read_progress(messages):
    """Rebuild a single platform hint before final budgeting, including after compaction."""
    base=[message for message in messages if not isinstance(message,ReadProgressMessage)]
    try:
        tracker=_Tracker();tracker.restore(base)
        hint=(tracker.latest or {}).get('hint')
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        hint=None
    if not hint:
        return base if len(base)!=len(messages) else messages
    slot=ReadProgressMessage(role='system',content='【读取诊断】'+hint)
    index=1 if base and base[0].get('role')=='system' else 0
    return [*base[:index],slot,*base[index:]]
