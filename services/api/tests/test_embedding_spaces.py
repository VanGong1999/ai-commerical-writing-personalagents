"""Offline vector-space compatibility regressions; no provider acceptance is mocked."""
import asyncio
from types import SimpleNamespace
import pytest
from app import llm_service
from llm_gateway import GatewaySettings
import vector_store as uploaded
import knowledge_vector as library


@pytest.fixture
def gateway(monkeypatch,tmp_path):
    from app import db
    from sqlmodel import create_engine
    engine=create_engine("sqlite:///"+str(tmp_path/"vectors.db"))
    monkeypatch.setattr(db,"engine",engine)
    from sqlmodel import SQLModel,Session
    from app.models import KnowledgeDoc
    from app.settings import get_settings
    import hashlib
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(KnowledgeDoc(id='doc',title='indexed',doc_type='notes',user_id=get_settings().demo_user_id,
            storage_uri='inline:indexed source',hash=hashlib.sha256(b'indexed source').hexdigest()))
        session.commit()
    calls=[]
    value=SimpleNamespace(settings=GatewaySettings(embedding_base_url='https://embed.example/v1',embedding_api_key='separate',embedding_model='embed-a'),fail=False)
    async def embed(texts):
        calls.append(list(texts))
        if value.fail:raise ValueError('upstream fault injection')
        return [[.5]*8 for _ in texts]
    value.embed=embed;value.calls=calls
    monkeypatch.setattr(llm_service,'get_gateway',lambda:value)
    monkeypatch.setattr(uploaded,'get_gateway',lambda:value)
    monkeypatch.setattr(uploaded,'_use_milvus',lambda:False)
    monkeypatch.setattr(library,'_use_milvus',lambda:False)
    uploaded._MEMORY.clear();library._MEMORY.clear()
    yield value
    uploaded._MEMORY.clear();library._MEMORY.clear()
    engine.dispose()


def test_remote_index_never_matches_local_fallback_query(gateway):
    asyncio.run(uploaded.upsert_chunks('doc',['indexed source']))
    gateway.fail=True
    assert asyncio.run(uploaded.search_chunks('query'))==[]


def test_same_dimension_different_model_is_not_the_same_space(gateway):
    asyncio.run(uploaded.upsert_chunks('doc',['indexed source']))
    gateway.settings.embedding_model='embed-b'
    assert asyncio.run(uploaded.search_chunks('query'))==[]


def test_uploaded_receipt_identifies_real_mode_and_query_uses_same_space(gateway):
    receipt=asyncio.run(uploaded.upsert_chunks('doc',['indexed source']))
    assert receipt['embedding']['mode']=='remote'
    hits=asyncio.run(uploaded.search_chunks('query'))
    assert hits[0]['embedding']['spaceId']==receipt['embedding']['spaceId']
    assert hits[0]['embedding']['dimension']==8


def test_disabled_embedding_never_calls_chat_gateway(gateway):
    gateway.settings.embedding_base_url=''
    receipt=asyncio.run(uploaded.upsert_chunks('doc',['source']))
    assert not gateway.calls
    assert receipt['embedding']['mode']=='local_hash'
    assert receipt['embedding']['semantic'] is False


def test_methodology_queries_use_index_model_without_arbitrary_folding(gateway,monkeypatch):
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    receipt=asyncio.run(library.reindex_knowledge())
    result=asyncio.run(library.search_knowledge_vectors('query'))
    assert gateway.calls==[['indexed'],['query']]
    assert receipt['embedding']['dimension']==8
    assert result['hits'][0]['embedding']['spaceId']==receipt['embedding']['spaceId']


def test_methodology_model_change_cannot_compare_old_vectors(gateway,monkeypatch):
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    asyncio.run(library.reindex_knowledge())
    gateway.settings.embedding_model='embed-b'
    result=asyncio.run(library.search_knowledge_vectors('query'))
    assert result['hits']==[]


def test_local_hash_collision_is_not_source_evidence(gateway):
    import hashlib
    gateway.settings.embedding_base_url=''
    buckets={}
    for index in range(500):
        term='collisionterm'+str(index);bucket=int(hashlib.md5(term.encode()).hexdigest(),16)%64
        if bucket in buckets:
            first,second=buckets[bucket],term;break
        buckets[bucket]=term
    asyncio.run(uploaded.upsert_chunks('doc',[first]))
    assert asyncio.run(uploaded.search_chunks(second))==[]


def test_methodology_index_survives_process_memory_loss(gateway,monkeypatch):
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    asyncio.run(library.reindex_knowledge())
    library._MEMORY.clear()
    assert asyncio.run(library.search_knowledge_vectors('query'))['hits'][0]['id']=='article'


