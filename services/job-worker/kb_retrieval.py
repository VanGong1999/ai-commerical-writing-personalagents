"""持久化知识库检索层：中文 bigram 全文检索 + 文档级特征向量 + RRF 混合重排。

设计要点（对齐 docs/prd/02-knowledge-base-prd.md 第 7 节「检索栈」）：
- 关键词：SQLite FTS5（`unicode61`）+ 自写 CJK bigram 分词，写入侧与查询侧共用同一套
  分词器，避免词表漂移；ASCII/Latin 单词整体保留（不做 bigram）。
- 重排：文档级 256 维 feature-hash 向量（bigram + 单字 bag）只重排已具备原文或标题
  证据的候选；它不是语义 embedding，不能独立扩展召回。
- 融合：Reciprocal Rank Fusion（RRF，k=60），关键词通道权重高于向量通道（精确优先）。
- 单字查询 / 零命中兜底：同一 Unicode 忽略大小写匹配器核对原文与当前标题；
  ASCII 标识要求词边界。所有者和完整词证据均在候选截断前过滤。

本模块只依赖 `app.db.engine`（与 api / job-worker 共享同一 SQLite），不依赖任何
外部服务，故在无 Redis / MinIO / Milvus 时也可独立工作。
"""

from __future__ import annotations

from bisect import bisect_left
import hashlib
import json
import logging
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable
from kb_index_authority import DDL as _BINDING_DDL, bind_index, validity_checker

logger = logging.getLogger("kb_retrieval")

# ---------------------------------------------------------------------------
# 常量与正则
# ---------------------------------------------------------------------------

_CJK = re.compile(r"[\u4e00-\u9fff]+")
_WORD = re.compile(r"[A-Za-z0-9]+")
_RUN = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9]+")
_QUERY_SEP = re.compile(r"[\s,，、;；+]+")

FTS_TABLE = "kb_fts"
DOC_VECTOR_TABLE = "kb_doc_vector"
VECTOR_DIM = 256
RRF_K = 60.0
# 精确关键词通道权重大于语义向量通道（避免噪声向量稀释精确命中）
KEYWORD_WEIGHT = 2.0
VECTOR_WEIGHT = 1.0

# 章节 / 分集 / 卷首等结构边界（用于按结构切片，产出 locator）
_CHAPTER_HEAD = re.compile(
    r"^\s*(?:"
    r"第\s*[0-9一二三四五六七八九十百千万零〇两]+\s*[章回节集卷话部篇]"
    r"|Chapter\s+\d+"
    r"|楔子|序[章言]|番外(?:篇)?|尾声|终章|后记"
    r")[^\n]{0,60}$",
    re.MULTILINE,
)

_ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk", "utf-16", "big5")


# ---------------------------------------------------------------------------
# 文本读取（编码容错）
# ---------------------------------------------------------------------------


def read_text_robust(path: str | Path) -> str:
    """按编码探测读取 txt（兼容 GBK/GB18030/UTF-16），docx 走 python-docx。

    晋江 / 绿江导出 txt 多为 GBK 编码，历史代码用 utf-8 直读会乱码或抛错，此处统一兜底。
    """
    p = Path(path)
    if p.suffix.lower() == ".docx":
        from docx import Document

        return "\n".join(x.text for x in Document(str(p)).paragraphs if x.text.strip())
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return "\n".join((page.extract_text() or "") for page in PdfReader(str(p)).pages).strip()
    data = p.read_bytes()
    # BOM 处理
    if data[:3] == b"\xef\xbb\xbf":
        data = data[3:]
    elif data[:2] == b"\xff\xfe":
        return data.decode("utf-16")
    elif data[:2] == b"\xfe\xff":
        return data.decode("utf-16-be", errors="ignore")
    for enc in _ENCODINGS:
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="ignore")


# ---------------------------------------------------------------------------
# CJK bigram 分词（写入 / 查询共用）
# ---------------------------------------------------------------------------


def _runs(text: str) -> Iterable[str]:
    return (m.group(0) for m in _RUN.finditer((text or "").lower()))


def index_tokens(text: str) -> str:
    """写入侧：中文切成 bigram，ASCII/Latin 单词整体保留，空格连接供 FTS5 分词。"""
    toks: list[str] = []
    for seg in _runs(text):
        if _CJK.fullmatch(seg):
            toks.extend(seg[i : i + 2] for i in range(len(seg) - 1))
        else:
            toks.append(seg)
    return " ".join(toks)


