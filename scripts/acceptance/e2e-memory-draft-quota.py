"""Actual Chromium storage exhaustion and API-backed draft retention; no mocked storage/API."""
import os,json,requests
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
web=os.environ.get('E2E_WEB_BASE','http://127.0.0.1:5179')
base=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108')+'/api/v1'
report=Path('/tmp/memory-editor-quota.json');state={'mockStorage':False,'mockApi':False}
try:
 original=json.loads(Path('/tmp/memory-editor-browser.json').read_text())
 project=requests.get(base+'/projects/'+original['projectId']).json()
 path=original['path'];source=requests.get(base+'/memory/file',params={'path':path}).json()['content']
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True);page=b.new_page();page.goto(web+'/memory')
  page.get_by_role('button',name='项目',exact=True).click();page.get_by_role('menuitemradio',name=project['title'],exact=True).click()
  page.get_by_text('editor-a.md',exact=True).first.click();editor=page.get_by_role('textbox',name='记忆编辑内容');expect(editor).to_have_value(source)
  fill=page.evaluate('''()=>{let full=false,count=0;for(const size of [1000000,100000,10000,1000,100,10,1]){for(let n=0;n<30;n++){try{localStorage.setItem('quota-e2e-'+count,'x'.repeat(size));count++;}catch(e){full=e.name;break;}}}return{full,count};}''')
  assert fill['full']=='QuotaExceededError',fill
  draft=source+'QUOTA_LOCAL_DRAFT_6618\n';editor.fill(draft)
  expect(page.get_by_role('status').filter(has_text='本地备份失败')).to_be_visible()
  page.get_by_text('editor-b.md',exact=True).first.click();expect(editor).to_have_value('第二文件原文')
  dialogs=[]
  page.on('dialog',lambda dialog:(dialogs.append(dialog.message),dialog.dismiss()))
  page.get_by_role('link',name='首页',exact=True).click();page.wait_for_timeout(300)
  assert dialogs and page.url.endswith('/memory'),{'dialogs':dialogs,'url':page.url}
  types=[]
  page.on('dialog',lambda dialog:types.append(dialog.type))
  try:page.reload(timeout=3000)
  except Exception:pass  # Dismissed beforeunload intentionally aborts this navigation.
  assert 'beforeunload' in types,types
  expect(editor).to_have_value('第二文件原文')


  page.get_by_text('editor-a.md',exact=True).first.click();expect(editor).to_have_value(draft)
  page.evaluate("()=>Object.keys(localStorage).filter(k=>k.startsWith('quota-e2e-')).forEach(k=>localStorage.removeItem(k))")
  editor.fill(draft+'BACKUP_RECOVERED\n')
  expect(page.get_by_role('status').filter(has_text='仅本地')).to_be_visible()
  # Undo must remove the previously persisted text, not resurrect it on reload.
  editor.fill(source);expect(page.get_by_role('status').filter(has_text='已保存')).to_be_visible()
  page.reload();page.get_by_role('button',name='项目',exact=True).click();page.get_by_role('menuitemradio',name=project['title'],exact=True).click()
  page.get_by_text('editor-a.md',exact=True).first.click();expect(editor).to_have_value(source)
  state.update(stage='verified',projectId=project['id'],quota=fill,inMemorySwitchPreserved=True,unbackedNavigationGuard=True,beforeUnloadGuard=True,backupRecovered=True,undoDoesNotReviveOldDraft=True)
  b.close()
 report.write_text(json.dumps(state,ensure_ascii=False,indent=2));print(json.dumps(state,ensure_ascii=False))
except Exception as e:
 state['error']=str(e);report.write_text(json.dumps(state,ensure_ascii=False,indent=2));raise
