"""Actual import HTTP/browser and MiniMax acceptance; isolated, retained SQLite fixture.

Parsing/importing is deterministic and must not call a model. The final read-only
assistant checks use the real configured MiniMax account. No API/model substitute.
"""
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
from real_acceptance_processes import node_binary

root = Path(__file__).resolve().parents[2]
folder = Path(tempfile.mkdtemp(prefix='manuscript-import-real-'))
report = Path(os.environ.get('IMPORT_REAL_REPORT', '/tmp/manuscript-import-real.json'))
base, web = 'http://127.0.0.1:8132/api/v1', 'http://127.0.0.1:5187'
children = []
state = {'mockApi': False, 'mockModel': False, 'folder': str(folder), 'phases': {}, 'processes': []}
paths = ['services/api/app/manuscript_import_parse.py', 'services/api/app/manuscript_imports.py',
         'services/api/app/routers/manuscript_imports.py', 'services/api/app/models.py',
         'services/api/app/routers/projects.py', 'apps/ai-writing/src/features/projects/ManuscriptImportDialog.tsx',
         'apps/ai-writing/src/features/projects/manuscriptImportState.ts', 'apps/ai-writing/src/api/client.ts']
state['codeHashes'] = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in paths}


def save(**values):
    state.update(values)
    report.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    os.chmod(report, 0o600)


def request(method, path, **kwargs):
    return requests.request(method, base + path, timeout=300, **kwargs)


def api(method, path, **kwargs):
    response = request(method, path, **kwargs)
    response.raise_for_status()
    return response.json()


def start(name, args, cwd):
    log = folder / (name + '.log')
    with log.open('w') as out:
        os.chmod(log, 0o600)
        process = subprocess.Popen(args, cwd=cwd, env=env, stdout=out, stderr=out)
    children.append(process)
    state['processes'].append({'name': name, 'pid': process.pid})
    save()
    return process


def ready(process, url):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        assert process.poll() is None, 'Owned process exited before readiness'
        try:
            if requests.get(url, timeout=1).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(.2)
    raise TimeoutError('Service startup')


def upload(raw, name='原稿.txt', encoding='auto'):
    return api('POST', '/manuscript-imports', files={'file': (name, raw)}, data={'encoding': encoding})


def preview(draft, format='male_long', project=None, mappings=None):
    return api('POST', '/manuscript-imports/' + draft['id'] + '/preview', json={
        'expectedRevision': draft['revision'], 'title': '实际导入验收', 'format': format,
        **({'projectId': project} if project else {}), **({'mappings': mappings} if mappings else {})})


def commit(draft, plan, decisions=None):
    return api('POST', '/manuscript-imports/' + draft['id'] + '/commit', json={
        'planHash': plan['planHash'], 'requestId': str(uuid4()), 'decisions': decisions or []})


def rows(project):
    return api('GET', '/projects/' + project + '/artifacts')


def sql_count(table):
    assert table in {'project', 'artifact', 'artifactversion', 'ontoobject', 'job', 'usageevent'}
    with sqlite3.connect(folder / 'test.db') as db:
        return db.execute('select count(*) from ' + table).fetchone()[0]


def mark(name, **facts):
    state['phases'][name] = {'passed': True, **facts}
    save(stage=name)


def ui_upload(page, raw, name='原稿.txt', target=None):
    page.goto(web + '/projects')
    page.get_by_role('button', name='导入作品', exact=True).click()
    dialog = page.get_by_role('dialog', name='导入作品', exact=True)
    expect(dialog).to_be_visible()
    # A fresh browser context is used for each independent upload.
    if target:
        dialog.get_by_label('导入目标项目', exact=True).click()
        page.get_by_role('menuitemradio', name=target, exact=True).click()
    dialog.get_by_label('作品文件', exact=True).set_input_files({
        'name': name, 'mimeType': 'application/octet-stream', 'buffer': raw})
    with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/manuscript-imports')) as sent:
        dialog.get_by_role('button', name='解析并预览', exact=True).click()
    assert sent.value.status == 200, sent.value.text()
    draft = sent.value.json()
    expect(dialog.get_by_label('章节标题1', exact=True)).to_be_visible()
    return dialog, draft