def test_cancelled_library_rebuild_cannot_replace_shared_cache(gateway):
    from sqlmodel import SQLModel,Session
    from app import db
    from app.models import Job
    from app.job_worker_lease import claim,guarded_session,WorkerLeaseLost
    from knowledge_vector_cache import replace_rows,read_rows
    SQLModel.metadata.create_all(db.engine)
    row={'id':'kept','spaceId':'old','text':'kept'}
    replace_rows([row],'old')
    with Session(db.engine) as session:
        job=Job(type='knowledge.reindex',user_id='test');session.add(job);session.commit()
        scope=claim(session,job.id)
        job=session.get(Job,job.id);job.status='cancelled';session.add(job);session.commit()
        with guarded_session(session,scope),pytest.raises(WorkerLeaseLost):replace_rows([], 'new')
    assert list(read_rows('old'))==[row]


def test_methodology_index_rejects_paths_outside_knowledge_root(gateway,monkeypatch,tmp_path):
    root=tmp_path/'knowledge';root.mkdir()
    (tmp_path/'private.txt').write_text('TEST PRIVATE SOURCE')
    monkeypatch.setattr(library,'KNOWLEDGE_ROOT',root)
    with pytest.raises(ValueError):library._article_text({'title':'invalid','path':'../private.txt'})
    link=root/'linked.md';link.symlink_to(tmp_path/'private.txt')
    with pytest.raises(ValueError):library._article_text({'title':'invalid','path':'linked.md'})


@pytest.mark.parametrize('kind',['uploaded','methodology'])
def test_optional_milvus_results_preserve_profile_instead_of_shadowing_batch(gateway,monkeypatch,kind):
    import sys
    class Collection:
        def __init__(self,name):self.name=name
        def load(self):pass
        def search(self,*args,**kwargs):
            return [[SimpleNamespace(id='milvus-hit',distance=.7,entity={'doc_id':'doc','text':'source','path':'','title':'source','category':'test','user_id':__import__('app.settings',fromlist=['get_settings']).get_settings().demo_user_id,'content_hash':__import__('hashlib').sha256(b'indexed source').hexdigest()})]]
    monkeypatch.setitem(sys.modules,'pymilvus',SimpleNamespace(Collection=Collection,utility=SimpleNamespace(has_collection=lambda _:True)))
    if kind=='methodology':
        from embedding_space import embed_texts
        from knowledge_vector_cache import replace_rows,activate_collection
        profile=asyncio.run(embed_texts(['source']))
        generation=replace_rows([{'id':'milvus-hit','path':'','title':'source','category':'test','text':'source','embedding':profile.vectors[0],'spaceId':profile.space_id}],profile.space_id,corpus_id=library._corpus_id())
        assert activate_collection(profile.space_id,generation,'verified_collection')
    target=uploaded if kind=='uploaded' else library
    monkeypatch.setattr(target,'_use_milvus',lambda:True)
    result=asyncio.run(uploaded.search_chunks('source')) if kind=='uploaded' else asyncio.run(library.search_knowledge_vectors('source'))['hits']
    assert result[0]['id']=='milvus-hit'
    assert result[0]['embedding']['mode']=='remote'


def test_methodology_api_awaits_vector_search_and_returns_profile(gateway,monkeypatch,tmp_path):
    from fastapi import FastAPI
    from starlette.testclient import TestClient
    from app.routers import kb
    root=tmp_path/'knowledge';(root/'00-meta').mkdir(parents=True)
    (root/'00-meta/search-index.json').write_text('[]')
    monkeypatch.setattr(kb,'_KNOWLEDGE_ROOT',root)
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    asyncio.run(library.reindex_knowledge())
    app=FastAPI();app.include_router(kb.router,prefix='/api/v1')
    response=TestClient(app).get('/api/v1/kb/knowledge/search',params={'q':'query','mode':'vector'})
    assert response.status_code==200
    assert response.json()['hits'][0]['id']=='article'
    assert response.json()['vectorInfo']['mode']=='remote'


def test_deleted_upload_during_embedding_is_not_resurrected(gateway):
    from sqlmodel import Session
    from app import db
    from app.models import KnowledgeDoc
    from app.job_worker_lease import WorkerLeaseLost
    async def deleted(texts):
        with Session(db.engine) as session:
            session.delete(session.get(KnowledgeDoc,'doc'));session.commit()
        uploaded.delete_chunks('doc')
        return [[.5]*8 for _ in texts]
    gateway.embed=deleted
    with pytest.raises(WorkerLeaseLost):asyncio.run(uploaded.upsert_chunks('doc',['indexed source']))
    assert 'doc' not in uploaded._MEMORY


