"""Actual two-instance backup/browser/restart/MiniMax acceptance; no substituted API/model.

Creates private disposable databases and upload roots. Historical active-work
fixtures are inserted explicitly, without running workers. All product export,
preview, restore, author editing and final model reads use actual HTTP servers.
Requires the installed API environment plus requests/dotenv/Playwright.
"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import tempfile
import time
from uuid import uuid4

import requests
from dotenv import dotenv_values
from playwright.sync_api import expect, sync_playwright
from real_acceptance_processes import node_binary, owned_process

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(tempfile.mkdtemp(prefix='portable-backup-real-'))
REPORT = Path(os.environ.get('PORTABLE_BACKUP_REPORT', '/tmp/portable-backup-real.json'))
NODE = node_binary()
PYTHON = str(ROOT / 'services/api/.venv/bin/python')
state = {'mockApi': False, 'mockModel': False, 'folder': str(FOLDER), 'phases': {}, 'processes': [], 'paidModelPhaseStarted': False}
children, stacks = [], ExitStack()
source, target = 'http://127.0.0.1:8140/api/v1', 'http://127.0.0.1:8141/api/v1'
source_web, target_web = 'http://127.0.0.1:5190', 'http://127.0.0.1:5191'


def save(**values):
    state.update(values)
    REPORT.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    os.chmod(REPORT, 0o600)


def mark(name, **values):
    state['phases'][name] = {'passed': True, **values}
    save(stage=name)


def api(base, method, path, **kwargs):
    response = requests.request(method, base + path, timeout=300, **kwargs)
    if not response.ok:
        raise RuntimeError('HTTP '+str(response.status_code)+' '+path+': '+response.text[:1200])
    return response.json()


def ready(process, url):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        assert process.poll() is None, 'Owned service exited; inspect private logs'
        try:
            if requests.get(url, timeout=1).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(.2)
    raise TimeoutError('Owned service readiness')


def start(name, command, environment, cwd, stack=stacks):
    with (FOLDER / (name + '.log')).open('w') as log:
        os.chmod(log.name, 0o600)
        process = stack.enter_context(owned_process(command, cwd=cwd, env=environment, stdout=log, stderr=log))
    children.append(process)
    state['processes'].append({'name': name, 'pid': process.pid})
    save()
    return process


def environment(name, port, web):
    result = dict(os.environ)
    result.update({key: value for key, value in dotenv_values(ROOT / '.env').items() if value is not None})
    result.update(DATABASE_URL='sqlite:///' + str(FOLDER / (name + '.db')), SEED_ON_START='false',
                  REDIS_URL='redis://127.0.0.1:6387/0', LLM_DEFAULT_PROVIDER='minimax', AGENT_OTEL_ENABLED='false',
                  EMBEDDING_API_KEY='', EMBEDDING_BASE_URL='', GATE_ENGINE_NODE=NODE,
                  PATH=str(Path(NODE).parent) + ':' + result.get('PATH', ''),
                  PYTHONPATH=':'.join(str(ROOT / path) for path in ('services/api', 'services/job-worker', 'packages/llm-gateway')),
                  ACCEPTANCE_UPLOAD_ROOT=str(FOLDER / (name + '-uploads')), ACCEPTANCE_PORT=str(port),
                  JOB_QUEUE_KEY='backup-' + name + ':jobs', JOB_AGENT_QUEUE_KEY='backup-' + name + ':agents',
                  JOB_EVENTS_CHANNEL_PREFIX='backup-' + name + ':events:', JOB_CANCEL_PREFIX='backup-' + name + ':cancel:',
                  API_CORS_ORIGINS=web, VITE_API_BASE='http://127.0.0.1:' + str(port),
                  LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}')
    return result


API_BOOT = '''import os
from pathlib import Path
from app.main import app
from app.backups import operations
from app.routers import kb
import uvicorn
# Real services, separate physical source roots; no API/method replacement.
root=Path(os.environ['ACCEPTANCE_UPLOAD_ROOT']);root.mkdir(parents=True,exist_ok=True)
operations.MANAGED_ROOT=root;kb.UPLOAD_DIR=root
uvicorn.run(app,host='127.0.0.1',port=int(os.environ['ACCEPTANCE_PORT']),access_log=False)
'''


def start_api(name, env, stack):
    process = start(name, [PYTHON, '-c', API_BOOT], env, ROOT / 'services/api', stack)
    ready(process, 'http://127.0.0.1:' + env['ACCEPTANCE_PORT'] + '/api/v1/jobs')
    return process


def db(name, sql, params=()):
    with sqlite3.connect(FOLDER / (name + '.db')) as connection:
        return connection.execute(sql, params).fetchall()


def source_history(env, project, artifact):
    code = '''import json,sys
from sqlmodel import Session
from app.db import engine
from app import models as m
from app.seed import DEMO_USER
project,artifact=json.loads(sys.argv[1])
with Session(engine) as s:
 c=m.Conversation(user_id=DEMO_USER,project_id=project,title='备份历史会话')
 r=m.AgentRun(project_id=project,conversation_id=c.id,agent_id='prose.novel_body',status='running',approval_state='approved',receipt_id='old-fixture-receipt',lease_owner='historical-worker',lease_version=7)
 old_job=m.Job(user_id=DEMO_USER,project_id=project,type='agent.run',status='queued',result_ref=r.id,payload={'runId':r.id,'agentId':'prose.novel_body'})
 s.add_all([c,r,old_job,m.ScheduledTask(id='backup-fixture-routine',name='备份历史例程',cron_or_interval='1h',enabled=True),m.AgentEvent(conversation_id=c.id,status='pending',source='confirm',payload={'approve':True}),m.Message(conversation_id=c.id,role='assistant',content='历史待确认',actions=[{'type':'confirm_required','tool':'run_agent','args':{'project_id':project}}]),m.ThreadSubscription(thread_key='project:'+project,conversation_id=c.id,project_id=project,run_id=r.id),m.ActivityLog(project_id=project,action='quality_feedback',summary='作者否决历史',detail={'decision':'discard','artifactId':artifact}),m.AppSetting(key='backup-fixture-secret',value_json={'apiKey':'fixture-not-a-real-secret'})])
 s.commit()
 print(json.dumps({'conversation':c.id,'run':r.id,'job':old_job.id}))
'''
    completed = subprocess.run([PYTHON, '-c', code, json.dumps([project, artifact])], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return json.loads(completed.stdout)


def verify_restored(project, artifact, doc, original, imported, import_raw, source_versions, historical):
    rows = api(target, 'GET', '/projects/' + project + '/artifacts')
    restored = next(row for row in rows if row['id'] == artifact['id'])
    for field in ('version', 'status', 'bodyMarkdown', 'bodyJson', 'title'):
        assert restored[field] == artifact[field], field
    assert api(target, 'GET', '/projects/' + project + '/artifacts/' + artifact['id'] + '/versions') == source_versions
    response = requests.get(target + '/manuscript-imports/' + imported['id'] + '/source', timeout=20)
    assert response.status_code == 200 and response.content == import_raw
    receipt = api(target, 'GET', '/manuscript-imports/' + imported['id'])
    assert receipt['status'] == 'committed' and receipt['result'] == imported['result']
    location = db('target', 'select storage_uri from knowledgedoc where id=?', (doc['id'],))[0][0]
    assert Path(location).is_relative_to(FOLDER / 'target-uploads') and Path(location).read_bytes() == original
    assert db('target', 'select status,approval_state,lease_owner,receipt_id from agentrun where id=?', (historical['run'],)) == [('stopped', 'none', None, None)]
    assert not db('target', "select id from job where status in ('queued','running')")
    assert not db('target', "select id from agentevent where status in ('pending','processing')")
    assert db('target', 'select enabled from scheduledtask where id=?', ('backup-fixture-routine',)) == [(0,)]
    assert 'confirm_required' not in str(db('target', 'select actions from message where conversation_id=?', (historical['conversation'],)))
    assert db('target', "select detail from activitylog where action='quality_feedback'")
    assert not db('target', "select key from appsetting where key='backup-fixture-secret'")
    assert db('target', 'select count(*) from memoryversion')[0][0] >= 2
    return restored


for port in (8140, 8141, 5190, 5191):
    with socket.socket() as check:
        assert check.connect_ex(('127.0.0.1', port)) != 0, 'Acceptance port is occupied'
source_env, target_env = environment('source', 8140, source_web), environment('target', 8141, target_web)
assert target_env.get('MINIMAX_API_KEY'), 'Actual MiniMax configuration required'
paths = [str(p.relative_to(ROOT)) for directory in ('services/api/app/backups', 'apps/ai-writing/src/features/backups', 'apps/ai-writing/src/api') for p in (ROOT / directory).rglob('*') if p.is_file() and p.suffix in {'.py', '.ts', '.tsx'}]
paths += ['services/api/app/routers/backups.py', 'services/api/app/models.py', 'services/api/app/bot_registry.py', 'apps/ai-writing/src/features/settings/SettingsPage.tsx', 'apps/ai-writing/src/features/projects/ProjectSnapshotsDrawer.tsx']
state['codeHashes'] = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in sorted(paths)}
save(stage='starting')
try:
    source_stack, target_stack = ExitStack(), ExitStack()
    stacks.enter_context(source_stack); stacks.enter_context(target_stack)
    start_api('source', source_env, source_stack)
    start_api('target', target_env, target_stack)
    assert api(target, 'GET', '/projects') == []
    assert not list((FOLDER / 'target-uploads').iterdir())
    for name, env, web_port in [('source-web', source_env, '5190'), ('target-web', target_env, '5191')]:
        p = start(name, [NODE, str(ROOT / 'apps/ai-writing/node_modules/vite/bin/vite.js'), '--host', '127.0.0.1', '--port', web_port, '--strictPort'], env, ROOT / 'apps/ai-writing')
        ready(p, 'http://127.0.0.1:' + web_port)
    original = ('外部资料原件😀\r\n' + '备份原字节核对。' * 200).encode()
    doc = api(source, 'POST', '/kb/docs', files={'file': ('资料.txt', original)}, params={'title': '备份原件', 'doc_type': 'notes'})
    import_raw = '第一章 门\r\n原始导入正文😀。\r\n第二章 路\r\n第二章原文。'.encode()
    imported = api(source, 'POST', '/manuscript-imports', files={'file': ('备份作品.txt', import_raw)}, data={'encoding': 'auto', 'split_mode': 'auto'})
    plan = api(source, 'POST', '/manuscript-imports/' + imported['id'] + '/preview', json={'expectedRevision': imported['revision'], 'title': '完整备份验收作品', 'format': 'male_long'})
    result = api(source, 'POST', '/manuscript-imports/' + imported['id'] + '/commit', json={'planHash': plan['planHash'], 'requestId': str(uuid4()), 'decisions': []})
    imported = api(source, 'GET', '/manuscript-imports/' + imported['id'])
    project = result['projectId']; state['projectId'] = project
    artifact = api(source, 'GET', '/projects/' + project + '/artifacts')[0]
    current_text = '作者已修改并采纳的正文😀。\n' + '迁移后继续写作的内容。' * 30
    artifact = api(source, 'PATCH', '/projects/' + project + '/artifacts/' + artifact['id'], json={'bodyMarkdown': current_text, 'bodyJson': artifact['bodyJson'], 'expectedVersion': artifact['version'], 'viaOntologyAction': True})
    artifact = api(source, 'POST', '/projects/' + project + '/artifacts/' + artifact['id'] + '/adopt', json={'mode': 'strong', 'expectedVersion': artifact['version']})
    assert artifact['status'] == 'adopted'
    versions = api(source, 'GET', '/projects/' + project + '/artifacts/' + artifact['id'] + '/versions')
    assert len(versions) >= 2
    api(source, 'POST', '/projects/' + project + '/snapshots', json={'name': '作者历史快照'})
    memory_path = '/memories/projects/' + project + '/bible/story.md'
    memory = api(source, 'PUT', '/memory/file', json={'path': memory_path, 'content': '旧作品事实', 'projectId': project, 'actor': 'user'})
    api(source, 'POST', '/memory/versions', json={'path': memory_path, 'note': '初始事实快照'})
    api(source, 'PUT', '/memory/file', json={'path': memory_path, 'content': '当前作品事实😀', 'projectId': project, 'actor': 'user', 'expectedHash': memory['hash'], 'checkCas': True})
    api(source, 'POST', '/memory/versions', json={'path': memory_path, 'note': '当前事实快照'})
    historical = source_history(source_env, project, artifact['id'])
    mark('sourceFacts', versionCount=len(versions), adoptedVersion=artifact['version'], actualImportReceipt=True, originalHash=hashlib.sha256(original).hexdigest())
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        src_page, page = browser.new_page(accept_downloads=True), browser.new_page(accept_downloads=True)
        page_errors = []; state['pageErrors'] = page_errors
        for current in (src_page, page):
            current.set_default_timeout(20000)
            current.on('pageerror', lambda error: page_errors.append(str(error)))
        src_page.goto(source_web + '/settings')
        export_ui = src_page.get_by_role('region', name='完整备份与恢复')
        with src_page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/backups/exports')) as generated:
            export_ui.get_by_role('button', name='生成完整备份', exact=True).click()
        assert generated.value.status == 200, generated.value.text()
        exported = generated.value.json()
        with src_page.expect_download() as downloaded:
            export_ui.get_by_role('button', name='下载完整备份 ZIP', exact=True).click()
        package_path = FOLDER / 'author-library.zip'; downloaded.value.save_as(package_path)
        raw = package_path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == exported['packageHash']
        mark('actualBrowserDownload', byteCount=len(raw), packageHash=exported['packageHash'])
        page.goto(target_web + '/settings')
        restore_ui = page.get_by_role('region', name='完整备份与恢复')
        with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/backups/restores')) as uploaded:
            restore_ui.get_by_label('选择备份包', exact=True).set_input_files(str(package_path))
        assert uploaded.value.status == 200, uploaded.value.text()
        operation = uploaded.value.json(); state['restoreOperation'] = operation['id']
        assert operation['preview']['knowledgeIndexRebuildRequired'] is True
        expect(restore_ui.get_by_text('恢复预览', exact=True)).to_be_visible()
        expect(restore_ui.get_by_role('button', name='确认恢复到当前作品库', exact=True)).to_be_disabled()
        assert db('target', 'select count(*) from project')[0][0] == 0
        page.reload()
        expect(restore_ui.get_by_text('恢复预览', exact=True)).to_be_visible()
        restore_ui.get_by_label('确认恢复范围', exact=True).check()
        # Drop the actual committed response, not the request or product API.
        committed_response = {}
        def lose_response(route):
            response = route.fetch(); committed_response.update(status=response.status, result=response.json()); state['restoreAttempt'] = committed_response; save(); route.abort('failed') if response.status == 200 else route.fulfill(response=response)
        page.route('**/backups/' + operation['id'] + '/restore', lose_response)
        restore_ui.get_by_role('button', name='确认恢复到当前作品库', exact=True).click()
        expect(restore_ui.get_by_text('恢复完成', exact=True)).to_be_visible(timeout=30000)
        assert committed_response['status'] == 200
        assert committed_response['result']['knowledgeIndexRebuildRequired'] is True
        page.unroute('**/backups/' + operation['id'] + '/restore', lose_response)
        mark('responseLossRecovered', receiptVisibleWithoutDuplicate=True)
        verify_restored(project, artifact, doc, original, imported, import_raw, versions, historical)
        count_before = db('target', 'select count(*) from artifactversion')[0][0]
        # Reuse the browser's persisted exact confirmation identity after a cold API restart.
        intent = page.evaluate('(key)=>JSON.parse(localStorage.getItem(key))', 'writing-backup:restore:v1:' + operation['id'])
        target_stack.close(); target_stack = ExitStack(); stacks.enter_context(target_stack)
        start_api('target-restarted', target_env, target_stack)
        assert api(target, 'POST', '/backups/' + operation['id'] + '/restore', json=intent) == committed_response['result']
        assert db('target', 'select count(*) from artifactversion')[0][0] == count_before
        page.reload(); expect(restore_ui.get_by_text('恢复完成', exact=True)).to_be_visible()
        verify_restored(project, artifact, doc, original, imported, import_raw, versions, historical)
        # Start the real Node worker against the restored database: old jobs must remain unclaimed.
        worker_env = dict(target_env, API_BASE='http://127.0.0.1:8141', AGENT_SUBAGENT_FORK='true',
                          AGENT_SESSION_ROOT=str(FOLDER/'sessions'))
        worker = start('target-node', [NODE, '--experimental-strip-types', 'src/index.js'], worker_env, ROOT/'services/agent-worker')
        time.sleep(3)
        assert worker.poll() is None
        assert db('target', 'select status from job where id=?', (historical['job'],)) == [('cancelled',)]
        assert db('target', 'select status from agentrun where id=?', (historical['run'],)) == [('stopped',)]
        assert not db('target', 'select id from usageevent')
        state['actualWorkerNoReplayVerified'] = True
        mark('coldRestartAndIdempotency', unchangedVersionCount=count_before, oldExecutionInert=True)
        # Same package after an author edit must preview a conflict, never overwrite it.
        edited_text = artifact['bodyMarkdown'] + '\n恢复后人工续写定位针U13😀。'
        page.goto(target_web + '/studio/male_long?projectId=' + project)
        page.get_by_role('tab', name='章节', exact=True).click()
        page.get_by_role('button', name='第' + str(artifact['bodyJson']['episodeNo']) + '章', exact=False).first.click()
        editor = page.get_by_label('正文，支持选中文本引用给助手', exact=True)
        expect(editor).to_have_value(artifact['bodyMarkdown'].replace('\r\n', '\n'))
        page.get_by_role('button', name='编辑正文', exact=True).click(); editor.fill(edited_text)
        with page.expect_response(lambda r: r.request.method == 'PATCH' and '/artifacts/' in r.url) as saved:
            page.get_by_role('button', name='保存', exact=True).click()
        assert saved.value.status == 200, saved.value.text()
        edited = saved.value.json()
        exported_text = requests.post(target + '/projects/' + project + '/export', json={'title': '恢复后作品', 'format': 'txt', 'sections': [{'heading': edited['title'], 'body': edited_text}]}, timeout=30)
        assert exported_text.status_code == 200 and edited_text in exported_text.content.decode('utf-8-sig')
        page.goto(target_web + '/settings')
        with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/backups/restores')) as conflicting:
            restore_ui.get_by_label('选择备份包', exact=True).set_input_files(str(package_path))
        assert conflicting.value.status == 200 and conflicting.value.json()['preview']['conflictCount'] > 0
        expect(restore_ui.get_by_role('button', name='确认恢复到当前作品库', exact=True)).to_be_disabled()
        assert next(row for row in api(target, 'GET', '/projects/' + project + '/artifacts') if row['id'] == artifact['id'])['bodyMarkdown'] == edited_text
        damaged = bytearray(raw); damaged[len(damaged)//2] ^= 1
        bad = requests.post(target + '/backups/restores', files={'file': ('damaged.zip', bytes(damaged))}, timeout=30)
        assert bad.status_code in (400, 422)
        mark('authorEditExportAndConflicts', editedVersion=edited['version'], malformedRejected=True, existingWorkPreserved=True)
        save(stage='actualMiniMaxRead')
        conversation = api(target, 'POST', '/conversations', json={'projectId': project, 'source': 'assistant'})
        args = {'project_id': project, 'artifact_id': artifact['id'], 'field': 'bodyMarkdown', 'expectedVersion': edited['version'], 'query': '恢复后人工续写定位针U13😀', 'limit': 500}
        state['paidModelPhaseStarted'] = True; save()
        response = requests.post(target + '/conversations/' + conversation['id'] + '/chat', json={'message': '只读核查，不写入不派单。调用一次read_artifact，原样参数JSON：' + json.dumps(args, ensure_ascii=False) + '。成功后停止，只报告版本和定位，不宣称全文审阅或QA通过。', 'clientMessageId': str(uuid4())}, timeout=300)
        response.raise_for_status()
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
        reads = [e['detail'] for e in events if e.get('event') == 'tool_result' and e.get('tool') == 'read_artifact']
        good = [r for r in reads if isinstance(r.get('bodyMarkdown'), str)]
        assert good, 'No successful actual model read; retain actual events'
        read = good[-1]
        assert read['artifact']['version'] == edited['version'] and '恢复后人工续写定位针U13😀' in read['bodyMarkdown']
        assert read['bodyMarkdown'] == edited_text[read['charOffset']:read['endCharOffset']]
        assert read['contentHash'] == hashlib.sha256(edited_text.encode()).hexdigest()
        usage = api(target, 'GET', '/usage'); assert usage and all(row['model'] == 'MiniMax-M3.1-Flash' for row in usage)
        save(modelEvents=events, usage=usage, chatUsageRecords=len(usage))
        mark('actualMiniMaxRead', exactRestoredEditedVersion=True, exactSlice=True, noAutomaticReplay=True)
        assert not page_errors, page_errors
        browser.close()
    assert state['codeHashes'] == {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in state['codeHashes']}
    save(stage='verified', sourceCodeHashesMatched=True)
    print(json.dumps({'stage': state['stage'], 'chatUsageRecords': state['chatUsageRecords'], 'phases': list(state['phases'])}))
except BaseException as error:
    try:
        usage = api(target, 'GET', '/usage'); save(usage=usage, chatUsageRecords=len(usage))
    except Exception:
        pass
    save(error=type(error).__name__ + ': ' + str(error))
    raise
finally:
    stacks.close()
    save(cleanedUp=all(process.poll() is not None for process in children))
