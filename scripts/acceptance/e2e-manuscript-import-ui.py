"""Actual HTTP/browser regressions. Deterministic importer does not use a model."""
import json,os,socket,subprocess,tempfile,time,hashlib
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright,expect
from real_acceptance_processes import node_binary
root=Path(__file__).resolve().parents[2];folder=Path(tempfile.mkdtemp(prefix='manuscript-import-ui-'))
report=Path(os.environ.get('IMPORT_UI_REPORT','/tmp/manuscript-import-ui-baseline.json'))
base='http://127.0.0.1:8131/api/v1';web='http://127.0.0.1:5186';children=[]
state={'apiMock':False,'modelUsed':False,'noModelRequired':True,'folder':str(folder),'cases':{},'processes':[]}
paths=['services/api/app/manuscript_import_parse.py','services/api/app/manuscript_imports.py','services/api/app/routers/manuscript_imports.py','services/api/app/models.py','services/api/app/routers/projects.py','apps/ai-writing/src/features/projects/ManuscriptImportDialog.tsx','apps/ai-writing/src/features/projects/manuscriptImportState.ts','apps/ai-writing/src/api/client.ts']
state['codeHashes']={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths}
def save():report.write_text(json.dumps(state,ensure_ascii=False,indent=2))
def api(method,path,**kwargs):
 r=requests.request(method,base+path,timeout=30,**kwargs);r.raise_for_status();return r.json()
def start(name,args,env,cwd):
 with (folder/(name+'.log')).open('w') as out:p=subprocess.Popen(args,cwd=cwd,env=env,stdout=out,stderr=out)
 children.append(p);state['processes'].append({'name':name,'pid':p.pid});save();return p
def wait_ready(p,url):
 end=time.monotonic()+30
 while time.monotonic()<end:
  assert p.poll() is None,'owned service exited'
  try:
   if requests.get(url,timeout=1).status_code==200:return
  except requests.RequestException:pass
  time.sleep(.2)
 raise TimeoutError('startup')
for port in [8131,5186]:
 with socket.socket() as check:assert check.connect_ex(('127.0.0.1',port))!=0
node=node_binary();env=os.environ.copy();env.update(DATABASE_URL='sqlite:///'+str(folder/'test.db'),SEED_ON_START='false',
 MINIMAX_API_KEY='',DEEPSEEK_API_KEY='',OPENAI_COMPAT_API_KEY='',REDIS_URL='redis://127.0.0.1:6387/0',
 VITE_API_BASE='http://127.0.0.1:8131',API_CORS_ORIGINS=web,GATE_ENGINE_NODE=node,
 PATH=str(Path(node).parent)+':'+env.get('PATH',''),PYTHONPATH=str(root/'services/api')+':'+str(root/'services/job-worker'))
def upload(page,text='第一章 门\n原文一。\n第二章 路\n原文二。',project_id=None):
 page.goto(web+'/projects');page.get_by_role('button',name='导入作品',exact=True).click()
 dialog=page.get_by_role('dialog',name='导入作品',exact=True);expect(dialog).to_be_visible()
 if project_id:
  dialog.get_by_label('导入目标项目',exact=True).click();page.get_by_role('menuitemradio',name='同名现稿核对',exact=True).click()
 dialog.get_by_label('作品文件',exact=True).set_input_files({'name':'原稿.txt','mimeType':'text/plain','buffer':text.encode()})
 with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/manuscript-imports')) as response:
  dialog.get_by_role('button',name='解析并预览',exact=True).click()
 draft=response.value.json();expect(dialog.get_by_label('章节标题1',exact=True)).to_be_visible();return dialog,draft

def preview(page,dialog):
 with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/preview')) as response:dialog.get_by_role('button',name='重新核对预览',exact=True).click()
 assert response.value.status==200,response.value.text()
 return response.value.json()

def reset(page):
 dialog,draft=upload(page);dialog.get_by_role('button',name='重新选择文件',exact=True).click();expect(dialog.get_by_label('作品文件',exact=True)).to_be_visible()
def dirty_close(page):
 dialog,draft=upload(page);preview(page,dialog);dialog.get_by_label('章节标题1',exact=True).fill('本地未保存标题')
 dialog.get_by_role('button',name='关闭',exact=True).last.click();page.get_by_role('button',name='导入作品',exact=True).click()
 expect(page.get_by_label('章节标题1',exact=True)).to_have_value('本地未保存标题')
def dirty_refresh(page):
 dialog,draft=upload(page);preview(page,dialog);dialog.get_by_label('章节标题1',exact=True).fill('本地未保存标题')
 with page.expect_response(lambda r:r.request.method=='GET' and r.url.endswith('/manuscript-imports/'+draft['id'])):
  dialog.get_by_role('button',name='刷新核对结果',exact=True).click()
 expect(dialog.get_by_role('button',name='刷新核对结果',exact=True)).to_be_enabled()
 page.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
 expect(dialog.get_by_label('章节标题1',exact=True)).to_have_value('本地未保存标题')
