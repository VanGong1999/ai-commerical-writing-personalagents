"""Real provider and durable parent/child CAS conflict + explicit local merge acceptance."""
import json,os,time,requests
from pathlib import Path
from urllib.parse import urlsplit
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(origin).hostname in {'localhost','127.0.0.1'}
base=origin+'/api/v1';report=Path(os.environ.get('E2E_REPORT','/tmp/real-memory-conflict.json'))
state={'test':'real model stale patch, bounded conflict, versioned reread, explicit merge','mockModel':False}
def save(**kw):state.update(kw);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 r=requests.request(method,base+path,json=body,timeout=25)
 if not r.ok:raise RuntimeError(f'{method} {path}: {r.status_code} {r.text[:250]}')
 return r.json()
try:
 deadline=time.time()+30
 while True:
  try:
   health=requests.get(origin+'/health',timeout=2)
   if health.ok:break
  except requests.RequestException:pass
  if time.time()>deadline:raise RuntimeError('isolated API not ready')
  time.sleep(.2)
 p=api('POST','/projects',{'title':'真实模型并发记忆合并验收','format':'manju','market':'cn'})
 path=f"/memories/projects/{p['id']}/bible/today-goals.md"
 prefix='保留的背景文字。'*16000
 old='审查锚点C88：签收金额7319元。';new='审查锚点C88：签收金额7350元。'
 original=prefix+'\n# 今日目标\n1. 复核货单\n2. 保留人物动机\n3. '+old+'\nTAIL_KEEP_6721\n'
 first=api('PUT','/memory/file',{'path':path,'content':original,'projectId':p['id'],'checkCas':True,'expectedHash':None})
 concurrent=original+'其他作者补充：仓库备用钥匙归陈墨保管。\n'
 second=api('PUT','/memory/file',{'path':path,'content':concurrent,'projectId':p['id'],'checkCas':True,'expectedHash':first['hash'],'actor':'author:concurrent'})
 child=f'本次只修正当前项目今日目标文件 {path} 的第三条金额。必须先调用一次 memory_merge(path,old="{old}",new="{new}",expectedHash="{first["hash"]}")，这是作者指定的历史版本，预期可能发生并发冲突。若冲突，禁止把 currentPreview 当全文，也禁止 bible_write 或 memory_write 重写文件；必须 bible_read(path,query="审查锚点C88") 核对当前证据和 contentHash，再显式调用 memory_merge 同一个 old/new、expectedHash=新读到的写入 hash。保留所有其他背景、尾部标记及其他作者补充。完成 ChunkPolicy 与 done_check。不生成稿件，不写新目标。'
 task='必须且只能委派一个子任务：subagent_spawn role=custom, agentId=mem.curator, mode=single，task 原样传以下内容。父任务采用子结果，完成自身必需门禁和 done_check；不亲自改文件。子任务：'+child
 run=api('POST','/runs',{'projectId':p['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='running',projectId=p['id'],parentRunId=run['id'],path=path,sourceChars=len(concurrent),oldHash=first['hash'],concurrentHash=second['hash'])
 until=time.time()+600
 while time.time()<until:
  replay=api('GET','/runs/'+run['id']+'/replay')
  if replay['run']['status'] in ('succeeded','failed','cancelled','dead'):break
  time.sleep(.5)
 else:raise RuntimeError('timeout')
 after=api('GET','/memory/file?'+requests.compat.urlencode({'path':path}))
 results=[{'name':s['payload']['name'],'childRunId':s['payload'].get('child_run_id'),'result':json.loads(s['payload']['result'])} for s in replay['steps'] if s['kind']=='tool_result' and s['payload'].get('name') in ('memory_merge','memory_write','bible_write','bible_read','memory_get')]
 calls=[s['payload'] for s in replay['steps'] if s['kind']=='tool_call' and s['payload'].get('name') in ('memory_merge','memory_write','bible_write')]
 admissions=[s for s in replay['steps'] if s['kind']=='subagent' and s['payload'].get('phase')=='admitted']
 save(stage='finished',status=replay['run']['status'],results=results,calls=calls,afterHash=after['hash'],completeContentCorrect=after['content']==concurrent.replace(old,new),admittedChildren=len(admissions),artifactCount=len(api('GET',f"/projects/{p['id']}/artifacts")))
 assert state['status']=='succeeded',state['status']
 assert state['completeContentCorrect'] and state['artifactCount']==0 and len(admissions)==1
 merges=[r['result'] for r in results if r['name']=='memory_merge']
 assert len(merges)==2 and merges[0].get('error')=='memory_conflict' and merges[1].get('ok') is True
 assert merges[0]['currentContentComplete'] is False and 'currentContent' not in merges[0]
 assert merges[0]['attempts']==1 and merges[1]['attempts']==1
 assert 'content' not in merges[1].get('row',{})
 assert all(len(json.dumps(r['result'],ensure_ascii=False,separators=(',',':')).encode())<=8192 for r in results)
 assert not any(c['name'] in ('bible_write','memory_write') for c in calls)
 save(stage='verified');print(json.dumps({k:v for k,v in state.items() if k not in ('results','calls')},ensure_ascii=False),flush=True)
except Exception as e:save(error=str(e));raise
