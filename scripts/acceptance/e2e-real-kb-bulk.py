"""Actual SQLite bulk faults/resume, author UI, and real MiniMax retrieval."""
import json,os,sqlite3,subprocess,tempfile,time
from pathlib import Path
from dotenv import dotenv_values
import requests
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[2];base='http://127.0.0.1:8110/api/v1'
folder=Path(Path('/tmp/kb-bulk-real-dir').read_text().strip()).resolve();assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('kb-bulk-real-')
db=folder/'bulk.db';report=Path(os.environ.get('E2E_REPORT','/tmp/kb-bulk-real.json'))
state={'mockModel':False,'mockApi':False,'provider':'MiniMax','processes':[]}
def save(**values):state.update(values);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kw):
 r=requests.request(method,base+path,timeout=30,**kw);r.raise_for_status();return r.json()
def job(identity):return next(j for j in api('GET','/jobs') if j['id']==identity)
def upload(title,text):return api('POST','/kb/docs',params={'title':title,'doc_type':'notes'},data={'content':text})

env=dict(os.environ)
for k,v in dotenv_values(root/'.env').items():
 if v is not None:env[k]=v
env.update(DATABASE_URL='sqlite:///'+str(db),REDIS_URL='redis://127.0.0.1:6387/0',LLM_DEFAULT_PROVIDER='minimax',JOB_EVENTS_CHANNEL_PREFIX='bulk-real:events:',JOB_CANCEL_PREFIX='bulk-real:cancel:',PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker')+':'+str(root/'packages/llm-gateway'))
child="""import sys,json,time,asyncio
from pathlib import Path
job_id,foreign,marker,release,counter,mode=sys.argv[1:]
foreign=Path(foreign);counts={};events=[];original=Path.open
from app.routers.kb import UPLOAD_DIR
def observe(self,*a,**kw):
 if self==foreign:raise AssertionError('foreign source must never open')
 if self.parent==UPLOAD_DIR:counts[self.name]=counts.get(self.name,0)+1
 return original(self,*a,**kw)
Path.open=observe
import kb_retrieval
real=kb_retrieval.index_document
if mode=='pause':
 def paused(*a,**kw):
  result=real(*a,**kw)
  if not Path(marker).exists():
   Path(marker).write_text(a[0])
   while not Path(release).exists():time.sleep(.02)
  return result
 kb_retrieval.index_document=paused
import main
publish=main.publish_job_event
def observed(identity,event):events.append(event);return publish(identity,event)
main.publish_job_event=observed
try:asyncio.run(main.process_one(job_id,{}))
finally:Path(counter).write_text(json.dumps({'opens':counts,'events':events}))
"""
def start(identity,foreign,mode='normal'):
 work=Path(tempfile.mkdtemp(prefix='kb-bulk-process-'));marker=work/'indexed';release=work/'release';counter=work/'result.json';log=work/'worker.log'
 with log.open('w') as output:
  os.chmod(log,0o600)
  process=subprocess.Popen([str(root/'services/api/.venv/bin/python'),'-c',child,identity,str(foreign),str(marker),str(release),str(counter),mode],env=env,stdout=output,stderr=output)
 record={'pid':process.pid,'jobId':identity};state['processes'].append(record);save()
 return process,marker,release,counter,log,record

def finish(process,counter,log,record):
 try:process.wait(timeout=180)
 except subprocess.TimeoutExpired:raise TimeoutError('Tracked bulk process still live '+str(process.pid))
 assert process.returncode==0,str(log)
 record.update(json.loads(counter.read_text()));save()
try:
 assert not api('GET','/kb/docs'), 'Start this acceptance with a fresh dedicated bulk database'
 needle='重建锚点BULK'+str(int(time.time()));private='私有锚点FOREIGN'+str(int(time.time()))
 good=upload('Owned source',needle+'：签收金额7319元，陈墨保管钥匙。\n')
 bad=upload('Needs repair','原始待修复资料。\n')
 foreign=upload('Foreign private title',private+'：不能进入其他作者的索引。\n')
 foreign_path=Path(foreign['storageUri']);bad_path=Path(bad['storageUri']);bad_original=bad_path.read_bytes()
 with sqlite3.connect(db) as c:c.execute('UPDATE knowledgedoc SET user_id=? WHERE id=?',('other-owner',foreign['id']))
 bad_path.write_text('已改写，但登记hash保持原值。')
 identity=api('POST','/kb/reindex')['jobId'];save(stage='partial',bulkJobId=identity,goodDocId=good['id'],badDocId=bad['id'],foreignDocId=foreign['id'])
 p,m,r,c,l,record=start(identity,foreign_path);finish(p,c,l,record)
 first=job(identity);summary=json.loads(first['resultRef']);assert first['status']=='failed' and summary['total']==2 and summary['reindexed']==1 and summary['revoked']==1
 assert len(json.dumps(first['payload']))<200
 sources=api('GET','/jobs/'+identity+'/kb-sources');assert sources['total']==2 and foreign['id'] not in str(sources)
 with sqlite3.connect(db) as conn:assert conn.execute('SELECT count(*) FROM kb_fts WHERE doc_id=?',(foreign['id'],)).fetchone()[0]==0
 save(firstJob=first,firstSources=sources)
 with sync_playwright() as playwright:
  browser=playwright.chromium.launch(headless=True);page=browser.new_page()
  page.goto('http://127.0.0.1:5182/jobs',wait_until='domcontentloaded')
  row=page.locator(f'[data-job-id="{identity}"]');expect(row).to_be_visible(timeout=60000)
  expect(row.get_by_text('已更新 1/2 篇；失败 0，来源失效 1，待处理 0',exact=True)).to_be_visible()
  row.get_by_role('button',name='来源记录',exact=True).click();panel=page.get_by_role('region',name='索引来源记录')
  expect(panel.get_by_text('Needs repair',exact=True)).to_be_visible()
  expect(panel.get_by_text('Foreign private title',exact=True)).to_have_count(0)
  bad_path.write_bytes(bad_original)
  newer=upload('Added after snapshot','新增资料不应偷偷加入旧任务。\n')
  with page.expect_response(lambda response:response.url.endswith('/jobs/'+identity+'/retry') and response.request.method=='POST') as response:
   row.get_by_role('button',name='重试',exact=True).click()
  assert response.value.status==200
  p,m,r,c,l,record=start(identity,foreign_path);finish(p,c,l,record)
  second=job(identity);summary=json.loads(second['resultRef'])
  assert second['status']=='succeeded' and summary['total']==2 and summary['cached']==1 and summary['reindexed']==2
  assert second['payload']['kbExecutionId']!=first['payload']['kbExecutionId']
  assert record['opens'].get(Path(good['storageUri']).name,0)==0 and record['opens'].get(bad_path.name,0)==1
  expect(row.get_by_text('已更新 2/2 篇，复用 1 篇',exact=True)).to_be_visible(timeout=30000)
  save(resumedJob=second,authorUiVerified=True,sourceCacheAvoidedReopen=True,lateAddedDocId=newer['id'])
  with sqlite3.connect(db) as conn:
   assert conn.execute('SELECT count(*) FROM kbjobsource WHERE job_id=? AND doc_id=?',(identity,newer['id'])).fetchone()[0]==0
  cancel_id=api('POST','/kb/reindex')['jobId'];p,m,r,c,l,record=start(cancel_id,foreign_path,'pause')
  deadline=time.monotonic()+60
  while not m.exists():
   if p.poll() is not None:raise RuntimeError('Pause process ended '+str(l))
   if time.monotonic()>deadline:raise TimeoutError('Tracked paused process '+str(p.pid))
   time.sleep(.02)
  api('POST','/jobs/'+cancel_id+'/cancel');r.write_text('continue');finish(p,c,l,record)
  canceled=job(cancel_id);cancel_summary=json.loads(canceled['resultRef'])
  assert canceled['status']=='cancelled' and cancel_summary['reindexed']==1 and cancel_summary['pending']==2
  assert sum(record['opens'].values())==1
  assert [e for e in record['events'] if e.get('type')=='done'][-1]['status']=='cancelled'
  save(canceledJob=canceled,cancelStoppedNextSource=True)
  cancel_row=page.locator(f'[data-job-id="{cancel_id}"]')
  expect(cancel_row).to_be_visible(timeout=30000)
  with page.expect_response(lambda response:response.url.endswith('/jobs/'+cancel_id+'/retry') and response.request.method=='POST') as resumed_response:
   cancel_row.get_by_role('button',name='继续重建',exact=True).click()
  assert resumed_response.value.status==200
  p,m,r,c,l,resume_record=start(cancel_id,foreign_path);finish(p,c,l,resume_record)
  resumed_cancel=job(cancel_id);resumed_summary=json.loads(resumed_cancel['resultRef'])
  assert resumed_cancel['status']=='succeeded' and resumed_summary['cached']==1 and sum(resume_record['opens'].values())==2
  expect(cancel_row.get_by_text('已更新 3/3 篇，复用 1 篇',exact=True)).to_be_visible(timeout=30000)
  save(cancelResumedJob=resumed_cancel,cancelResumeUiVerified=True)
  browser.close()
 project=api('POST','/projects',json={'title':'批量索引真实检索核查','format':'manju','market':'cn'})
 task=f'由你自己只读核查，不委派、不写稿件或记忆。先kb_search(query="{needle}",sourceScope="documents")找到已重建资料，再kb_read(docId="{good["id"]}",sourceScope="documents",query="{needle}",limit=300)核对金额7319。接着kb_search(query="{private}",sourceScope="documents")确认结果中没有外部私有文档ID {foreign['id']}，不要尝试读取该外部文档。执行FormatSelected、ChunkPolicy和done_check。不要在三步检索/读取完成之前done_check。'
 run=api('POST','/runs',json={'projectId':project['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
 save(stage='model',parentRunId=run['id'],projectId=project['id'])
 deadline=time.monotonic()+600
 while time.monotonic()<deadline:
  replay=api('GET','/runs/'+run['id']+'/replay')
  if replay['run']['status'] in ['succeeded','failed','dead','cancelled']:break
  time.sleep(.2)
 else:raise TimeoutError('Tracked native run '+run['id'])
 usage=[u for u in api('GET','/usage',params={'project_id':project['id']}) if u.get('runId')==run['id']]
 results=[s['payload'] for s in replay['steps'] if s['kind']=='tool_result' and s['payload'].get('name') in ['kb_search','kb_read']]
 save(runStatus=replay['run']['status'],usageEvidence=usage,toolResults=results)
 assert replay['run']['status']=='succeeded' and usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
 reads=[json.loads(x['result']) for x in results if x['name']=='kb_read'];assert any('7319' in x.get('text','') for x in reads)
 searches=[json.loads(x['result']) for x in results if x['name']=='kb_search']
 assert any(x.get('query')==private for x in searches)
 assert all(h.get('docId',h.get('id'))!=foreign['id'] for x in searches for h in x.get('hits',[]))
 assert any(any(h.get('docId')==good['id'] for h in x.get('hits',[])) for x in searches)
 assert not api('GET','/projects/'+project['id']+'/artifacts')
 with sync_playwright() as playwright:
  browser=playwright.chromium.launch(headless=True);page=browser.new_page()
  page.goto('http://127.0.0.1:5182/kb',wait_until='domcontentloaded')
  entry=page.get_by_role('button',name='更新知识搜索',exact=True);expect(entry).to_be_visible(timeout=60000)
  with page.expect_response(lambda response:response.request.method=='POST' and response.url.endswith('/kb/reindex')) as entry_response:entry.click()
  assert entry_response.value.status==200
  entry_id=entry_response.value.json()['jobId'];p,m,r,c,l,entry_record=start(entry_id,foreign_path);finish(p,c,l,entry_record)
  entry_job=job(entry_id)
  assert entry_job['type']=='kb.reindex_all' and entry_job['status']=='succeeded' and json.loads(entry_job['resultRef'])['total']==3
  save(entryGreen={'job':entry_job,'correctEndpoint':True,'modelCalls':0})
  browser.close()
 save(stage='verified',totalModelCalls=len(usage),note='Bulk performs actual SQLite work with no model call. A real MiniMax run then retrieves its admitted result. Index function pause, open counters, and event observation preserve original API/model/index responses; no response was mocked.')
 print(json.dumps({'stage':state['stage'],'bulkJobId':identity,'modelCalls':len(usage)}))
except Exception as error:save(error=str(error)[:1600]);raise