def target_ack(page):
 project=api('POST','/projects',json={'title':'同名现稿核对','format':'male_long','market':'cn'})
 for body in ['旧稿甲正文','旧稿乙正文']:api('POST',f"/projects/{project['id']}/artifacts",json={'type':'manuscript','title':'相同标题','bodyMarkdown':body,'bodyJson':{'episodeNo':1},'viaOntologyAction':True})
 dialog,draft=upload(page,'第一章 门\n待导入。',project['id']);preview(page,dialog)
 dialog.get_by_label('冲突处理1',exact=True).click();page.get_by_role('menuitemradio',name='替换所选版本，保留旧版',exact=True).click();select=dialog.get_by_label('替换目标1',exact=True)
 select.click();options=[{'label':value} for value in page.get_by_role('menuitemradio').all_text_contents()[1:]]
 errors=[]
 if len({row['label'] for row in options})!=len(options):errors.append('identical target labels')
 page.get_by_role('menuitemradio').nth(1).click();dialog.get_by_label('已核对导入预览',exact=True).check();select.click();page.get_by_role('menuitemradio').nth(2).click()
 if dialog.get_by_label('已核对导入预览',exact=True).is_checked():errors.append('changed target retained confirmation')
 assert not errors,', '.join(errors)
def page_back(page):
 dialog,draft=upload(page,'第一章 门\n'+'😀'*10000+'\n第二章 路\n末尾')
 sid=draft['sections'][0]['sectionId']
 with page.expect_response(lambda r:'/sections/'+sid in r.url):dialog.get_by_role('button',name='查看本节原文',exact=True).nth(0).click()
 with page.expect_response(lambda r:'/sections/'+sid in r.url) as second:dialog.get_by_role('button',name='原文下一页',exact=True).click()
 previous_offset=second.value.json()['offset']
 with page.expect_response(lambda r:'/sections/'+sid in r.url):dialog.get_by_role('button',name='原文下一页',exact=True).click()
 with page.expect_response(lambda r:'/sections/'+sid in r.url) as previous:dialog.get_by_role('button',name='原文上一页',exact=True).click()
 assert previous.value.json()['offset']==previous_offset,'previous page must use actual byte-bounded page history'
def failed_section(page):
 dialog,draft=upload(page,'第一章 门\n'+'😀'*4000+'\n第二章 路\n末尾');first=draft['sections'][0]['sectionId'];second=draft['sections'][1]['sectionId']
 with page.expect_response(lambda r:'/sections/'+first in r.url):dialog.get_by_role('button',name='查看本节原文',exact=True).nth(0).click()
 api('DELETE','/manuscript-imports/'+draft['id'])
 with page.expect_response(lambda r:'/sections/'+second in r.url) as failed:dialog.get_by_role('button',name='查看本节原文',exact=True).nth(1).click()
 assert failed.value.status==404
 with page.expect_response(lambda r:'/sections/' in r.url) as retry:dialog.get_by_role('button',name='原文下一页',exact=True).click()
 assert '/sections/'+first in retry.value.url,'failed switch must not bind old text to another section'
try:
 server=start('api',[str(root/'services/api/.venv/bin/python'),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8131','--no-access-log'],env,root/'services/api');wait_ready(server,base+'/jobs')
 frontend=start('web',[node,str(root/'apps/ai-writing/node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port','5186','--strictPort'],env,root/'apps/ai-writing');wait_ready(frontend,web)
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True)
  for name,case in [('reset',reset),('dirty_close',dirty_close),('dirty_refresh',dirty_refresh),('target_ack',target_ack),('page_back',page_back),('failed_section',failed_section)]:
   if os.environ.get('IMPORT_UI_CASES') and name not in os.environ['IMPORT_UI_CASES'].split(','):continue
   context=browser.new_context(viewport={'width':1440,'height':1000});page=context.new_page();page.set_default_timeout(5000)
   try:case(page);state['cases'][name]={'passed':True}
   except Exception as error:state['cases'][name]={'passed':False,'error':type(error).__name__+': '+str(error)[:1000]}
   finally:context.close();save()
  browser.close()
 state['stage']='verified' if all(c['passed'] for c in state['cases'].values()) else 'failed_regressions';save()
finally:
 for process in reversed(children):
  if process.poll() is None:process.terminate();process.wait(20)
 state['cleanedUp']=all(p.poll() is not None for p in children);save()
print(json.dumps({'stage':state['stage'],'passed':sum(c['passed'] for c in state['cases'].values()),'total':len(state['cases'])}))
assert state['stage']=='verified'
