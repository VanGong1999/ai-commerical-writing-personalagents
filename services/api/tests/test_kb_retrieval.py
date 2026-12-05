"""kb_retrieval 检索层测试：编码容错 / 分词 / 章节切分 / 索引与混合检索 / 单字兜底 / API。"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from sqlmodel import Session, select
from starlette.testclient import TestClient

from app.db import engine, init_db
from app.main import app
from app.models import KnowledgeDoc, new_id
from app.settings import get_settings
import kb_retrieval as kr

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _setup_db():
    init_db()
    yield


def _add_doc(title: str, text: str, *, doc_type: str = "novel", author: str | None = None) -> KnowledgeDoc:
    doc = KnowledgeDoc(
        id=new_id(),
        title=title,
        doc_type=doc_type,
        author=author,
        tags=["测试"],
        word_count=len(text),
        user_id=get_settings().demo_user_id,
    )
    with Session(engine) as s:
        s.add(doc)
        s.commit()
        s.refresh(doc)
    kr.index_document(doc.id, title, text)
    return doc


def test_read_text_robust_gbk():
    raw = "《镇魂》作者：priest\n第一章 引子\n赵云澜是特别调查处处长。\n"
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
        f.write(raw.encode("gb18030"))
        path = f.name
    try:
        text = kr.read_text_robust(path)
        assert "镇魂" in text and "赵云澜" in text
    finally:
        Path(path).unlink(missing_ok=True)


def test_tokenizers_symmetric():
    idx = kr.index_tokens("退婚打脸")
    assert "退婚" in idx and "打脸" in idx
    # 查询侧 bigram 与写入侧一致
    assert kr.query_tokens("退婚") == ["退婚"]
    assert kr.query_tokens("爽") == ["爽"]
    # ASCII 单词整体保留，不做 bigram
    assert "pubg" in kr.index_tokens("PUBG世纪网恋")
    assert kr.query_tokens("PUBG") == ["pubg"]


def test_split_query_terms():
    assert kr.split_query_terms("系统文 + 末世、开篇") == ["系统文", "末世", "开篇"]


def test_segment_text_chapters():
    text = "".join(f"第{i}章 标题{i}\n正文内容{i}\n" for i in range(1, 6))
    segs = kr.segment_text(text)
    assert len(segs) == 5
    assert segs[0][0].startswith("第1章")


def test_index_and_search_hybrid():
    doc = _add_doc(
        "《镇魂》",
        "第1章 引子\n赵云澜是特别调查处处长。\n第2章 相遇\n沈巍是大学教授，与赵云澜相遇。退婚打脸桥段在此展开。\n",
        author="priest",
    )
    with Session(engine) as s:
        hits = kr.search_documents(s, "退婚打脸", limit=5)
        assert hits
        assert hits[0]["docId"] == doc.id
        assert hits[0]["title"] == "《镇魂》"
        assert hits[0]["snippets"]
        # 命中片段应含关键词
        assert any("退婚打脸" in sn["text"] for sn in hits[0]["snippets"])


def test_single_char_fallback():
    _add_doc("爽文", "第1章\n这本书很爽，主角一路碾压。\n")
    with Session(engine) as s:
        hits = kr.search_documents(s, "碾压", limit=5)
        assert hits
        assert hits[0]["title"] == "爽文"


def test_delete_index():
    doc = _add_doc("待删", "第1章\n独一无二的词组甲壳虫乐队。\n")
    kr.delete_document_index(doc.id)
    with Session(engine) as s:
        hits = kr.search_documents(s, "甲壳虫", limit=5)
        assert all(h["docId"] != doc.id for h in hits)


@pytest.mark.parametrize('changed', ['hash', 'uri', 'file', 'deleted_file'])
def test_old_index_body_is_rejected_after_source_changes(tmp_path, changed):
    import hashlib
    text = '旧版私有锚点STALE88224只属于原始文件。'
    path = tmp_path / 'source.txt'
    path.write_text(text)
    doc = _add_doc('来源版本核对', text)
    with Session(engine) as session:
        row = session.get(KnowledgeDoc, doc.id)
        row.storage_uri = str(path)
        row.hash = hashlib.sha256(text.encode()).hexdigest()
        session.add(row); session.commit()
    kr.index_document(doc.id, doc.title, text)
    with Session(engine) as session:
        assert any(hit['docId'] == doc.id for hit in kr.search_documents(session, 'STALE88224'))
        row = session.get(KnowledgeDoc, doc.id)
        if changed == 'hash': row.hash = 'f' * 64
        elif changed == 'uri': row.storage_uri = 'inline:已授权的新来源'
        elif changed == 'file': path.write_text('同路径现在已经换成了新版本。')
        else: path.unlink()
        session.add(row); session.commit()
        assert all(hit['docId'] != doc.id for hit in kr.search_documents(session, 'STALE88224'))


def test_search_api_shape():
    _add_doc("API检索", "第1章\n赵云澜特别调查处关键词命中测试。\n")
    res = client.get("/api/v1/kb/search", params={"q": "特别调查处"})
    assert res.status_code == 200
    body = res.json()
    assert "docs" in body and "local" in body and "answer" in body
    assert "matches" in body


def test_uploaded_text_character_pages_preserve_legacy_full_read():
    text = "第一章\n" + "他转过身，推开门。" * 2000
    doc = _add_doc("分页原文", text)
    with Session(engine) as s:
        row = s.get(KnowledgeDoc, doc.id)
        row.storage_uri = "inline:" + text
        s.add(row)
        s.commit()
    url = f"/api/v1/kb/docs/{doc.id}/text"
    first = client.get(url, params={"limit": 100}).json()
    assert first["text"] == text[:100]
    assert first["nextOffset"] == 100
    assert first["totalChars"] == len(text)
    second = client.get(url, params={"offset": 100, "limit": 100}).json()
    assert second["text"] == text[100:200]
    last = client.get(url, params={"offset": len(text) - 5, "limit": 100}).json()
    assert last["text"] == text[-5:] and last["nextOffset"] is None
    assert client.get(url).json()["text"] == text
    assert client.get(url, params={"limit": 12001}).status_code == 422


def test_deleted_document_never_leaks_retained_index_snippets():
    doc = _add_doc('撤销残留源', '第1章\n撤销锚点KBD991仅属于即将删除的私有原文。\n')
    with Session(engine) as session:
        session.delete(session.get(KnowledgeDoc, doc.id))
        session.commit()
        # Deliberately retain the actual FTS/vector index, modeling a cleanup
        # outage or a late writer. No retrieval/model response is mocked.
        hits = kr.search_documents(session, '撤销锚点KBD991', limit=40)
        assert all(hit['docId'] != doc.id for hit in hits)


def test_owner_filter_never_delivers_foreign_index_snippets():
    doc = _add_doc('其他所有者', '第1章\n隔离锚点KBO442属于另一个作者。\n')
    with Session(engine) as session:
        row = session.get(KnowledgeDoc, doc.id)
        row.user_id = 'other-owner'
        session.add(row)
        session.commit()
        hits = kr.search_documents(session, '隔离锚点KBO442', owner_id=get_settings().demo_user_id)
        assert all(hit['docId'] != doc.id for hit in hits)


def test_index_guard_runs_in_write_transaction_and_rejects_revoked_source():
    from app.kb_work_scope import SourceFence,KbSourceRevoked
    from app.models import Job
    doc=_add_doc('受保护索引','第1章\n原始受保护片段。')
    with Session(engine) as session:
        source=session.get(KnowledgeDoc,doc.id)
        job=Job(type='kb.ingest',user_id=source.user_id,payload={'docId':source.id})
        session.add(job);session.commit()
        fence=SourceFence.capture(session,source,job)
        kr.index_document(doc.id,source.title,'第1章\n正确受保护更新。',guard=fence.guard)
        with Session(engine) as other:
            row=other.get(KnowledgeDoc,doc.id);row.user_id='revoked';other.add(row);other.commit()
        with pytest.raises(KbSourceRevoked):
            kr.index_document(doc.id,'迟到覆盖','第1章\n错误迟到片段。',guard=fence.guard)
        with engine.connect() as conn:
            raw=''.join(conn.exec_driver_sql('SELECT raw FROM kb_fts WHERE doc_id=?',(doc.id,)).scalars())
        assert '正确受保护更新' in raw and '错误迟到片段' not in raw


def test_absent_mixed_marker_never_matches_shared_bigrams_or_timestamp():
    _add_doc('owned marker', '重建锚点BULK887766：签收金额7319元。')
    with Session(engine) as s:
        assert kr.search_documents(s,'私有锚点FOREIGN887766',owner_id=get_settings().demo_user_id)==[]


def test_hybrid_never_adds_documents_without_lexical_evidence():
    wanted=_add_doc('precise source','唯一标识EXACT552277位于这里。')
    noise=_add_doc('unrelated source','完全不同的天气记录。')
    with Session(engine) as s:
        hits=kr.search_documents(s,'唯一标识EXACT552277',limit=40)
        assert {h['docId'] for h in hits}=={wanted.id}


def test_ascii_identifier_prefix_does_not_count_as_the_complete_identifier():
    _add_doc('prefix trap','PREFIXTOKEN443322LONGER')
    with Session(engine) as s:assert kr.search_documents(s,'PREFIXTOKEN443322')==[]


def test_full_phrase_snippet_anchors_at_exact_match_not_early_single_character():
    raw='退场说明。'+'无关背景。'*100+'退婚打脸完整命中。'
    snippet=kr._make_snippet(raw,'退婚打脸')
    assert '退婚打脸完整命中' in snippet


def test_owner_filter_applies_before_candidate_limit():
    query='独特召回OWNER4477'
    for i in range(15):
        d=_add_doc('foreign'+str(i),query)
        with Session(engine) as s:
            source=s.get(KnowledgeDoc,d.id);source.user_id='other';s.add(source);s.commit()
    wanted=_add_doc('owned',query)
    with Session(engine) as s:
        assert [x['docId'] for x in kr.search_documents(s,query,limit=1,owner_id=get_settings().demo_user_id)]==[wanted.id]


def test_unicode_evidence_and_title_only_hint():
    doc = _add_doc('ÜBERUNIQUE4433', '正文没有标题中的英文标识。')
    with Session(engine) as s:
        hits = kr.search_documents(s, 'überunique4433', owner_id=doc.user_id)
    assert [h['docId'] for h in hits] == [doc.id]
    assert hits[0]['matchEvidence']['bodyTerms'] == []
    assert hits[0]['readHint']['offset'] == 0
    assert 'query' not in hits[0]['readHint']


def test_prefix_candidates_cannot_starve_complete_identifier():
    for i in range(12):
        _add_doc(f'prefix candidate {i}', 'STARVETOKEN99551LONGER')
    doc = _add_doc('exact candidate', 'STARVETOKEN99551')
    with Session(engine) as s:
        hits = kr.search_documents(s, 'STARVETOKEN99551', limit=1, owner_id=doc.user_id)
    assert [h['docId'] for h in hits] == [doc.id]


def test_multi_term_hint_is_a_literal_body_anchor():
    doc = _add_doc('multi hint', '系统文独有提示。末世独有提示。')
    with Session(engine) as s:
        hits = kr.search_documents(s, '系统文独有提示 + 末世独有提示', owner_id=doc.user_id)
    hit = next(h for h in hits if h['docId'] == doc.id)
    assert hit['readHint']['query'] in ['系统文独有提示', '末世独有提示']
    assert hit['readHint']['query'] in hit['snippets'][0]['text']


def test_vector_ranks_admitted_candidates_before_limit():
    # A long relevant source has a lower hash score than an inadmissible prefix.
    _add_doc('vector prefix', 'VECTORANCHOR78221LONGER VECTORANCHOR78221LONGER')
    doc = _add_doc('vector exact', 'VECTORANCHOR78221 ' + '其他背景内容。' * 1000)
    with Session(engine) as s:
        hits = kr.search_documents(s, 'VECTORANCHOR78221', mode='vector', limit=1, owner_id=doc.user_id)
    assert [h['docId'] for h in hits] == [doc.id]


def test_long_literal_search_hint_fits_read_endpoint_query_limit():
    term = '长定位串' * 150
    doc = _add_doc('long literal hint', '前言。' + term + '。结尾')
    with Session(engine) as s:
        hits = kr.search_documents(s, term, owner_id=doc.user_id)
    hint = next(h for h in hits if h['docId'] == doc.id)['readHint']
    assert 0 < len(hint['query']) <= 500
    assert hint['query'] in term


def test_combined_hit_hint_keeps_matched_chapter_and_source_version():
    first, second = '系统文独有定位5566', '末世独有定位5566'
    text = '\r\n  第1章 前次提及\r\n' + first + '\r\n' + '背景。' * 1800 + '\r\n第2章 经过\r\n中间\r\n第3章 正确组合\r\n' + first + '。' + second + '。金额7319。'
    doc = _add_doc('combined chapter hint', text)
    with Session(engine) as s:
        hit = next(h for h in kr.search_documents(s, first + ' + ' + second, owner_id=doc.user_id) if h['docId'] == doc.id)
    hint = hit['readHint']
    assert hint['offset'] > text.index('第3章') - 2
    from app.kb_read_pages import kb_text_page
    page = kb_text_page(text, source='documents', identity=doc.id, offset=hint['offset'],
                        limit=300, query=hint['query'], expected_hash=hint['expectedHash'])
    assert second in page['text'] and '7319' in page['text']


@pytest.mark.parametrize('query', ['爽', 'CHAPTERTOKEN55661'])
def test_many_chapters_cannot_starve_other_matching_documents(query):
    many = _add_doc('many chapter candidate', ''.join(f'第{i}章 标题\n{query}\n' for i in range(1, 30)))
    other = _add_doc('other chapter candidate', query + '。' + '背景内容。' * 1000)
    owner = 'chapter-owner-' + new_id()
    with Session(engine) as s:
        for identity in [many.id, other.id]:
            row = s.get(KnowledgeDoc, identity); row.user_id = owner; s.add(row)
        s.commit()
        kr.index_document(many.id, many.title, ''.join(f'第{i}章 标题\n{query}\n' for i in range(1, 30)))
        kr.index_document(other.id, other.title, query + '。' + '背景内容。' * 1000)
        hits = kr.search_documents(s, query, limit=2, mode='keyword', owner_id=owner)
    assert other.id in [h['docId'] for h in hits]
    assert len(hits) == 2


def test_legacy_index_without_source_binding_requires_rebuild():
    doc = _add_doc('历史索引', 'LEGACYBIND8822仅旧索引正文。')
    with engine.begin() as conn:
        conn.exec_driver_sql('DELETE FROM kb_index_bindings WHERE doc_id=?', (doc.id,))
    with Session(engine) as session:
        assert kr.search_documents(session, 'LEGACYBIND8822') == []
    kr.index_document(doc.id, doc.title, 'LEGACYBIND8822仅旧索引正文。')
    with Session(engine) as session:
        assert kr.search_documents(session, 'LEGACYBIND8822')[0]['docId'] == doc.id


def test_invalid_source_candidates_cannot_starve_valid_documents():
    token = 'SOURCECAP6622'
    stale = [_add_doc('失效候选', token) for _ in range(26)]
    good = _add_doc('有效候选', token + '。' + '背景。' * 1000)
    with Session(engine) as session:
        for doc in stale:
            row = session.get(KnowledgeDoc, doc.id); row.hash = 'new-version'; session.add(row)
        session.commit()
        assert kr.search_documents(session, token, limit=1)[0]['docId'] == good.id


def test_binding_and_index_are_rolled_back_together():
    doc = _add_doc('原始版本', 'ATOMICBIND6622原文。')
    with engine.connect() as conn:
        before = conn.exec_driver_sql('SELECT * FROM kb_index_bindings WHERE doc_id=?', (doc.id,)).first()
    def reject(conn): raise RuntimeError('receipt rejected')
    with pytest.raises(RuntimeError, match='receipt rejected'):
        kr.index_document(doc.id, doc.title, '错误更新。', on_indexed=reject)
    with engine.connect() as conn:
        assert conn.exec_driver_sql('SELECT * FROM kb_index_bindings WHERE doc_id=?', (doc.id,)).first() == before
    with Session(engine) as session:
        assert kr.search_documents(session, 'ATOMICBIND6622')[0]['docId'] == doc.id


@pytest.mark.parametrize('changed', ['hash', 'uri', 'file'])
def test_source_revoked_between_candidate_query_and_result_serialization(tmp_path, monkeypatch, changed):
    text = 'FINALFENCE5522旧正文。'
    doc = _add_doc('并发来源撤销', text)
    path = tmp_path / 'race.txt'; path.write_text(text)
    with Session(engine) as other:
        row = other.get(KnowledgeDoc, doc.id); row.storage_uri = str(path)
        other.add(row); other.commit()
    kr.index_document(doc.id, doc.title, text)
    search = kr._fts_search
    def interleaved(*args, **kwargs):
        result = search(*args, **kwargs)
        with Session(engine) as other:
            row = other.get(KnowledgeDoc, doc.id)
            if changed == 'hash': row.hash = 'changed-after-query'
            elif changed == 'uri': row.storage_uri = 'inline:new source'
            else: path.write_text('文件在候选查询后已更改。')
            other.add(row); other.commit()
        return result
    monkeypatch.setattr(kr, '_fts_search', interleaved)
    with Session(engine) as session:
        stale = session.get(KnowledgeDoc, doc.id)
        assert stale.storage_uri == str(path)
        assert kr.search_documents(session, 'FINALFENCE5522') == []


def test_final_ingest_source_binding_accepts_pending_normalization(tmp_path):
    import hashlib
    text = 'NORMALBIND9922规范化后的有效正文。'
    doc = _add_doc('规范化入库', text)
    path = tmp_path / 'normalized.txt'; path.write_text(text)
    with Session(engine) as session:
        row = session.get(KnowledgeDoc, doc.id)
        row.storage_uri = str(path); row.hash = hashlib.sha256(text.encode()).hexdigest()
        kr.index_document(doc.id, doc.title, text, source_document=row)
        session.add(row); session.commit()
        assert kr.search_documents(session, 'NORMALBIND9922')[0]['docId'] == doc.id


def test_search_validates_file_signature_without_reading_source_bytes(tmp_path, monkeypatch):
    text = 'STATONLY9922正文。' * 500
    path = tmp_path / 'large.txt'; path.write_text(text)
    doc = _add_doc('有界版本核对', text)
    with Session(engine) as session:
        row = session.get(KnowledgeDoc, doc.id); row.storage_uri = str(path)
        session.add(row); session.commit()
    kr.index_document(doc.id, doc.title, text)
    def forbidden(*args, **kwargs): raise AssertionError('Search must not reopen source bytes')
    monkeypatch.setattr(Path, 'open', forbidden)
    with Session(engine) as session:
        assert kr.search_documents(session, 'STATONLY9922')[0]['docId'] == doc.id


def test_api_metadata_cannot_reintroduce_partial_identifier():
    doc = _add_doc('METADATAIDENTIFIER55661LONGER', '正文无匹配。')
    response = client.get('/api/v1/kb/search', params={'q': 'METADATAIDENTIFIER55661'})
    assert response.status_code == 200
    assert doc.id not in [d['id'] for d in response.json()['docs']]


def test_api_current_title_and_tags_still_match_complete_terms():
    doc = _add_doc('标题匹配55661', '普通正文。')
    with Session(engine) as s:
        row = s.get(KnowledgeDoc, doc.id)
        row.tags = ['标签匹配55661']; s.add(row); s.commit()
    response = client.get('/api/v1/kb/search', params={'q': '标题匹配55661 + 标签匹配55661'})
    assert response.status_code == 200
    assert doc.id in [d['id'] for d in response.json()['docs']]
