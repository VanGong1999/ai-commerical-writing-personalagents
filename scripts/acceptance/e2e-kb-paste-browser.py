"""Real browser paste acceptance; inject transport errors without fake responses."""
import json,hashlib,time,os
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright,expect
origin=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
ui=os.environ.get('E2E_UI_BASE','http://127.0.0.1:5179')
from urllib.parse import urlsplit
assert urlsplit(origin).hostname in {'localhost','127.0.0.1'}
assert urlsplit(ui).hostname in {'localhost','127.0.0.1'}
text=(('背景中文😀"\\'*100+'\n')*1000)+'定位锚点K91：签收金额7319元，钥匙归陈墨。\n'+('尾段🌙保留\n'*8000)
Path(os.environ.get('E2E_KB_SOURCE','/tmp/kb-paste-source.txt')).write_text(text)
title='粘贴原文验收 定位锚点K91 '+str(int(time.time()))
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True);page=browser.new_page(permissions=['clipboard-read','clipboard-write'])
 print('opening',flush=True)
 page.goto(ui+'/kb',wait_until='domcontentloaded')
 page.get_by_role('button',name='上传文档',exact=True).click()
 modal=page.get_by_role('dialog',name='上传文档');submit=modal.get_by_role('button',name='上传并分析')
 if submit.count()==0:submit=modal.locator('.dialog__foot button').last
 expect(submit).to_be_disabled()
 modal.get_by_placeholder('对标爆款·xxx').fill(title)
 expect(submit).to_be_disabled()
 print('pasting',len(text.encode()),flush=True)
 page.evaluate('(text) => navigator.clipboard.writeText(text)', text)
 page.get_by_role('textbox',name='粘贴原文').click()
 page.keyboard.press('Control+V')
 page.wait_for_function('(n) => document.querySelector("textarea").value.length === n',arg=len(text.encode('utf-16-le'))//2,timeout=30000)
 print('pasted',flush=True)
 expect(submit).to_be_enabled()
 # Actual transport faults, no fake API or model response. Failed save retains source.
 page.route('**/api/v1/kb/docs?*',lambda route:route.abort('failed') if route.request.method=='POST' else route.continue_())
 submit.click();assert modal.get_by_role('textbox',name='粘贴原文').input_value()==text
 expect(submit).to_be_enabled()
 page.unroute('**/api/v1/kb/docs?*')
 page.route('**/api/v1/kb/docs/*/analyze',lambda route:route.abort('failed'))
 with page.expect_response(lambda r:'/api/v1/kb/docs?' in r.url and r.request.method=='POST',timeout=60000) as response:
  submit.click()
 result=response.value;assert result.status==200,result.text()[:300]
 doc=result.json()
 expect(modal).to_have_count(0)
 expect(page.get_by_text('原文「'+title+'」已保存，未收到分析任务确认。请到任务记录核对，无需重新上传。',exact=True)).to_be_visible()
 actual=requests.get(origin+'/api/v1/kb/docs/'+doc['id']+'/text').json()['text']
 assert actual==text
 docs=requests.get(origin+'/api/v1/kb/docs').json();assert len([x for x in docs if x['title']==title])==1
 page.get_by_role('button',name='上传文档',exact=True).click()
 expect(page.get_by_role('textbox',name='粘贴原文')).to_have_value('')
 report={'docId':doc['id'],'sourceChars':len(text),'sourceBytes':len(text.encode()),'hash':hashlib.sha256(text.encode()).hexdigest(),'sourcePreservedOnUploadTransportFailure':True,'analysisTransportFailureDistinguished':True,'sameTitleDocCount':1,'sourceExact':True,'mockModel':False,'mockApi':False,'transportFaults':['upload aborted before delivery','analysis request aborted before delivery']}
 Path(os.environ.get('E2E_REPORT','/tmp/kb-paste-browser.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False))
 browser.close()
