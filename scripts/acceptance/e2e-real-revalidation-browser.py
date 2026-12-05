"""Real browser + actual MiniMax acceptance, including lost response and author edit.
Requires the isolated artifact-reuse source report and running local API/Worker/Web.
No model or API response is fabricated; one committed HTTP response is dropped.
"""
import json,time,requests,os
from urllib.parse import urlsplit
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
web=os.environ.get('E2E_WEB_BASE','http://127.0.0.1:5179').rstrip('/')
assert all(urlsplit(x).hostname in {'127.0.0.1','localhost'} for x in [origin,web]),'Use an isolated local stack'
base=origin+'/api/v1'
source=json.load(open(os.environ.get('E2E_REUSE_SOURCE_REPORT','/tmp/real-artifact-reuse-final.json')));source_id=source['parentRunId'];project=source['projectId']
report=Path(os.environ.get('E2E_REPORT','/tmp/revalidation-browser-real.json'));state={'mockModel':False,'mockApi':False,'provider':'MiniMax','sourceRunId':source_id,'projectId':project}
def save(**v):state.update(v);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 r=requests.request(method,base+path,json=body,timeout=25);r.raise_for_status();return r.json()
try:
 source_job=next(j['id'] for j in api('GET','/jobs') if j.get('resultRef')==source_id)
 before=api('GET','/projects/'+project+'/artifacts');edition=before[0]['version'];existing_jobs={j['id'] for j in api('GET','/jobs') if j.get('payload',{}).get('revalidation',{}).get('sourceRootRunId')==source_id};history=api('GET','/runs/'+source_id+'/replay')['steps']
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1400,'height':1000});errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  def open_source():
   page.goto(web+'/jobs')
   row=page.locator('tr[data-job-id="'+source_job+'"]')
   row.first.get_by_role('button',name='重新验收稿件',exact=True).click()
   dialog=page.get_by_role('dialog');expect(dialog.get_by_text('片名与一句话',exact=False)).to_be_visible();return dialog
  dialog=open_source();expect(dialog.get_by_text('当前 v'+str(edition),exact=False)).to_be_visible()
  dialog.get_by_role('checkbox').check()
  captured={}
  def lose_response(route):
   captured['request']=route.request.post_data_json
   response=route.fetch()  # Real HTTP request commits to the actual API.
   assert response.ok,response.text()
   captured['committed']=response.json()
   route.abort('failed')   # Only transport loss is injected; no fabricated response.
  pattern='**/runs/'+source_id+'/revalidations'
  page.route(pattern,lose_response,times=1)
  dialog.get_by_role('button',name='确认这些版本并开始验收',exact=True).click()
  expect(dialog.get_by_role('alert')).to_be_visible()
  save(stage='response_lost_after_real_commit',request=captured['request'],committed=captured['committed'])
  page.screenshot(path='/tmp/revalidation-browser-response-lost.png',full_page=True)
  # Reload retains the author request key; retry must return the same run.
  dialog=open_source()
  expect(dialog.get_by_role('button',name='重新提交同一验收请求',exact=True)).to_be_enabled()
  dialog.get_by_role('button',name='重新提交同一验收请求',exact=True).click()
  expect(dialog.get_by_role('status')).to_contain_text(captured['committed']['runId'])
  assert not page.evaluate('(key)=>sessionStorage.getItem(key)','xzm.revalidation.pending:'+source_id)
  save(stage='retry_recovered_same_task',sameTaskAfterReload=True)
  new_id=captured['committed']['runId'];deadline=time.monotonic()+480
  while time.monotonic()<deadline:
   replay=api('GET','/runs/'+new_id+'/replay')
   if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
   time.sleep(.5)
  else:raise RuntimeError('Real revalidation did not finish')
  receipt=next((s['payload']['terminalResult'] for s in reversed(replay['steps']) if s['kind']=='receipt' and s['payload'].get('terminalResult')),None)
  after=api('GET','/projects/'+project+'/artifacts')
  jobs=[j for j in api('GET','/jobs') if j.get('payload',{}).get('revalidation',{}).get('sourceRootRunId')==source_id]
  added=[j for j in jobs if j['id'] not in existing_jobs]
  assert len(added)==1 and added[0]['resultRef']==new_id
  assert replay['run']['status']=='succeeded' and receipt['outputVersions']=={a['id']:a['version'] for a in before}
  assert before==after and history==api('GET','/runs/'+source_id+'/replay')['steps']
  usage=[u for u in api('GET','/usage?project_id='+project) if u.get('runId')==new_id]
  assert usage and all(u['model']=='MiniMax-M3.1-Flash' for u in usage)
  save(stage='model_verified',newRunId=new_id,receipt=receipt,usageEvidence=usage,addedJobCount=1,totalRevalidationJobCount=len(jobs),originalArtifactsUnchanged=True,sourceHistoryUnchanged=True)
  # Make a real author edit after a fresh dialog loaded its expected edition.
  dialog.get_by_role('button',name='关闭',exact=True).click() if dialog.get_by_role('button',name='关闭',exact=True).count() else page.keyboard.press('Escape')
  dialog=open_source();expect(dialog.get_by_text('当前 v'+str(edition),exact=False)).to_be_visible()
  edited=api('PATCH','/projects/'+project+'/artifacts/'+before[0]['id'],{'expectedVersion':edition,'title':before[0]['title']+'（再次修订）'})
  assert edited['version']==edition+1
  dialog.get_by_role('checkbox').check()
  dialog.get_by_role('button',name='确认这些版本并开始验收',exact=True).click()
  expect(dialog.get_by_role('alert')).to_contain_text('变化')
  jobs_after=[j for j in api('GET','/jobs') if j.get('payload',{}).get('revalidation',{}).get('sourceRootRunId')==source_id]
  assert len(jobs_after)==len(existing_jobs)+1
  dialog.get_by_role('button',name='刷新版本',exact=True).click();expect(dialog.get_by_text('当前 v'+str(edition+1),exact=False)).to_be_visible()
  page.screenshot(path='/tmp/revalidation-browser-final.png',full_page=True)
  assert not errors,errors
  save(stage='verified',staleVersionRejected=True,refreshedVersion=edition+1,addedJobCountAfterConflict=1,pageErrors=errors,
       transportFault='Actual API accepted request; browser response aborted; no API/model data substituted')
  browser.close()
 print(json.dumps({'stage':state['stage'],'newRunId':state['newRunId'],'modelCalls':len(state['usageEvidence']),'sameTaskAfterReload':True,'staleVersionRejected':True}))
except Exception as error:save(error=str(error)[:1800]);raise
