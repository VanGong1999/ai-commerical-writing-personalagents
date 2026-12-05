"""Real API/SQLite indexing and MiniMax evidence-to-read acceptance; no mocked responses."""
import json
import os
import subprocess
import time
from pathlib import Path

import requests
from dotenv import dotenv_values

root = Path(__file__).resolve().parents[2]
base = os.environ.get('KB_EVIDENCE_API', 'http://127.0.0.1:8110/api/v1')
folder = Path(Path('/tmp/kb-bulk-real-dir').read_text().strip()).resolve()
assert folder.is_relative_to(Path('/tmp')) and folder.name.startswith('kb-bulk-real-')
report = Path(os.environ.get('E2E_REPORT', '/tmp/kb-evidence-search-real.json'))
state = {'mockModel': False, 'mockApi': False, 'provider': 'MiniMax'}


def save(**values):
    state.update(values)
    report.write_text(json.dumps(state, ensure_ascii=False, indent=2))


def api(method, path, **kwargs):
    response = requests.request(method, base + path, timeout=30, **kwargs)
    response.raise_for_status()
    return response.json()


def upload(title, text):
    return api('POST', '/kb/docs', params={'title': title, 'doc_type': 'notes'}, data={'content': text})


try:
    suffix = str(time.time_ns())
    exact = '重建锚点BULK' + suffix
    absent = '私有锚点FOREIGN' + suffix
    first = '系统文定位' + suffix
    second = '末世定位' + suffix
    multi = first + ' + ' + second
    source = ' \r\n第1章 早先提及\r\n' + first + '\r\n第2章 背景\r\n' + '这是一段普通背景正文。\r\n' * 6000 + '\r\n第3章 正确组合\r\n' + exact + '。' + first + '。' + second + '。核对金额7319。\r\n'
    doc = upload('真实定位证据 ' + suffix, source)
    save(docId=doc['id'], queryExact=exact, queryAbsent=absent, queryMulti=multi)
    bulk = api('POST', '/kb/reindex')['jobId']
    env = dict(os.environ)
    env.update({k: v for k, v in dotenv_values(root / '.env').items() if v is not None})
    env.update(DATABASE_URL='sqlite:///' + str(folder / 'bulk.db'), REDIS_URL='redis://127.0.0.1:6387/0',
               LLM_DEFAULT_PROVIDER='minimax', JOB_EVENTS_CHANNEL_PREFIX='bulk-real:events:',
               JOB_CANCEL_PREFIX='bulk-real:cancel:',
               PYTHONPATH=str(root / 'services/api') + ':' + str(root / 'services/job-worker') + ':' + str(root / 'packages/llm-gateway'))
    log = folder / ('search-index-' + suffix + '.log')
    with log.open('w') as output:
        os.chmod(log, 0o600)
        process = subprocess.Popen([str(root / 'services/api/.venv/bin/python'), '-c',
                                    'import asyncio,sys; from main import process_one; asyncio.run(process_one(sys.argv[1],{}))', bulk],
                                   env=env, stdout=output, stderr=output)
    save(indexJobId=bulk, indexProcessId=process.pid)
    process.wait(timeout=180)
    assert process.returncode == 0, str(log)
    job = next(j for j in api('GET', '/jobs') if j['id'] == bulk)
    assert job['status'] == 'succeeded', job['status']
    own = api('GET', '/kb/search', params={'q': exact})
    missing = api('GET', '/kb/search', params={'q': absent})
    combined = api('GET', '/kb/search', params={'q': multi})
    assert [m['docId'] for m in own['matches']] == [doc['id']]
    assert not missing['matches'] and not missing['docs']
    hit = next(m for m in combined['matches'] if m['docId'] == doc['id'])
    anchor = hit['readHint']['query']
    assert anchor in [first, second] and anchor != multi
    read = api('GET', '/kb/docs/' + doc['id'] + '/text', params={'query': anchor, 'offset': hit['readHint']['offset'], 'expected_hash': hit['readHint']['expectedHash'], 'limit': 300})
    assert anchor in read['text'] and second in read['text'] and read['offset'] > 40000
    assert source.index(anchor) < 100 and hit['readHint']['offset'] > 40000
    save(apiEvidence={'exact': own, 'absent': missing, 'combined': combined, 'read': read})
    project = api('POST', '/projects', json={'title': '搜索到读取的真实定位验收', 'format': 'manju', 'market': 'cn'})
    task = (f'由你自己只读核查，不委派、不写稿件或记忆。先 kb_search(query="{exact}",sourceScope="documents")，'
            f'再 kb_search(query="{absent}",sourceScope="documents")，这个不存在的词应没有命中。'
            f'接着 kb_search(query="{multi}",sourceScope="documents")。找到资料后严格使用该命中的 readHint 参数调用 kb_read，'
            '不要把含加号的整条检索式用作读取query，也不要从开头遍历大文件。核对金额7319。'
            '完成上述三次检索和原文读取后执行 FormatSelected、ChunkPolicy 和 done_check。')
    run = api('POST', '/runs', json={'projectId': project['id'], 'agentId': 'orch.writing', 'inputJson': {'format': 'manju', 'task': task}})
    save(stage='model', parentRunId=run['id'], projectId=project['id'])
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        replay = api('GET', '/runs/' + run['id'] + '/replay')
        if replay['run']['status'] in ['succeeded', 'failed', 'dead', 'cancelled']:
            break
        time.sleep(.3)
    else:
        raise TimeoutError('Tracked native run ' + run['id'])
    usage = [u for u in api('GET', '/usage', params={'project_id': project['id']}) if u.get('runId') == run['id']]
    results = [s['payload'] for s in replay['steps'] if s['kind'] == 'tool_result' and s['payload'].get('name') in ['kb_search', 'kb_read']]
    save(runStatus=replay['run']['status'], usageEvidence=usage, toolResults=results)
    assert replay['run']['status'] == 'succeeded'
    assert usage and all(u['model'] == 'MiniMax-M3.1-Flash' for u in usage)
    searches = [json.loads(p['result']) for p in results if p['name'] == 'kb_search']
    assert any(p.get('query') == absent and p['hits'] == [] for p in searches)
    assert any(p.get('query') == multi and any(h['readHint'].get('query') == anchor for h in p['hits']) for p in searches)
    reads = [json.loads(p['result']) for p in results if p['name'] == 'kb_read']
    assert any('7319' in p.get('text', '') and p.get('offset', 0) > 40000 for p in reads)
    assert not api('GET', '/projects/' + project['id'] + '/artifacts')
    save(stage='verified', totalModelCalls=len(usage), sourceCharacters=len(source), repeatedAnchorEarlier=True, crlfSource=True,
         note='Actual API and SQLite index, followed by actual MiniMax tool selection and reading. Offline regressions are reported separately.')
    print(json.dumps({'stage': state['stage'], 'runId': run['id'], 'modelCalls': len(usage)}))
except Exception as error:
    save(error=str(error)[:1600])
    raise