def query_tokens(term: str) -> list[str]:
    """查询侧：中文长度≥2 切成 bigram，单字保留；ASCII 单词整体保留。"""
    toks: list[str] = []
    for seg in _runs(term):
        if _CJK.fullmatch(seg):
            if len(seg) == 1:
                toks.append(seg)
            else:
                toks.extend(seg[i : i + 2] for i in range(len(seg) - 1))
        else:
            toks.append(seg)
    return toks


def split_query_terms(query: str) -> list[str]:
    return [t for t in _QUERY_SEP.split(query or "") if t.strip()]


# ---------------------------------------------------------------------------
# 结构切片（章节 / 分集 / 固定窗口）
# ---------------------------------------------------------------------------


def _segment_spans(source: str, *, min_chapters: int = 3, chunk_size: int = 1500, overlap: int = 120):
    """Return normalized slices with exact offsets in the unmodified source."""
    normalized = re.sub(r"\r\n?", "\n", source or "")
    leading = len(normalized) - len(normalized.lstrip())
    text = normalized.strip()
    # CRLF loses one code point; a bare CR only changes its value.
    removed = [match.start() - i for i, match in enumerate(re.finditer(r"\r\n", source or ""))]

    def segment(locator, start, end, trim=False):
        body = text[start:end]
        if trim:
            start += len(body) - len(body.lstrip())
            body = body.strip()
        normalized_start = leading + start
        return locator, body, normalized_start + bisect_left(removed, normalized_start)

    if not text:
        return [("", "", 0)]
    heads = list(_CHAPTER_HEAD.finditer(text))
    if len(heads) >= min_chapters:
        result = []
        if heads[0].start() > 0 and text[:heads[0].start()].strip():
            result.append(segment("卷首/简介", 0, heads[0].start(), True))
        for i, head in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            result.append(segment(head.group(0).strip()[:60], head.start(), end, True))
        return result
    step = max(1, chunk_size - overlap)
    return [segment("", i, i + chunk_size) for i in range(0, len(text), step)]


def segment_text(text: str, **kwargs) -> list[tuple[str, str]]:
    """按章节/分集头切分；结构过少时退化为固定窗口。"""
    return [(locator, body) for locator, body, _ in _segment_spans(text, **kwargs)]


# ---------------------------------------------------------------------------
# 文档级特征向量（feature hash）
# ---------------------------------------------------------------------------


