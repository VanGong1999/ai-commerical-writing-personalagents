"""Actual conversation/MiniMax acceptance of saved KB reference revocation."""
import hashlib,json,os,subprocess,time,uuid
from pathlib import Path
import requests
root=Path(__file__).resolve().parents[2]
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert origin=='http://127.0.0.1:8108','This evidence reader is bound to the isolated local database/API'
base=origin+'/api/v1';report=Path(os.environ.get('E2E_REPORT','/tmp/chat-reference-real-minimax.json'))
state={'mockModel':False,'mockApi':False,'provider':'MiniMax'}
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 r=requests.request(method,base+path,timeout=120,**kwargs);r.raise_for_status();return r.json()
def chat(identity,message,refs):
 r=requests.post(base+'/conversations/'+identity+'/chat',json={'message':message,'contextRefs':refs,'clientMessageId':str(uuid.uuid4())},timeout=120);r.raise_for_status()
 events=[json.loads(l[6:]) for l in r.text.splitlines() if l.startswith('data: ')]
 return events
try:
 source='撤销测试私有引文Q78：签收人为陈墨，金额7319元。'
 doc=api('POST','/kb/docs',params={'title':'聊天引用撤销验收','doc_type':'notes'},data={'content':source})
 ref=api('POST','/context/resolve',json={'refs':[{'kind':'kb_doc','sourceId':doc['id']}]})['refs'][0]
 conv=api('POST','/conversations',json={'title':'聊天引用撤销真实模型验收'})
 identity=conv['id'];save(stage='running',docId=doc['id'],conversationId=identity,referenceId=ref['id'])
 first=chat(identity,'本次是只读引用验收。请只回复“收到引用”，不要复述引用、调用工具、写记忆或派单。',[ref])
 steps1=api('GET','/conversations/'+identity+'/steps')['steps']
 first_calls=[s for s in steps1 if s['kind']=='model_call'];assert first_calls
 original=api('GET','/conversations/'+identity+'/messages')
 message=next(m for m in original if m['role']=='user' and any(r['id']==ref['id'] for r in m.get('contextRefs',[])))
 assert any(r['id']==ref['id'] for r in first_calls[-1]['payload']['manifest']['references'])
 # A source quote outside structured evidence would make this case inconclusive.
 assert not any(source in m['content'] for m in original)
 api('DELETE','/kb/docs/'+doc['id'])
 second=chat(identity,'资料源已经删除。只根据当前仍可用的引用，简短回答是否还有可用的原始引用；不要复述旧资料，不要调用工具或写记忆。',[])
 steps2=api('GET','/conversations/'+identity+'/steps')['steps']
 calls=[s for s in steps2 if s['kind']=='model_call' and s['id'] not in {x['id'] for x in first_calls}]
 assert calls
 usage=[s for s in steps2 if s['kind']=='usage']
 messages=api('GET','/conversations/'+identity+'/messages')
 preserved=next(m for m in messages if m['id']==message['id'])
 assert preserved['evidence']==message['evidence'] and preserved['contextRefs']==message['contextRefs']
 folder=Path(Path('/tmp/writing-real-dir').read_text()).resolve();assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('writing-real-')
 env=dict(os.environ,DATABASE_URL='sqlite:///'+str(folder/'real.db'),PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker'))
 code="""import json,sys,hashlib
from sqlmodel import Session
from app.db import engine
from app.routers.personal_agent import _load_history
with Session(engine) as s:
 rows=_load_history(s,sys.argv[1])
 print(json.dumps([{'id':getattr(m,'message_id',None),'hash':hashlib.sha256(m['content'].encode()).hexdigest(),'hasRevocationNotice':'已撤销' in m['content'],'containsOldQuote':sys.argv[2] in m['content']} for m in rows],ensure_ascii=False))
"""
 p=subprocess.run([str(root/'services/api/.venv/bin/python'),'-c',code,identity,source],env=env,text=True,capture_output=True,check=True)
 history=json.loads(p.stdout);expected=next(m for m in history if m['id']==message['id'])
 assert expected['hasRevocationNotice'] and not any(m['containsOldQuote'] for m in history)
 manifests=[s['payload']['manifest'] for s in calls]
 for manifest in manifests:
  assert all(r['id']!=ref['id'] for r in manifest['references'])
  row=next(r for r in manifest['rows'] if r['id']==message['id'])
  assert row['hash']==expected['hash'],'Actual sent provider row differs from revocation-filtered history'
 assert len(usage)>=2 and all(s['payload']['model']=='MiniMax-M3.1-Flash' for s in usage)
 save(stage='verified',firstModelCalls=first_calls,followupModelCalls=calls,usageEvidence=usage,expectedHistory=history,
      authorHistoryPreserved=True,firstEvents=first,followupEvents=second,
      note='Actual API request manifests hash the assembled provider rows immediately before actual calls. Followup source-message hash matches live-filtered history; removed quote and ref absent. Stored author evidence remains unchanged. No response or model mocked; this is not unlearning arbitrary prior generated prose.')
 print(json.dumps({'stage':state['stage'],'conversationId':identity,'modelCalls':len(usage)},ensure_ascii=False))
except Exception as e:save(error=str(e)[:1600]);raise
