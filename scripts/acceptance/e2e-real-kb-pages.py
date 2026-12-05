"""Actual MiniMax KB long-source query, repeat reference, reread and continuation."""
import json,os,time,hashlib
from pathlib import Path
from urllib.parse import urlsplit
import requests
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(origin).hostname in {'localhost','127.0.0.1'},'Use an isolated local API'
base=origin+'/api/v1';report=Path(os.environ.get('E2E_REPORT','/tmp/real-kb-pages.json'))
state={'provider':'MiniMax','mockModel':False,'mockApi':False}
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 r=requests.request(method,base+path,json=body,timeout=25);r.raise_for_status();return r.json()
try:
 needle='定位锚点K91'
 existing=os.environ.get('E2E_KB_DOC_ID')
 if existing:
  # Reuse a source actually pasted and saved in the browser; never substitute
  # a file upload when proving the text-form path.
  text=Path(os.environ['E2E_KB_SOURCE']).read_text()
  current=api('GET',f'/kb/docs/{existing}/text')
  assert current['text']==text,'Existing pasted source differs from fixture'
  identity=existing
 else:
  text=('背景中文😀"\\\r\n'*16000)+needle+'：签收金额7319元，钥匙归陈墨。\r\n'+('尾段🌙保留\r\n'*8000)
  r=requests.post(base+'/kb/docs',params={'title':'原文分页验收 '+needle,'doc_type':'notes'},files={'file':('kb-pages.txt',text.encode('utf-8'),'text/plain')},timeout=30)
  if not r.ok:save(uploadStatus=r.status_code,uploadError=r.text[:1500])
  r.raise_for_status();identity=r.json()['id']
 version=hashlib.sha256(text.encode()).hexdigest()
 project=api('POST','/projects',{'title':'真实KB大文件定位与复用','format':'manju','market':'cn'})
 task=f'本次由你自己完成只读核查，不委派、不写任何稿件或记忆。原文文档ID={identity}。必须依次执行全部步骤：1 kb_search(query="{needle}",sourceScope="documents")找到文档；2 kb_read(docId="{identity}",sourceScope="documents",query="{needle}",limit=12000)在远处命中，记录返回的contentHash、offset和nextOffset；3 原参数再读一次（不传reread），应复用引用而不是重发正文；4 从首次offset+20开始读200字符，传相同expectedHash，不传query，应复用已覆盖区间；5 原query参数加reread=true与相同expectedHash显式恢复正文；6 以首次nextOffset作为offset、limit=300、相同expectedHash读取下一页，不再传query；7 运行FormatSelected与ChunkPolicy门禁，最后done_check。前6步完成前不要调用done_check，不要只搜索就结束。重复引用不代表原文为空，按前次同版本正文继续判断。'
 run=api('POST','/runs',{'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='running',docId=identity,projectId=project['id'],parentRunId=run['id'],contentHash=version,sourceChars=len(text),sourceBytes=len(text.encode()),expectedMatchOffset=text.index(needle))
 until=time.monotonic()+600
 while time.monotonic()<until:
  replay=api('GET','/runs/'+run['id']+'/replay')
  if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
  time.sleep(.5)
 else:raise RuntimeError('Real KB run did not finish')
 calls={s['payload']['id']:s['payload'] for s in replay['steps'] if s['kind']=='tool_call' and s['payload'].get('name')=='kb_read'}
 reads=[]
 for step in replay['steps']:
  p=step['payload']
  if step['kind']=='tool_result' and p.get('name')=='kb_read':
   try:value=json.loads(p['result'])
   except (ValueError,KeyError):continue
   reads.append({'callId':p['id'],'args':calls.get(p['id'],{}).get('args',{}),'result':value,'bytes':len(p['result'].encode())})
 artifacts=api('GET','/projects/'+project['id']+'/artifacts')
 usage=[u for u in api('GET','/usage?project_id='+project['id']) if u.get('runId')==run['id']]
 save(stage='finished',status=replay['run']['status'],reads=reads,usageEvidence=usage,artifactCount=len(artifacts),stepCount=len(replay['steps']))
 assert state['status']=='succeeded' and len(reads)>=5 and not artifacts
 first=next(x for x in reads if x['args'].get('query')==needle and 'text' in x['result'])
 page=first['result'];assert page['contentHash']==version and page['matchOffset']==text.index(needle) and page['offset']>100000
 assert page['text']==text[page['offset']:page['endCharOffset']] and '7319' in page['text']
 exact=next(x for x in reads if x['args'].get('query')==needle and x['result'].get('repeated'))
 covered=next(x for x in reads if x['args'].get('offset')==page['offset']+20)
 restored=next(x for x in reads if x['args'].get('reread') is True)
 following=next(x for x in reads if x['args'].get('offset')==page['nextOffset'] and 'text' in x['result'])
 assert exact['result']['previousToolCallId']==first['callId'] and 'text' not in exact['result']
 assert covered['result']['repeated'] and 'text' not in covered['result']
 assert restored['result']['text']==page['text']
 assert following['result']['text']==text[following['result']['offset']:following['result']['endCharOffset']]
 assert all(x['bytes']<=8192 for x in reads)
 assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 current=api('GET',f'/kb/docs/{identity}/text')
 assert current['text']==text
 save(stage='verified',firstReadBytes=first['bytes'],repeatReadBytes=exact['bytes'],coveredReadBytes=covered['bytes'],sourceUnchanged=True,
      note='Source fixture is an actual browser paste when E2E_KB_DOC_ID is supplied, otherwise an author file upload; every model/API response is actual. Retrieval recall/index quality is not claimed by this page test.')
 print(json.dumps({k:state[k] for k in ['stage','parentRunId','sourceChars','firstReadBytes','repeatReadBytes','coveredReadBytes']},ensure_ascii=False))
except Exception as error:save(error=str(error)[:1800]);raise