def ui_preview(page, dialog):
    with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/preview')) as sent:
        dialog.get_by_role('button', name='重新核对预览', exact=True).click()
    assert sent.value.status == 200, sent.value.text()
    expect(dialog.get_by_role('button', name='重新核对预览', exact=True)).to_be_enabled()
    return sent.value.json()


def edit_in_studio(page, project, format, unit, original, replacement):
    page.goto(web + '/studio/' + format + '?projectId=' + project)
    page.get_by_role('tab', name='分集' if format == 'duanju' else '章节', exact=True).click()
    page.get_by_role('button', name=unit).click()
    editor = page.get_by_label('正文，支持选中文本引用给助手', exact=True)
    expect(editor).to_be_visible(timeout=15000)
    expect(editor).to_have_value(original.replace('\r\n', '\n'))
    page.get_by_role('button', name='编辑正文', exact=True).click()
    editor.fill(replacement)
    with page.expect_response(lambda r: r.request.method == 'PATCH' and '/artifacts/' in r.url) as saved:
        page.get_by_role('button', name='保存', exact=True).click()
    assert saved.value.status == 200, saved.value.text()
    return saved.value.json()


for port in (8132, 5187):
    with socket.socket() as check:
        assert check.connect_ex(('127.0.0.1', port)) != 0, 'Acceptance port already occupied'
node = node_binary()
env = dict(os.environ)
env.update({k: v for k, v in dotenv_values(root / '.env').items() if v is not None})
env.update(DATABASE_URL='sqlite:///' + str(folder / 'test.db'), SEED_ON_START='false',
           REDIS_URL='redis://127.0.0.1:6387/0', LLM_DEFAULT_PROVIDER='minimax',
           EMBEDDING_BASE_URL='', EMBEDDING_API_KEY='', AGENT_OTEL_ENABLED='false',
           JOB_QUEUE_KEY='manuscript-import:jobs', JOB_AGENT_QUEUE_KEY='manuscript-import:agent',
           JOB_EVENTS_CHANNEL_PREFIX='manuscript-import:events:', JOB_CANCEL_PREFIX='manuscript-import:cancel:',
           GATE_ENGINE_NODE=node, PATH=str(Path(node).parent) + ':' + env.get('PATH', ''),
           PYTHONPATH=':'.join(str(root / p) for p in ('services/api', 'services/job-worker', 'packages/llm-gateway')),
           LLM_MODEL_CONTEXT_WINDOWS='{"MiniMax-M3.1-Flash":65536}',
           VITE_API_BASE='http://127.0.0.1:8132', API_CORS_ORIGINS=web)
assert env.get('MINIMAX_API_KEY'), 'Actual MiniMax account is required'
api_args = [str(root / 'services/api/.venv/bin/python'), '-m', 'uvicorn', 'app.main:app',
            '--host', '127.0.0.1', '--port', '8132', '--no-access-log']
