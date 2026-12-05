"""蒸馏 knowledge/ 灌入向量库（Milvus 或进程内回退）。

固定本地 hash 嵌入维度，避免 API embed 失败时退化成 dim=1。
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from pathlib import Path
from typing import Any
from embedding_space import embed_texts, collection_name, clip_utf8
from kb_retrieval import query_matches_fields
from knowledge_vector_cache import replace_rows, read_rows, read_state, activate_collection
from app.job_worker_lease import WorkerLeaseLost

logger = logging.getLogger("knowledge_vector")

REPO_ROOT = Path(__file__).resolve().parents[2]
from app.knowledge_paths import methodology_root
KNOWLEDGE_ROOT = methodology_root()
INDEX_PATH = KNOWLEDGE_ROOT / "00-meta" / "search-index.json"
LOCAL_DIM = 64
COLLECTION_NAME = "kb_knowledge"

_TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)
_MEMORY: list[dict[str, Any]] = []


def _corpus_id():
    return hashlib.sha256(str(KNOWLEDGE_ROOT.resolve()).encode()).hexdigest()


def local_embed(texts: list[str], dim: int = LOCAL_DIM) -> list[list[float]]:
    out: list[list[float]] = []
    for text in texts:
        vec = [0.0] * dim
        for tok in _TOKEN_RE.findall((text or "").lower()):
            h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
            vec[h % dim] += 1.0 + (h % 7) * 0.01
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        out.append([x / norm for x in vec])
    return out


def _use_milvus() -> bool:
    try:
        from pymilvus import connections
        from app.settings import get_settings

        s = get_settings()
        connections.connect(alias="default", uri=s.milvus_uri)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.info("Milvus unavailable for knowledge vectors: %s", exc)
        return False


def _load_articles() -> list[dict[str, Any]]:
    if not INDEX_PATH.is_file():
        raise FileNotFoundError('方法库索引未安装；请安装方法语料并生成00-meta/search-index.json，或配置KNOWLEDGE_ROOT')
    raw = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "articles" in raw:
        return list(raw["articles"])
    if isinstance(raw, list):
        return raw
    return []


def _article_text(article: dict[str, Any]) -> str:
    path = str(article.get("path") or "")
    body = ""
    if path:
        root=KNOWLEDGE_ROOT.resolve()
        fp=(root/path).resolve()
        if Path(path).is_absolute() or not fp.is_relative_to(root):
            raise ValueError('Knowledge source must stay inside the configured methodology root')
        if fp.exists():
            body = fp.read_text(encoding="utf-8")[:1800]
    parts = [
        str(article.get("title") or ""),
        str(article.get("summary") or ""),
        " ".join(str(t) for t in (article.get("tags") or [])),
        body,
    ]
    return "\n".join(p for p in parts if p).strip()


def _ensure_collection(dim: int, name=COLLECTION_NAME):
    from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, utility

    if utility.has_collection(name):
        return Collection(name)
    fields = [
        FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=96),
        FieldSchema(name="path", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="title", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="category", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=2000),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
    ]
    col = Collection(name, CollectionSchema(fields, description="distilled knowledge"))
    col.create_index(
        "embedding",
        {"index_type": "IVF_FLAT", "metric_type": "IP", "params": {"nlist": 128}},
    )
    return col


async def reindex_knowledge(*, limit: int | None = None) -> dict[str, Any]:
    global _MEMORY
    articles = _load_articles()
    if limit:
        articles = articles[:limit]
    texts = [_article_text(a) or str(a.get("title") or a.get("id") or "") for a in articles]
    batch=await embed_texts(texts)
    vectors=batch.vectors
    prefix=collection_name(COLLECTION_NAME,batch.space_id)
    receipt={'count':len(articles),'embedding':batch.receipt()}
    records=[{'id':str(article.get('id') or f'k_{i}'),'path':str(article.get('path') or ''),
              'title':str(article.get('title') or ''),'category':str(article.get('category') or ''),
              'text':texts[i],'embedding':vectors[i],'spaceId':batch.space_id}
             for i,article in enumerate(articles)]
    generation=replace_rows(records,batch.space_id,corpus_id=_corpus_id())
    name=prefix+"_r"+generation
    if _use_milvus():
        try:
            from pymilvus import utility

            col = _ensure_collection(batch.dimension,name)
            ids = [str(a.get("id") or f"k_{i}") for i, a in enumerate(articles)]
            paths = [str(a.get("path") or "") for a in articles]
            titles = [clip_utf8(a.get("title"),250) for a in articles]
            cats = [clip_utf8(a.get("category"),60) for a in articles]
            texts_trim = [clip_utf8(t,1900) for t in texts]
            col.insert([ids, paths, titles, cats, texts_trim, vectors])
            col.flush()
            if not activate_collection(batch.space_id,generation,name):
                from worker_handlers import JobCancelledError
                raise JobCancelledError('方法库已由后续重建接管，旧集合未激活')
            _MEMORY = []
            return {"ok":True,"backend":"milvus","collection":name,**receipt}
        except WorkerLeaseLost:
            raise
        except Exception as exc:  # noqa: BLE001
            from worker_handlers import JobCancelledError
            if isinstance(exc,JobCancelledError):raise
            logger.warning("milvus knowledge reindex failed: %s", exc)

    _MEMORY = [
        {
            "id": str(a.get("id") or f"k_{i}"),
            "path": str(a.get("path") or ""),
            "title": str(a.get("title") or ""),
            "category": str(a.get("category") or ""),
            "text": texts[i][:1900],
            "embedding": vectors[i],
            "spaceId":batch.space_id,
        }
        for i, a in enumerate(articles)
    ]
    return {"ok":True,"backend":"sqlite","collection":None,**receipt}


async def search_knowledge_vectors(query: str, limit: int = 8, category: str | None = None) -> dict:
    batch=await embed_texts([query])
    qvec=batch.vectors[0]
    state=read_state(batch.space_id,corpus_id=_corpus_id())
    info={**batch.receipt(),'indexState':('ready' if state['count'] else 'empty') if state else 'requires_reindex'}
    name=state['collection'] if state else None
    if name and _use_milvus():
        try:
            from pymilvus import Collection, utility

            if utility.has_collection(name):
                col = Collection(name)
                col.load()
                expr = 'category == '+json.dumps(category) if category else None
                res = col.search(
                    [qvec],
                    "embedding",
                    param={"metric_type": "IP", "params": {"nprobe": 10}},
                    limit=limit,
                    expr=expr,
                    output_fields=["path", "title", "category", "text"],
                )
                hits: list[dict[str, Any]] = []
                for result_batch in res:
                    for hit in result_batch:
                        if batch.mode=='local_hash' and not query_matches_fields(query,[hit.entity.get('text') or '',hit.entity.get('title') or '']):
                            continue
                        hits.append(
                            {
                                "id": hit.id,
                                "path": hit.entity.get("path"),
                                "title": hit.entity.get("title"),
                                "category": hit.entity.get("category"),
                                "summary": (hit.entity.get("text") or "")[:240],
                                "score": float(hit.distance),
                                "source": "semantic-embedding" if batch.mode=="remote" else "lexical-hash",
                                "embedding":batch.receipt(),
                            }
                        )
                if hits:return {"hits":hits,"embedding":{**info,'backend':'milvus'}}
        except Exception as exc:  # noqa: BLE001
            logger.info("milvus knowledge search failed: %s", exc)

    scored: list[dict[str, Any]] = []
    current={str(article.get('id') or f'k_{i}'):article for i,article in enumerate(_load_articles())}
    for row in read_rows(batch.space_id,corpus_id=_corpus_id()):
        article=current.get(row['id'])
        if article is None or str(article.get('path') or '')!=row['path']:
            continue
        if category and category not in str(row.get("category") or ""):
            continue
        emb = row["embedding"]
        if row.get("spaceId")!=batch.space_id or len(emb)!=batch.dimension:
            continue
        if batch.mode=='local_hash' and not query_matches_fields(query,[row['text']]):
            continue
        score = sum(a * b for a, b in zip(qvec, emb))
        scored.append(
            {
                "id": row["id"],
                "path": row["path"],
                "title": row["title"],
                "category": row["category"],
                "summary": row["text"][:240],
                "score": float(score),
                "source": "semantic-embedding-sqlite" if batch.mode=="remote" else "lexical-hash-sqlite",
                "embedding":batch.receipt(),
            }
        )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return {"hits":scored[:limit],"embedding":{**info,'backend':'sqlite'}}
