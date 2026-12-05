from __future__ import annotations

import logging
import json
from typing import Any

from app.llm_service import get_gateway
from app.settings import get_settings
from embedding_space import embed_texts, collection_name, clip_utf8
from kb_retrieval import query_matches_fields
from upload_vector_authority import snapshot, admitted
from app.job_worker_lease import WorkerLeaseLost
from app.kb_work_scope import KbSourceRevoked

logger = logging.getLogger("vector_store")

_COLLECTION = None
_MEMORY: dict[str, list[dict[str, Any]]] = {}


def _use_milvus() -> bool:
    try:
        from pymilvus import connections

        s = get_settings()
        connections.connect(alias="default", uri=s.milvus_uri)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.info("Milvus unavailable, using memory vectors: %s", exc)
        return False


def _local_embed(texts: list[str], dim: int = 64) -> list[list[float]]:
    """确定性本地嵌入，禁止 dim=1 退化向量。"""
    import hashlib
    import math
    import re

    tok_re = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)
    out: list[list[float]] = []
    for text in texts:
        vec = [0.0] * dim
        for tok in tok_re.findall((text or "").lower()):
            h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
            vec[h % dim] += 1.0
        n = math.sqrt(sum(x * x for x in vec)) or 1.0
        out.append([x / n for x in vec])
    return out


async def upsert_chunks(doc_id: str, chunks: list[str], *, guard=None, content_hash=None) -> dict:
    if not chunks:
        return {"count":0,"backend":"none"}
    source=snapshot(doc_id)
    version=content_hash or source.source_hash
    if not version:raise WorkerLeaseLost('Uploaded source has no content version; ingest first')
    def check():
        if guard:guard()
        source.check()
    batch = await embed_texts(chunks,guard=check)
    check()
    vectors = batch.vectors
    receipt = {'count':len(chunks),'embedding':batch.receipt()}

    if _use_milvus():
        try:
            from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, utility

            s = get_settings()
            name = collection_name(s.milvus_collection+"_source_v2",batch.space_id)
            dim = len(vectors[0]) if vectors and vectors[0] else 8
            if not utility.has_collection(name):
                fields = [
                    FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=128),
                    FieldSchema(name="doc_id", dtype=DataType.VARCHAR, max_length=64),
                    FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=2000),
                    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dim),
                    FieldSchema(name="user_id", dtype=DataType.VARCHAR, max_length=96),
                    FieldSchema(name="content_hash", dtype=DataType.VARCHAR, max_length=64),
                ]
                schema = CollectionSchema(fields, description="kb chunks")
                col = Collection(name, schema)
                col.create_index(
                    "embedding",
                    {"index_type": "IVF_FLAT", "metric_type": "L2", "params": {"nlist": 128}},
                )
            else:
                col = Collection(name)
            import hashlib
            prefix=doc_id+'_'+hashlib.sha256(source.owner.encode()).hexdigest()[:6]+'_'+version[:12]
            ids = [f"{prefix}_{i}" for i in range(len(chunks))]
            check()
            col.upsert([ids, [doc_id] * len(chunks), [clip_utf8(c,1900) for c in chunks], vectors,
                        [source.owner]*len(chunks),[version]*len(chunks)])
            col.flush()
            check()
            _MEMORY.pop(doc_id,None)
            return {**receipt,'backend':'milvus'}
        except (WorkerLeaseLost,KbSourceRevoked):
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("milvus upsert failed: %s", exc)

    check()
    _MEMORY[doc_id] = [
        {"id": f"{doc_id}_{i}", "text": chunks[i], "embedding": vectors[i], "spaceId":batch.space_id, "user_id":source.owner,"content_hash":version}
        for i in range(len(chunks))
    ]
    return {**receipt,'backend':'memory'}


def delete_chunks(doc_id: str) -> None:
    """按 doc_id 清理向量：Milvus 删除 + 内存回退删除。失败不抛出，仅记日志。"""
    try:
        from pymilvus import Collection, utility

        s = get_settings()
        for name in utility.list_collections(timeout=10):
            if name==s.milvus_collection or name.startswith(s.milvus_collection+'__'):
                col=Collection(name)
                col.delete('doc_id == '+json.dumps(doc_id))
                col.flush()
    except Exception as exc:  # noqa: BLE001
        logger.info("milvus delete skipped: %s", exc)
    _MEMORY.pop(doc_id, None)


async def search_chunks(query: str, limit: int = 8, *, owner_id=None) -> list[dict[str, Any]]:
    owner_id=owner_id or get_settings().demo_user_id
    batch=await embed_texts([query])
    qvec=batch.vectors[0]
    if _use_milvus():
        try:
            from pymilvus import Collection

            s = get_settings()
            col = Collection(collection_name(s.milvus_collection+"_source_v2",batch.space_id))
            col.load()
            res = col.search(
                [qvec],
                "embedding",
                param={"metric_type": "L2", "params": {"nprobe": 10}},
                limit=min(160,limit*4),expr='user_id == '+json.dumps(owner_id),
                output_fields=["doc_id", "text","user_id","content_hash"],
            )
            hits: list[dict[str, Any]] = []
            for result_batch in res:
                for hit in result_batch:
                    if batch.mode=='local_hash' and not query_matches_fields(query,[hit.entity.get('text') or '']):
                        continue
                    hits.append(
                        {
                            "id": hit.id,
                            "docId": hit.entity.get("doc_id"),
                            "text": hit.entity.get("text"),
                            "score": float(hit.distance),
                            "embedding":batch.receipt(),
                            "_owner":hit.entity.get('user_id'),"contentHash":hit.entity.get('content_hash'),
                        }
                    )
            allowed=admitted(hits,owner_id)
            if allowed:
                return [{key:value for key,value in hit.items() if key!='_owner'} for hit in allowed[:limit]]
        except Exception as exc:  # noqa: BLE001
            logger.info("milvus search failed: %s", exc)

    # memory cosine/L2 fallback
    scored: list[dict[str, Any]] = []
    for doc_id, rows in _MEMORY.items():
        for row in rows:
            emb = row["embedding"]
            if row.get("spaceId")!=batch.space_id or len(emb)!=batch.dimension:
                continue
            if batch.mode=='local_hash' and not query_matches_fields(query,[row['text']]):
                continue
            dist = sum((a - b) ** 2 for a, b in zip(qvec, emb)) if emb else 999
            scored.append(
                {"id": row["id"], "docId": doc_id, "text": row["text"], "score": float(dist), "embedding":batch.receipt(),"_owner":row.get('user_id'),"contentHash":row.get('content_hash')}
            )
    scored.sort(key=lambda x: x["score"])
    return [{key:value for key,value in hit.items() if key!='_owner'} for hit in admitted(scored,owner_id)[:limit]]
