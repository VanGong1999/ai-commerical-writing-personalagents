"""Read actual timeout case histories in the running UI; no network substitution."""
import json,os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
origin=os.environ.get('E2E_WEB_BASE','http://127.0.0.1:5179').rstrip('/')
assert urlsplit(origin).hostname in {'127.0.0.1','localhost'}
s=json.loads(Path(os.environ.get('E2E_SOURCE_REPORT','/tmp/required-optional-real-minimax.json')).read_text())
assert s['stage']=='verified'
output=Path(os.environ.get('E2E_REPORT','/tmp/required-optional-browser.json'))
state={'mockModel':False,'mockApi':False,'cases':[]}
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  for case in s['cases']:
   page.goto(origin+'/jobs')
   row=page.locator('tr[data-job-id="'+case['jobId']+'"]')
   row.get_by_role('button',name='执行详情',exact=True).click()
   tree=page.get_by_role('region',name='子任务分支');expect(tree).to_be_visible()
   summary=tree.locator('summary').first
   expect(summary).to_contain_text('必需' if case['required'] else '可选')
   summary.click();expect(tree.get_by_text('SUBAGENT_TIMEOUT',exact=True)).to_be_visible()
   if not case['required']:
    warning=page.get_by_role('status',name='交付警告')
    expect(warning).to_contain_text('主任务已完成')
    expect(warning).to_contain_text('SUBAGENT_TIMEOUT')
    assert tree.get_by_role('button',name='只重试此分支',exact=True).count()==0,'A completed parent must not offer a failed-parent-only retry action'
   else:
    assert not page.get_by_role('status',name='交付警告').count()
    retry=tree.get_by_role('button',name='只重试此分支',exact=True)
    expect(retry).to_be_visible();retry.click()
    expect(page.get_by_role('dialog').get_by_role('button',name='确认只重试此分支',exact=True)).to_be_enabled()
    page.keyboard.press('Escape')
   screenshot='/tmp/required-optional-browser-'+case.get('scenario', 'required_review' if case['required'] else 'optional_review')+'.png'
   page.screenshot(path=screenshot,full_page=True)
   state['cases'].append({'parentRunId':case['parentRunId'],'required':case['required'],'status':case['status'],
                          'timeoutVisible':True,'optionalWarningVisible':not case['required'],'screenshot':screenshot})
   output.write_text(json.dumps(state,ensure_ascii=False,indent=2))
  assert not errors,errors
  state.update(stage='verified',pageErrors=errors);output.write_text(json.dumps(state,ensure_ascii=False,indent=2))
  browser.close()
 print('Verified real required/optional timeout histories in browser')
except Exception as error:
 state.update(stage='failed',error=str(error)[:1800]);output.write_text(json.dumps(state,ensure_ascii=False,indent=2));raise