try:
    server = start('api', api_args, root / 'services/api')
    ready(server, base + '/jobs')
    frontend = start('web', [node, str(root / 'apps/ai-writing/node_modules/vite/bin/vite.js'),
                             '--host', '127.0.0.1', '--port', '5187', '--strictPort'], root / 'apps/ai-writing')
    ready(frontend, web)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = context.new_page()
        page.set_default_timeout(15000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        source = '书名\r\n前言😀\r\n第一卷 初始\r\n第一章 门\r\n' + '原文定位段落😀。' * 9000 + '\r\n独一导入针M53😀\r\n第二章 路\r\n第二份原文。\r\n第二卷 转折\r\n第一章 归来\r\n终。'
        raw = source.encode()
        dialog, draft = ui_upload(page, raw)
        assert len(draft['sections']) == 3
        assert sql_count('project') == sql_count('artifact') == sql_count('job') == sql_count('usageevent') == 0
        dialog.get_by_label('目标编号1', exact=True).fill('30')
        plan = ui_preview(page, dialog)
        page.reload()
        page.get_by_role('button', name='导入作品', exact=True).click()
        dialog = page.get_by_role('dialog', name='导入作品', exact=True)
        expect(dialog.get_by_label('目标编号1', exact=True)).to_have_value('30')
        dialog.get_by_label('已核对导入预览', exact=True).check()
        committed = []
        sent_inputs = []

        def lose_response(route):
            # The actual server commits the original request. Only delivery to
            # the browser is interrupted; no success or failure response is faked.
            response = route.fetch()
            assert response.status == 200, response.text()
            committed.append(response.json())
            sent_inputs.append(route.request.post_data_json)
            route.abort('connectionreset')

        page.route('**/manuscript-imports/' + draft['id'] + '/commit', lose_response)
        dialog.get_by_role('button', name='确认导入草稿', exact=True).click()
        expect(dialog.get_by_role('alert')).to_be_visible()
        assert len(committed) == 1
        result = committed[0]
        pid = result['projectId']
        page.unroute('**/manuscript-imports/' + draft['id'] + '/commit', lose_response)
        page.reload()
        page.get_by_role('button', name='导入作品', exact=True).click()
        dialog = page.get_by_role('dialog', name='导入作品', exact=True)
        expect(dialog.get_by_role('heading', name='导入完成', exact=True)).to_be_visible()
        assert api('POST', '/manuscript-imports/' + draft['id'] + '/commit', json=sent_inputs[0]) == result
        assert sql_count('project') == 1 and sql_count('artifact') == sql_count('artifactversion') == sql_count('ontoobject') == 3
        assert request('GET', '/manuscript-imports/' + draft['id'] + '/source').content == raw
        imported = rows(pid)
        first = next(a for a in imported if a['bodyJson']['episodeNo'] == 30)
        originals = {a['id']: a for a in imported}
        assert ''.join(originals[r['artifactId']]['bodyMarkdown'] for r in result['rows']) == source
        assert all(a['status'] == 'draft' for a in imported)
        mark('browserUploadAndLostResponse', projectId=pid, importId=draft['id'], exactOriginal=True,
             chapters=3, recoveredSameReceipt=True, rawHash=hashlib.sha256(raw).hexdigest())
        dialog.get_by_role('button', name='进入创作台继续编辑', exact=True).click()
        edited_text = '作者修改针M53😀\n' + first['bodyMarkdown'].replace('\r\n', '\n')
        edited = edit_in_studio(page, pid, 'male_long', '第30章', first['bodyMarkdown'], edited_text)
        assert edited['version'] == 2 and edited['bodyMarkdown'] == edited_text
        duplicate = upload(raw)
        duplicate_plan = preview(duplicate, project=pid)
        assert all(s['defaultAction'] == 'skip' for s in duplicate_plan['sections'])
        assert commit(duplicate, duplicate_plan)['created'] == 0 and len(rows(pid)) == 3
        mark('nativeEditorAndRenumberedDuplicate', artifactId=edited['id'], version=2)

        # Real HTTP parser/format matrix: no model is involved in imports.
        for format in ['manju', 'duanju', 'short_novel', 'male_long', 'female_long', 'ip_adapt']:
            item = upload('第一章 门\n场景原文😀\n第二章 路\n末尾'.encode())
            completed = commit(item, preview(item, format=format))
            artifacts = rows(completed['projectId'])
            assert len(artifacts) == 2 and all(a['type'] == ('scene' if format == 'duanju' else 'manuscript') for a in artifacts)
            if format == 'duanju':
                scene_project = completed['projectId']
                scene = next(a for a in artifacts if a['bodyJson']['episodeNo'] == 1)
        mark('sixNativeFormats', formats=6)
        scene_text = '场景编辑针M53😀\n场景原文已由作者修改。'
        scene_edited = edit_in_studio(page, scene_project, 'duanju', '场 ' + scene['bodyJson']['scene_header'], scene['bodyMarkdown'], scene_text)
        assert scene_edited['bodyMarkdown'] == scene_edited['bodyJson']['script_body'] == scene_text
        mark('sceneNativeEditor', artifactId=scene_edited['id'], version=scene_edited['version'])
        gb = '第一章 原稿\r\n严格编码原文。'.encode('gb18030')
        assert request('POST', '/manuscript-imports', files={'file': ('GB原稿.txt', gb)}).status_code == 422
        gb_draft = upload(gb, 'GB原稿.txt', 'gb18030')
        gb_result = commit(gb_draft, preview(gb_draft))
        assert rows(gb_result['projectId'])[0]['bodyMarkdown'] == gb.decode('gb18030')
        md = '# 第一卷 起点\n## 门\n```text\n## 伪标题\n```\n# 第二卷 远方\n## 路\n终。'
        md_draft = upload(md.encode(), '原稿.md')
        assert len(md_draft['sections']) == 2
        md_result = commit(md_draft, preview(md_draft))
        assert ''.join({a['id']: a for a in rows(md_result['projectId'])}[r['artifactId']]['bodyMarkdown'] for r in md_result['rows']) == md
        # Generate a real DOCX with the project's installed parser dependency.
        docx = folder / '原稿.docx'
        make_docx = "from docx import Document\nimport sys\nd=Document();d.add_paragraph('第一章 门');d.add_paragraph('段落原文😀');t=d.add_table(rows=1,cols=2);t.cell(0,0).text='表格甲';t.cell(0,1).text='表格乙';d.add_paragraph('第二章 路');d.add_paragraph('末尾');d.save(sys.argv[1])"
        subprocess.run([api_args[0], '-c', make_docx, str(docx)], check=True, env=env)
        doc_draft = upload(docx.read_bytes(), '原稿.docx')
        doc_result = commit(doc_draft, preview(doc_draft))
        doc_bodies = {a['id']: a['bodyMarkdown'] for a in rows(doc_result['projectId'])}
        doc_text = ''.join(doc_bodies[r['artifactId']] for r in doc_result['rows'])
        assert doc_text.index('段落原文😀') < doc_text.index('表格甲') < doc_text.index('表格乙') < doc_text.index('第二章')
        assert request('GET', '/manuscript-imports/' + doc_draft['id'] + '/source').content == docx.read_bytes()
        mark('encodingMarkdownDocx', gbStrict=True, markdownFences=True, docxParagraphTableOrder=True)

        # Browser conflict decisions against an actual existing project.
        context2 = browser.new_context(viewport={'width': 1440, 'height': 1100})
        second_page = context2.new_page()
        second_page.on('pageerror', lambda error: errors.append(str(error)))
        dialog2, replacement_draft = ui_upload(second_page, '第一章 门\n新的第一节。\n第二章 路\n替换后的第二节。'.encode(), target='原稿')
        replacement_plan = ui_preview(second_page, dialog2)
        # The second existing chapter is the exact replace target; first has
        # been renumbered and is explicitly copied in this separate source.
        dialog2.get_by_label('冲突处理1', exact=True).click()
        second_page.get_by_role('menuitemradio', name='另存草稿，保留现稿', exact=True).click()
        dialog2.get_by_label('冲突处理2', exact=True).click()
        second_page.get_by_role('menuitemradio', name='替换所选版本，保留旧版', exact=True).click()
        dialog2.get_by_label('已核对导入预览', exact=True).check()
        target = replacement_plan['sections'][1]['targets'][0]
        before_stale = len(rows(pid))
        api('PATCH', '/projects/' + pid + '/artifacts/' + target['id'], json={
            'expectedVersion': target['version'], 'bodyMarkdown': '另一编辑者的修改', 'viaOntologyAction': True})
        with second_page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/commit')) as stale:
            dialog2.get_by_role('button', name='确认导入草稿', exact=True).click()
        assert stale.value.status == 409
        assert len(rows(pid)) == before_stale
        ui_preview(second_page, dialog2)
        dialog2.get_by_label('冲突处理1', exact=True).click()
        second_page.get_by_role('menuitemradio', name='另存草稿，保留现稿', exact=True).click()
        dialog2.get_by_label('冲突处理2', exact=True).click()
        second_page.get_by_role('menuitemradio', name='替换所选版本，保留旧版', exact=True).click()
        dialog2.get_by_label('已核对导入预览', exact=True).check()
        with second_page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith('/commit')) as replaced:
            dialog2.get_by_role('button', name='确认导入草稿', exact=True).click()
        assert replaced.value.status == 200, replaced.value.text()
        assert replaced.value.json()['created'] == replaced.value.json()['replaced'] == 1
        assert len(rows(pid)) == before_stale + 1
        with sqlite3.connect(folder / 'test.db') as db:
            assert db.execute('select body_markdown from artifactversion where artifact_id=? and version=?', (target['id'], target['version'] + 1)).fetchone()[0] == '另一编辑者的修改'
        mark('browserConflictRollbackAndReplace', staleReturned409=True, noPartialWrite=True, oldVersionPreserved=True)
        dialog2.get_by_role('button', name='删除导入原文件', exact=True).click()
        second_page.get_by_role('button', name='删除导入原文件', exact=True).last.click()
        expect(dialog2.get_by_text('应用留存的原文件与预览文字已删除，作品正文和导入回执仍保留。', exact=True)).to_be_visible()
        assert request('GET', '/manuscript-imports/' + replacement_draft['id'] + '/source').status_code == 410
        assert len(rows(pid)) == before_stale + 1
        mark('browserDeleteOriginalOnly', originalUnavailable=True, chaptersPreserved=True)
        assert sql_count('usageevent') == sql_count('job') == 0
        mark('deterministicImportNoModelOrJob', usageEvents=0, jobs=0)
        # Release SSE connections before an actual cold restart.
        page.goto('about:blank')
        second_page.goto('about:blank')
        context2.close()
        server.terminate()
        server.wait(20)
        server = start('api-restarted', api_args, root / 'services/api')
        ready(server, base + '/jobs')
        assert api('GET', '/manuscript-imports/' + draft['id'])['result'] == result
        assert request('GET', '/manuscript-imports/' + draft['id'] + '/source').content == raw
        mark('coldRestartReceiptAndSource', sameReceipt=True, sourceUnchanged=True)

        for label, project, artifact, needle, expected_body in [
            ('manuscriptRealRead', pid, edited, '独一导入针M53😀', edited_text),
            ('sceneRealRead', scene_project, scene_edited, '场景编辑针M53😀', scene_text),
        ]:
            conv = api('POST', '/conversations', json={'title': '导入后按版本读取验收', 'projectId': project})
            args = {'project_id': project, 'artifact_id': artifact['id'], 'field': 'bodyMarkdown',
                    'expectedVersion': artifact['version'], 'query': needle, 'limit': 500}
            save(stage=label)
            response = request('POST', '/conversations/' + conv['id'] + '/chat', json={
                'message': '只读核查，不写入不派单。调用一次read_artifact，参数JSON原样为：' + json.dumps(args, ensure_ascii=False) + '。收到成功原文后停止，简短报告版本和定位，不能宣称全文审阅或QA通过，不复述正文。',
                'clientMessageId': str(uuid4())})
            response.raise_for_status()
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
            state['phases'][label] = {'events': events, 'conversationId': conv['id']}
            save()
            reads = [e['detail'] for e in events if e.get('event') == 'tool_result' and e.get('tool') == 'read_artifact']
            good = [r for r in reads if isinstance(r.get('bodyMarkdown'), str)]
            assert good, 'No successful actual model read'
            receipt = good[-1]
            assert receipt['artifact']['version'] == artifact['version']
            assert receipt['bodyMarkdown'] == expected_body[receipt['charOffset']:receipt['endCharOffset']]
            assert needle in receipt['bodyMarkdown']
            assert receipt['contentHash'] == hashlib.sha256(expected_body.encode()).hexdigest()
            assert len(json.dumps(receipt, ensure_ascii=False, separators=(',', ':')).encode()) <= 6000
            state['phases'][label].update(passed=True, exactVersion=True, exactSlice=True, rejectedAttempts=len(reads) - len(good))
            save()
            page.goto(web + '/agent?c=' + conv['id'])
            expect(page.locator('.chat-thread')).to_be_visible()
            page.reload()
            expect(page.locator('.chat-thread')).to_be_visible()
        usage = api('GET', '/usage')
        assert usage and all(u['model'] == 'MiniMax-M3.1-Flash' for u in usage)
        assert not api('GET', '/jobs')
        assert next(a for a in rows(pid) if a['id'] == edited['id'])['bodyMarkdown'] == edited_text
        assert next(a for a in rows(scene_project) if a['id'] == scene_edited['id'])['bodyJson']['script_body'] == scene_text
        assert not errors, errors
        browser.close()
    assert state['codeHashes'] == {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in paths}
    save(stage='verified', chatUsageRecords=len(usage), usage=usage, pageErrors=errors,
         sourceHashesMatched=True, provider='minimax', quotaExhausted=False)
except Exception as error:
    save(error=type(error).__name__ + ': ' + str(error)[:1600])
    raise
finally:
    for process in reversed(children):
        if process.poll() is None:
            process.terminate()
            process.wait(20)
    save(cleanedUp=all(process.poll() is not None for process in children))
print(json.dumps({'stage': state['stage'], 'chatUsageRecords': state['chatUsageRecords']}))
