"""Real-model large-file search/read and duplicate-page acceptance.
Requires an isolated local API/Worker configured with actual model credentials.
Run with uv run --with requests python scripts/acceptance/e2e-real-largefile.py.
"""
import requests,time,json,os
from urllib.parse import urlsplit
from pathlib import Path
ORIGIN=os.environ.get('E2E_API_BASE','http://127.0.0.1:8108').rstrip('/')
assert urlsplit(ORIGIN).hostname in {'127.0.0.1','localhost'}, 'Use an isolated local API'
B=ORIGIN+'/api/v1'
REPORT=Path(os.environ.get('E2E_REPORT','/tmp/real-largefile-report.json'))
def api(m,p,body=None):
 r=requests.request(m,B+p,json=body,timeout=25);r.raise_for_status();return r.json()
p=api('POST','/projects',{'title':'真实模型大文件定位回归','format':'manju','market':'cn'})
body='背景文字无关内容。'*22000+'\n审查锚点R7K9：货单签收人为陈墨，金额为7319元。\n'+'后续无关文字。'*6000
a=api('POST',f"/projects/{p['id']}/artifacts",{'type':'other','title':'大文件定位样本','bodyMarkdown':body})
path=f"/projects/{p['id']}/artifacts/other/{a['id']}.md"
task=f'本次必须且只能调用一次 subagent_spawn，参数 role=scout, mode=single, task=以下完整任务。先委派后等结果，父任务不得亲自核查文件。子任务内容：必须用 fs_grep 在 {path} 搜索 审查锚点R7K9，按返回 charOffset 和 contentHash 使用 fs_read 读取命中附近最多300字，不要从头读全文。为了验证重复读取保护，用相同 path、char_offset、max_chars、expected_hash 参数再读一次，第二次不要设置 reread。最终汇报签收人、金额及证据位置。需完成 FormatSelected、ChunkPolicy 两个 gate。父任务采用子任务证据，完成自己的 gate 与 done_check，禁止写任何产物。'
r=api('POST','/runs',{'projectId':p['id'],'agentId':'orch.writing','inputJson':{'format':'manju','task':task}})
report={'projectId':p['id'],'parentRunId':r['id'],'artifactId':a['id'],'sourceChars':len(body),'path':path}
REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2))
for _ in range(480):
 replay=api('GET',f"/runs/{r['id']}/replay")
 if replay['run']['status'] in ('succeeded','failed','dead','cancelled'):break
 time.sleep(1)
report['status']=replay['run']['status']
report['fileCalls']=[{'kind':s['kind'],'payload':s['payload']} for s in replay['steps'] if s['kind'] in ('tool_call','tool_result') and s['payload'].get('name') in ('fs_grep','fs_read')]
REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2))
assert report['status']=='succeeded',report['status']
reads=[s['payload'] for s in report['fileCalls'] if s['kind']=='tool_result' and s['payload']['name']=='fs_read']
assert len(reads)>=2,len(reads)
results=[json.loads(s['result']) for s in reads]
assert any(x.get('repeated') and x.get('previousToolCallId') and not x.get('content') for x in results),results
assert any('7319' in x.get('content','') for x in results)
assert all(len(x.get('content',''))<=400 for x in results)
print(json.dumps({k:v for k,v in report.items() if k!='fileCalls'},ensure_ascii=False),flush=True)
