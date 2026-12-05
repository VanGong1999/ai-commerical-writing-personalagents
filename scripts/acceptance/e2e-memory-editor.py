"""Actual browser/API draft protection with a real MiniMax concurrent author; no response mocks."""
import os,json,time,requests,sqlite3,uuid
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
web=os.environ.get('E2E_WEB_BASE','http://127.0.0.1:5179')
assert urlsplit(origin).hostname in {'127.0.0.1','localhost'} and urlsplit(web).hostname in {'127.0.0.1','localhost'}
base=origin+'/api/v1';report=Path(os.environ.get('E2E_REPORT','/tmp/memory-editor-browser.json'))
state={'test':'memory editor real model concurrent author, drafts and explicit merge','mockModel':False,'mockApi':False}
def save(**kw):state.update(kw);report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,body=None):
 r=requests.request(method,base+path,json=body,timeout=25);r.raise_for_status();return r.json()
def getfile(path):return api('GET','/memory/file?'+requests.compat.urlencode({'path':path}))
def select_project(page,project):
 page.get_by_role('button',name='项目',exact=True).click()
 page.get_by_role('menuitemradio',name=project['title'],exact=True).click()
try:
 p=api('POST','/projects',{'title':'编辑器真实并发草稿验收-'+uuid.uuid4().hex[:8],'format':'manju','market':'cn'})
 path=f"/memories/projects/{p['id']}/bible/editor-a.md";other=f"/memories/projects/{p['id']}/bible/editor-b.md"
 initial='# 今日目标\n1. 复核货单\n2. 保留人物动机\n3. UI99签收金额7319元。\n'
 for name,content in [(path,initial),(other,'第二文件原文')]:api('PUT','/memory/file',{'path':name,'content':content,'projectId':p['id'],'checkCas':True,'expectedHash':None})
 with sync_playwright() as play:
  browser=play.chromium.launch(headless=True);context=browser.new_context();page=context.new_page();errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  page.goto(web+'/memory');select_project(page,p)
  page.get_by_text('editor-a.md',exact=True).first.click();editor=page.get_by_role('textbox',name='记忆编辑内容');expect(editor).to_have_value(initial)
  local=initial+'LOCAL_AUTHOR_DRAFT_9172\n';editor.fill(local)
  expect(page.get_by_role('status').filter(has_text='仅本地')).to_be_visible()
  page.get_by_text('editor-b.md',exact=True).first.click();expect(editor).to_have_value('第二文件原文')
  page.get_by_text('editor-a.md',exact=True).first.click();expect(editor).to_have_value(local)
  page.reload();select_project(page,p);page.get_by_text('editor-a.md',exact=True).first.click();expect(editor).to_have_value(local)
  # Separate tab has a different draft namespace. Changing it must not replace A.
  with context.expect_page() as opened:
   page.evaluate("()=>window.open('/memory','_blank')")
  second=opened.value;second.wait_for_load_state();select_project(second,p);second.get_by_text('editor-a.md',exact=True).first.click()
  second.get_by_role('textbox',name='记忆编辑内容').fill(initial+'OTHER_TAB_DRAFT\n')
  assert page.evaluate("sessionStorage.getItem('memory-editor-tab')")!=second.evaluate("sessionStorage.getItem('memory-editor-tab')")
  page.reload();select_project(page,p);page.get_by_text('editor-a.md',exact=True).first.click();expect(editor).to_have_value(local)
  save(stage='drafts_verified',projectId=p['id'],path=path,switchAndReloadPreserved=True,tabsIsolated=True,openerTabsIsolated=True)
  run=api('POST','/runs',{'projectId':p['id'],'agentId':'mem.curator','inputJson':{'format':'manju','task':f'只修改今日目标文件 {path}：先 bible_read 按 query=UI99 核对版本，然后 memory_merge 将唯一原文 UI99签收金额7319元。 改为 UI99签收金额7350元。，expectedHash 使用刚读取的 hash。其余文本保持原样，不创建稿件或其他目标。完成 ChunkPolicy 与 done_check。'}})
  save(stage='model_running',runId=run['id'])
  until=time.time()+480
  while time.time()<until:
   replay=api('GET','/runs/'+run['id']+'/replay')
   if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
   time.sleep(.5)
  assert replay['run']['status']=='succeeded',replay['run']['status']
  server=getfile(path);assert server['content']==initial.replace('7319','7350')
  page.bring_to_front();page.wait_for_timeout(300)
  if not page.get_by_role('region',name='记忆保存冲突').is_visible():page.get_by_role('button',name='保存',exact=True).click()
  expect(page.get_by_role('region',name='记忆保存冲突')).to_be_visible()
  expect(editor).to_have_value(local)
  expect(page.get_by_role('button',name='保存',exact=True)).to_be_disabled()
  merged=server['content']+'LOCAL_AUTHOR_DRAFT_9172\n';editor.fill(merged)
  # Chrome adds real response latency; requests and response bodies are untouched.
  cdp=context.new_cdp_session(page);cdp.send('Network.enable');cdp.send('Network.emulateNetworkConditions',{'offline':False,'latency':1500,'downloadThroughput':-1,'uploadThroughput':-1})
  page.get_by_role('button',name='已核对并合并，保存编辑稿',exact=True).click()
  late=merged+'TYPED_DURING_SAVE_4821\n';editor.fill(late)
  expect(page.get_by_role('button',name='保存',exact=True)).to_be_enabled(timeout=20000)
  expect(editor).to_have_value(late)
  assert getfile(path)['content']==merged
  cdp.send('Network.emulateNetworkConditions',{'offline':False,'latency':0,'downloadThroughput':-1,'uploadThroughput':-1})
  page.get_by_role('button',name='保存',exact=True).click()
  expect(page.get_by_role('status').filter(has_text='已保存')).to_be_visible(timeout=20000)
  assert getfile(path)['content']==late
  expect(editor).to_have_value(late)
  assert not errors,errors
  save(stage='verified',modelStatus=replay['run']['status'],conflictPreservedDraft=True,explicitMergeSaved=True,typingDuringSavePreserved=True,finalContentCorrect=True,pageErrors=errors)
  browser.close()
 print(json.dumps(state,ensure_ascii=False),flush=True)
except Exception as e:save(error=str(e));raise
