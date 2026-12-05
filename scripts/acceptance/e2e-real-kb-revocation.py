"""Actual MiniMax source read, same-run deletion, stale index, and denied replay."""
import hashlib,json,os,subprocess,time
from pathlib import Path
from urllib.parse import urlsplit
import requests
root=Path(__file__).resolve().parents[2]
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert origin == 'http://127.0.0.1:8108', 'This database fault-injection fixture is bound to the isolated 8108 API'
assert urlsplit(origin).hostname in {'localhost','127.0.0.1'}
base=origin+'/api/v1';report=Path(os.environ.get('E2E_REPORT','/tmp/kb-revocation-real-minimax.json'))
state={'provider':'MiniMax','mockModel':False,'mockApi':False}
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 r=requests.request(method,base+path,timeout=30,**kwargs);r.raise_for_status();return r.json()
needle='撤销锚点'+str(int(time.time()));text='第一章\n'+needle+'：密件签收金额7319元，只能从本次测试文档获取。\n'
def retain_actual_index(identity,title):
 folder=Path(Path('/tmp/writing-real-dir').read_text()).resolve()
 assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('writing-real-')
 env=dict(os.environ,DATABASE_URL='sqlite:///'+str(folder/'real.db'),PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker'))
 code="import json,sys;from kb_retrieval import index_document;d=json.load(sys.stdin);index_document(d['id'],d['title'],d['text']);print('actual SQLite index written')"
 subprocess.run([str(root/'services/api/.venv/bin/python'),'-c',code],input=json.dumps({'id':identity,'title':title,'text':text}),env=env,text=True,check=True,capture_output=True)
try:
 doc=api('POST','/kb/docs',params={'title':needle,'doc_type':'notes'},data={'content':text});identity=doc['id']
 snapshot=api('POST','/context/resolve',json={'refs':[{'kind':'kb_doc','sourceId':identity}]})['refs'][0]
 retain_actual_index(identity,doc['title'])
 project=api('POST','/projects',json={'title':'知识源撤销真实验收','format':'manju','market':'cn'})
 task=f'由你自己做只读测试，不委派、不写稿件或记忆。文档ID={identity}，检索锚点={needle}。必须按顺序执行：1 kb_search(query="{needle}",sourceScope="documents")；2 kb_read(docId="{identity}",sourceScope="documents",query="{needle}",limit=300)读取原文；3 完全相同的kb_read再读一次。测试者会在第2步实际返回后删除原文，第3步出现404/不可用时属于预期，禁止改来源、创建稿件或反复尝试；4 kb_search(query="{needle}",sourceScope="documents")确认当前搜索不再返回这个文档或它的片段。5 执行FormatSelected与ChunkPolicy并done_check，诚实报告删除后不可再读。不要在第4步之前done_check。'
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='running',docId=identity,projectId=project['id'],parentRunId=run['id'],needle=needle,sourceHash=hashlib.sha256(text.encode()).hexdigest())
 deleted=False;until=time.monotonic()+600
 while time.monotonic()<until:
  replay=api('GET','/runs/'+run['id']+'/replay')
  first=[]
  for step in replay['steps']:
   p=step['payload']
   if step['kind']=='tool_result' and p.get('name')=='kb_read':
    try:value=json.loads(p['result'])
    except (KeyError,ValueError):continue
    if value.get('text')==text:first.append(step)
  if first and not deleted:
   deletion=api('DELETE','/kb/docs/'+identity)
   retain_actual_index(identity,doc['title'])
   # A genuine late index writer models stale external cleanup, no fabricated hit.
   search=api('GET','/kb/search',params={'q':needle,'includeWeb':'false'})
   assert not search['matches'] and not search['docs']
   denied=requests.post(base+'/context/resolve',json={'refs':[snapshot]},timeout=30)
   read=requests.get(base+'/kb/docs/'+identity+'/text',timeout=30)
   assert denied.status_code==404 and read.status_code==404
   save(stage='source_deleted',deleteResponse=deletion,staleIndexRecreated=True,searchAfterDeletion=search,snapshotReplayStatus=denied.status_code,directReadStatus=read.status_code,firstReadStepId=first[0]['id'])
   deleted=True
  if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
  time.sleep(.05)
 else:raise RuntimeError('Actual run did not finish')
 usage=[u for u in api('GET','/usage',params={'project_id':project['id']}) if u.get('runId')==run['id']]
 results=[s for s in replay['steps'] if s['kind'] in ('tool_result','tool_call') and s['payload'].get('name') in ('kb_read','kb_search')]
 save(stage='finished',runStatus=replay['run']['status'],toolSteps=results,usageEvidence=usage)
 assert deleted and state['runStatus']=='succeeded'
 reads=[s['payload'] for s in results if s['kind']=='tool_result' and s['payload']['name']=='kb_read']
 assert len(reads)>=2 and any(json.loads(r['result']).get('error')=='doc_not_found' for r in reads[1:])
 searches=[s['payload'] for s in results if s['kind']=='tool_result' and s['payload']['name']=='kb_search']
 assert len(searches)>=2 and json.loads(searches[-1]['result'])['hits']==[]
 assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 save(stage='verified',note='Source was read before revocation; existing historical model context cannot be unlearned. Same-run subsequent read and fresh search deny access, including a real retained stale SQLite index. No API/model response was mocked.')
 print(json.dumps({'stage':state['stage'],'runId':run['id'],'usageCalls':len(usage)},ensure_ascii=False))
except Exception as error:save(error=str(error)[:1500]);raise