def feature_vector(text: str, dim: int = VECTOR_DIM) -> list[float]:
    """bag-of-bigram/word 特征哈希向量（带符号），L2 归一化。"""
    vec = [0.0] * dim
    for seg in _runs(text):
        if _CJK.fullmatch(seg):
            toks: Iterable[str] = (seg[i : i + 2] for i in range(len(seg) - 1))
            # 单字也计入，增强短文本 / 题材词汇信号
            toks = list(toks) + list(seg)
        else:
            toks = [seg]
        for tok in toks:
            h = int(hashlib.md5(tok.encode("utf-8")).hexdigest()[:16], 16)
            bucket = h % dim
            sign = 1.0 if (h >> 8) & 1 else -1.0
            vec[bucket] += sign
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _sample_text(text: str, max_chars: int = 120_000) -> str:
    text = text or ""
    if len(text) <= max_chars:
        return text
    third = max_chars // 3
    mid = len(text) // 2
    return text[:third] + text[mid - third // 2 : mid + third // 2] + text[-third:]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(n))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return dot / (na * nb)


# ---------------------------------------------------------------------------
# 持久化索引（FTS5 + 文档向量表）
# ---------------------------------------------------------------------------

_FTS_DDL = (
    f"CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} USING fts5("
    "title, body, doc_id UNINDEXED, locator UNINDEXED, raw UNINDEXED, "
    "tokenize='unicode61 remove_diacritics 2')"
)
_VEC_DDL = (
    f"CREATE TABLE IF NOT EXISTS {DOC_VECTOR_TABLE} ("
    "doc_id TEXT PRIMARY KEY, vector TEXT NOT NULL)"
)

_POSITION_DDL = """CREATE TABLE IF NOT EXISTS kb_segment_positions (
    fts_rowid INTEGER PRIMARY KEY, doc_id TEXT NOT NULL,
    source_offset INTEGER NOT NULL, source_hash TEXT NOT NULL)"""


def ensure_index() -> None:
    from app.db import engine

    with engine.begin() as conn:
        conn.exec_driver_sql(_FTS_DDL)
        conn.exec_driver_sql(_VEC_DDL)
        conn.exec_driver_sql(_POSITION_DDL)
        conn.exec_driver_sql(_BINDING_DDL)


def index_document(doc_id: str, title: str, text: str, *, guard=None, on_indexed=None, source_document=None, file_snapshot=None) -> dict[str, Any]:
    """索引一篇文档：删除旧索引 → 写入 FTS 切片 → 写入文档向量。幂等。"""
    from app.db import engine

    segs = _segment_spans(text)
    source_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    idx_title = index_tokens(title)
    with engine.begin() as conn:
        if guard is not None:
            guard(conn, write=True)
        conn.exec_driver_sql(_FTS_DDL)
        conn.exec_driver_sql(_VEC_DDL)
        conn.exec_driver_sql(_POSITION_DDL)
        bind_index(conn, doc_id, source_document=source_document, file_snapshot=file_snapshot)
        conn.exec_driver_sql(f"DELETE FROM {FTS_TABLE} WHERE doc_id = ?", (doc_id,))
        conn.exec_driver_sql("DELETE FROM kb_segment_positions WHERE doc_id = ?", (doc_id,))

        for locator, body, source_offset in segs:
            inserted = conn.exec_driver_sql(
                f"INSERT INTO {FTS_TABLE} (title, body, doc_id, locator, raw) VALUES (?,?,?,?,?)",
                (idx_title, index_tokens(body), doc_id, locator, body),
            )
            conn.exec_driver_sql("INSERT INTO kb_segment_positions VALUES (?,?,?,?)",
                                 (inserted.lastrowid, doc_id, source_offset, source_hash))
        vec = feature_vector(_sample_text(text))
        conn.exec_driver_sql(
            f"INSERT OR REPLACE INTO {DOC_VECTOR_TABLE} (doc_id, vector) VALUES (?,?)",
            (doc_id, json.dumps(vec)),
        )
        if on_indexed is not None:
            on_indexed(conn)
    return {"docId": doc_id, "segments": len(segs), "backend": "sqlite-fts5"}


def delete_document_index(doc_id: str) -> None:
    from app.db import engine

    ensure_index()
    with engine.begin() as conn:
        conn.exec_driver_sql(f"DELETE FROM {FTS_TABLE} WHERE doc_id = ?", (doc_id,))
        conn.exec_driver_sql(f"DELETE FROM {DOC_VECTOR_TABLE} WHERE doc_id = ?", (doc_id,))
        conn.exec_driver_sql("DELETE FROM kb_segment_positions WHERE doc_id = ?", (doc_id,))
        conn.exec_driver_sql("DELETE FROM kb_index_bindings WHERE doc_id = ?", (doc_id,))


# ---------------------------------------------------------------------------
# 检索
# ---------------------------------------------------------------------------


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_match(terms: list[str]) -> str | None:
    """构建 FTS5 MATCH 表达式：词内与词间均 AND；中文单字走原文匹配兜底。"""
    clauses: list[str] = []
    for t in terms:
        multi = [tok for tok in query_tokens(t) if (len(tok) > 1 or _WORD.fullmatch(tok)) and '"' not in tok]
        if not multi:
            continue
        clauses.append("(" + " AND ".join(f'"{tok}"' for tok in multi) + ")")
    return " AND ".join(clauses) if clauses else None


@lru_cache(maxsize=256)
def _term_pattern(term: str):
    left = r'(?<![A-Za-z0-9_])' if re.match(r'[A-Za-z0-9_]', term[:1]) else ''
    right = r'(?![A-Za-z0-9_])' if re.match(r'[A-Za-z0-9_]', term[-1:]) else ''
    return re.compile(left + re.escape(term) + right, re.IGNORECASE)


def _term_present(term: str, text: str) -> bool:
    return _term_pattern(term).search(text or '') is not None


def query_matches_fields(query: str, fields: Iterable[str]) -> bool:
    values = list(fields)
    return all(any(_term_present(term, value) for value in values) for term in split_query_terms(query))


def _fts_search(query: str, limit: int, owner_id: str | None = None) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    """Require literal evidence, filtering live ownership before candidate limits."""
    from app.db import engine
    terms = list(dict.fromkeys(t.strip() for t in split_query_terms(query)))
    if not terms:
        return [], {}
    clauses = ['(kb_evidence_term(?, kb_fts.raw) OR kb_evidence_term(?, d.title))' for _ in terms]
    clauses.append('kb_source_valid(b.owner,b.uri_hash,b.source_hash,b.file_json,d.user_id,d.storage_uri,d.hash)')
    parameters = [value for term in terms for value in (term, term)]
    if owner_id is not None:
        clauses.append('d.user_id = ?')
        parameters.append(owner_id)
    evidence = ' AND '.join(clauses)
    base = (f'FROM {FTS_TABLE} JOIN knowledgedoc d ON d.id = {FTS_TABLE}.doc_id '
            'JOIN kb_index_bindings b ON b.doc_id = d.id '
            f'LEFT JOIN kb_segment_positions p ON p.fts_rowid = {FTS_TABLE}.rowid ')
    match = _build_match(terms)
    source_valid = validity_checker()

    def fetch(match_expression):
        rank = f'bm25({FTS_TABLE})' if match_expression else '0.0'
        where = f'{FTS_TABLE} MATCH ? AND ' if match_expression else ''
        # Materialize bm25 while the FTS cursor is active, then cap slices per
        # document before the global limit so one long book cannot fill the page.
        sql = (f'WITH ranked AS MATERIALIZED (SELECT {FTS_TABLE}.doc_id, locator, raw, '
               f'{rank} AS r, d.title, p.source_offset, p.source_hash, '
               'b.owner AS binding_owner,b.uri_hash,b.source_hash AS binding_hash,b.file_json ' + base
               + f'WHERE {where}{evidence}), '
               'numbered AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY doc_id ORDER BY r) AS n FROM ranked) '
               'SELECT doc_id, locator, raw, r, title, source_offset, source_hash, '
               'binding_owner,uri_hash,binding_hash,file_json FROM numbered '
               'WHERE n <= 3 ORDER BY r LIMIT ?')
        args = ((match_expression,) if match_expression else ()) + tuple(parameters) + (limit * 24,)
        with engine.connect() as conn:
            conn.connection.driver_connection.create_function('kb_evidence_term', 2, _term_present, deterministic=True)
            conn.connection.driver_connection.create_function('kb_source_valid', 7, source_valid)
            return conn.exec_driver_sql(sql, args).fetchall()

    rows = []
    if match:
        try:
            rows = fetch(match)
        except Exception as exc:
            logger.warning('fts unavailable; checking literal source evidence: %s', type(exc).__name__)
    if not rows:
        rows = fetch(None)
    by_doc = {}
    for doc_id, locator, raw, rank, title, source_offset, source_hash, binding_owner, uri_hash, binding_hash, file_json in rows:
        if not all(_term_present(term, raw) or _term_present(term, title) for term in terms):
            continue
        hits = by_doc.setdefault(doc_id, [])
        if len(hits) < 3:
            hits.append({'docId':doc_id,'locator':locator,'raw':raw or '', 'rank':rank,
                         'bodyTerms':[term for term in terms if _term_present(term, raw)],
                         'titleTerms':[term for term in terms if _term_present(term, title)],
                         'sourceOffset':source_offset, 'sourceHash':source_hash,
                         'sourceBinding':(binding_owner, uri_hash, binding_hash, file_json)})
    return list(by_doc), by_doc


def _vector_search(query: str, limit: int, candidate_ids: list[str] | None = None) -> list[str]:
    from app.db import engine

    if candidate_ids == []:
        return []
    qvec = feature_vector(query)
    scored: list[tuple[str, float]] = []
    try:
        with engine.connect() as conn:
            where = " WHERE doc_id IN (" + ",".join("?" for _ in candidate_ids) + ")" if candidate_ids is not None else ""
            rows = conn.exec_driver_sql(
                f"SELECT doc_id, vector FROM {DOC_VECTOR_TABLE}" + where, tuple(candidate_ids or [])
            ).fetchall()
    except Exception as exc:  # noqa: BLE001
        logger.warning("vector search skipped: %s", exc)
        return []
    for doc_id, vec_json in rows:
        try:
            vec = json.loads(vec_json)
        except (TypeError, ValueError):
            continue
        scored.append((doc_id, _cosine(qvec, vec)))
    scored.sort(key=lambda x: -x[1])
    return [doc_id for doc_id, _ in scored[:limit]]


def _rrf(keyword_ranked: list[str], vector_ranked: list[str], k: float = RRF_K) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for rank, doc_id in enumerate(keyword_ranked):
        scores[doc_id] = scores.get(doc_id, 0.0) + KEYWORD_WEIGHT / (k + rank)
    for rank, doc_id in enumerate(vector_ranked):
        scores[doc_id] = scores.get(doc_id, 0.0) + VECTOR_WEIGHT / (k + rank)
    return sorted(scores.items(), key=lambda x: -x[1])


def _make_snippet(raw: str, query: str, radius: int = 80) -> str:
    raw = (raw or "").strip()
    if not raw:
        return ""
    matches = [match for term in split_query_terms(query) if (match := _term_pattern(term).search(raw))]
    best = min((match.start() for match in matches), default=-1)
    matched_end = max((match.end() for match in matches if match.start() == best), default=best+2)
    if best == -1:
        return raw[: radius * 2]
    start = max(0, best - radius)
    end = min(len(raw), matched_end + radius)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(raw) else ""
    return prefix + raw[start:end].replace("\n", " ").strip() + suffix


def _snippets_for_doc(doc_id: str, query: str, fts_by_doc: dict[str, list[dict[str, Any]]], max_snippets: int = 3) -> list[dict[str, str]]:
    hits = fts_by_doc.get(doc_id) or []
    out: list[dict[str, str]] = []
    for h in hits[:max_snippets]:
        out.append({"locator": h.get("locator") or "", "text": _make_snippet(h.get("raw") or "", query)})
    return out


def search_documents(
    session: Any,
    query: str,
    *,
    limit: int = 8,
    mode: str = "hybrid",
    max_snippets: int = 3,
    owner_id: str | None = None,
) -> list[dict[str, Any]]:
    """混合检索入口：返回按 RRF 得分排序的文档命中，含片段与 locator。

    mode: keyword | vector | hybrid
    """
    from sqlmodel import select

    from app.models import KnowledgeDoc

    query = (query or "").strip()
    if not query:
        return []

    ensure_index()
    mode_l = (mode or "hybrid").lower()
    kw_ranked, fts_by_doc = _fts_search(query, limit, owner_id)
    vec_ranked = _vector_search(query, limit, kw_ranked) if mode_l in {"vector", "hybrid"} else []

    if mode_l == "keyword":
        fused = [(doc_id, 0.0) for doc_id in kw_ranked]
    elif mode_l == "vector":
        fused = [(doc_id, 0.0) for doc_id in vec_ranked if doc_id in fts_by_doc]
    else:
        # 混合模式：关键词通道无命中时不再单独采纳 feature-hash 向量
        # （无真实 embedding 时向量即 bigram 哈希，关键词已覆盖其信号，避免碰撞噪声）。
        if not kw_ranked:
            fused = []
        else:
            fused = _rrf(kw_ranked, [doc_id for doc_id in vec_ranked if doc_id in fts_by_doc])

    top = fused[:limit]
    if not top:
        return []

    ids = [doc_id for doc_id, _ in top]
    docs = {d.id: d for d in session.exec(select(KnowledgeDoc).where(KnowledgeDoc.id.in_(ids))
                                        .execution_options(populate_existing=True)).all()}
    still_valid = validity_checker()

    out: list[dict[str, Any]] = []
    for doc_id, score in top:
        d = docs.get(doc_id)
        if d is None or (owner_id is not None and d.user_id != owner_id):
            continue
        evidence = fts_by_doc.get(doc_id) or []
        if not evidence or not all(still_valid(*hit['sourceBinding'], d.user_id, d.storage_uri, d.hash)
                                   for hit in evidence):
            continue
        body_terms = list(dict.fromkeys(term for hit in evidence for term in hit.get('bodyTerms', [])))
        title_terms = list(dict.fromkeys(term for hit in evidence for term in hit.get('titleTerms', [])))
        read_hint = {'docId':doc_id, 'sourceScope':'documents', 'limit':2400}
        if body_terms:
            # The read endpoint accepts at most 500 Unicode code points. A literal
            # prefix still locates real body evidence without inventing an offset.
            first_hit = next(hit for hit in evidence if hit.get('bodyTerms'))
            read_hint['query'] = max(first_hit['bodyTerms'], key=len)[:500]
            if first_hit.get('sourceOffset') is not None and first_hit.get('sourceHash'):
                read_hint.update(offset=first_hit['sourceOffset'], expectedHash=first_hit['sourceHash'])
        else:read_hint['offset'] = 0
        sources: list[str] = []
        if doc_id in kw_ranked:
            sources.append("fts")
        if doc_id in vec_ranked:
            sources.append("vector")
        out.append(
            {
                "docId": doc_id,
                "title": d.title if d else doc_id,
                "author": (d.author or "") if d else "",
                "docType": (d.doc_type or "") if d else "",
                "tags": list(d.tags or []) if d else [],
                "score": round(score, 5),
                "snippets": _snippets_for_doc(doc_id, query, fts_by_doc, max_snippets),
                "matchedTerms": split_query_terms(query),
                "sources": sources,
                "matchEvidence": {"bodyTerms":body_terms,"titleTerms":title_terms},
                "readHint": read_hint,
            }
        )
    return out