def test_changed_source_hash_excludes_old_upload_vectors(gateway):
    from sqlmodel import Session
    from app import db
    from app.models import KnowledgeDoc
    asyncio.run(uploaded.upsert_chunks('doc',['indexed source']))
    with Session(db.engine) as session:
        doc=session.get(KnowledgeDoc,'doc');doc.hash='b'*64;session.add(doc);session.commit()
    assert asyncio.run(uploaded.search_chunks('query'))==[]


def test_failed_milvus_build_does_not_hide_sqlite_rows(gateway,monkeypatch):
    import sys
    class Collection:
        def insert(self,*args):raise OSError('injected failed build')
        def load(self):pass
        def search(self,*args,**kwargs):return [[]]
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    monkeypatch.setattr(library,'_ensure_collection',lambda *args:Collection())
    monkeypatch.setattr(library,'_use_milvus',lambda:True)
    monkeypatch.setitem(sys.modules,'pymilvus',SimpleNamespace(Collection=lambda _:Collection(),utility=SimpleNamespace(has_collection=lambda _:True,drop_collection=lambda _:None)))
    result=asyncio.run(library.reindex_knowledge());assert result['backend']=='sqlite'
    assert asyncio.run(library.search_knowledge_vectors('query'))['hits'][0]['id']=='article'


def test_missing_methodology_manifest_is_not_a_successful_empty_rebuild(gateway,monkeypatch,tmp_path):
    monkeypatch.setattr(library,'INDEX_PATH',tmp_path/'missing/search-index.json')
    with pytest.raises(FileNotFoundError):asyncio.run(library.reindex_knowledge())


def test_partial_failed_milvus_build_cannot_shadow_complete_sqlite_cache(gateway,monkeypatch):
    import sys
    class Collection:
        def insert(self,*args):raise OSError('injected partial build')
        def load(self):pass
        def search(self,*args,**kwargs):
            return [[SimpleNamespace(id='partial-stale',distance=.9,entity={'path':'','title':'wrong','category':'test','text':'wrong'})]]
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    monkeypatch.setattr(library,'_ensure_collection',lambda *args:Collection())
    monkeypatch.setattr(library,'_use_milvus',lambda:True)
    monkeypatch.setitem(sys.modules,'pymilvus',SimpleNamespace(Collection=lambda _:Collection(),utility=SimpleNamespace(has_collection=lambda _:True,drop_collection=lambda _:None)))
    assert asyncio.run(library.reindex_knowledge())['backend']=='sqlite'
    assert asyncio.run(library.search_knowledge_vectors('query'))['hits'][0]['id']=='article'


def test_old_methodology_generation_cannot_activate_after_replacement(gateway):
    from knowledge_vector_cache import replace_rows,activate_collection,read_state
    old=replace_rows([],'space')
    new=replace_rows([],'space')
    assert old!=new
    assert not activate_collection('space',old,'stale_collection')
    assert read_state('space')['collection'] is None
    assert activate_collection('space',new,'current_collection')
    assert read_state('space')['collection']=='current_collection'


def test_reconfigured_methodology_root_cannot_reuse_previous_corpus(gateway,monkeypatch,tmp_path):
    monkeypatch.setattr(library,'_load_articles',lambda:[{'id':'article','title':'indexed'}])
    monkeypatch.setattr(library,'_article_text',lambda row:row['title'])
    monkeypatch.setattr(library,'KNOWLEDGE_ROOT',tmp_path/'corpus-a')
    asyncio.run(library.reindex_knowledge())
    monkeypatch.setattr(library,'KNOWLEDGE_ROOT',tmp_path/'corpus-b')
    result=asyncio.run(library.search_knowledge_vectors('query'))
    assert result['hits']==[]
    assert result['embedding']['indexState']=='requires_reindex'


def test_extreme_finite_embedding_values_remain_safe_for_index_math(gateway):
    from embedding_space import embed_texts
    async def large(texts):return [[1e308]*8 for _ in texts]
    gateway.embed=large
    result=asyncio.run(embed_texts(['source']))
    assert result.mode=='remote'
    assert all(abs(value)<=1 for value in result.vectors[0])
    assert sum(value*value for value in result.vectors[0])==pytest.approx(1)


def test_zero_direction_embedding_is_not_claimed_as_semantic(gateway):
    from embedding_space import embed_texts
    async def zero(texts):return [[0.0]*8 for _ in texts]
    gateway.embed=zero
    result=asyncio.run(embed_texts(['source']))
    assert result.mode=='local_hash' and result.degraded
    assert result.receipt()['semantic'] is False


def test_oversize_embedding_input_is_not_misreported_as_provider_protocol_failure(gateway):
    from embedding_space import embed_texts
    result=asyncio.run(embed_texts(['a'*32001]))
    assert gateway.calls==[]
    assert result.receipt()['reason']=='embedding_input_budget_exceeded'
