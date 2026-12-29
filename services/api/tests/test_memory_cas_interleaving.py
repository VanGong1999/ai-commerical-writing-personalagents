import pytest
from sqlmodel import Session, SQLModel, create_engine, select
from app import memory_service as memory
from app.models import MemoryFile, MemoryVersion, Project


@pytest.mark.parametrize('change', ['content', 'freeze'])
def test_store_creation_commit_cannot_bypass_memory_preconditions(tmp_path, monkeypatch, change):
    engine = create_engine(f"sqlite:///{tmp_path / 'cas.db'}")
    SQLModel.metadata.create_all(engine)
    path = '/memories/projects/p/bible.md'
    initial_hash = memory.memory_hash('original')
    with Session(engine) as setup:
        setup.add(Project(id='p', user_id='owner', title='作品', format='manju', stage='S0'))
        setup.add(MemoryFile(path=path, user_id='owner', project_id='p', content='original', hash=initial_hash))
        setup.commit()
    ensure = memory.ensure_store

    def create_store_then_edit(session, store_id, **kwargs):
        result = ensure(session, store_id, **kwargs)
        # The real store creation commits before cas_write_memory locks the
        # project; another author can commit in this transaction boundary.
        with Session(engine) as author:
            row = author.get(MemoryFile, path)
            if change == 'content':
                row.content = 'concurrent author edit'
                row.hash = memory.memory_hash(row.content)
            else:
                row.frozen = True
            author.add(row)
            author.commit()
        return result

    monkeypatch.setattr(memory, 'ensure_store', create_store_then_edit)
    expected = memory.MemoryConflictError if change == 'content' else memory.MemoryFrozenError
    with Session(engine) as writer:
        with pytest.raises(expected):
            memory.cas_write_memory(writer, path=path, project_id='p', content='stale overwrite',
                                    expected_hash=initial_hash, check_cas=True)
        writer.rollback()
    with Session(engine) as verify:
        row = verify.get(MemoryFile, path)
        assert row.content == ('concurrent author edit' if change == 'content' else 'original')
        assert row.frozen is (change == 'freeze')
        assert verify.exec(select(MemoryVersion)).all() == []
    engine.dispose()


def test_shared_memory_compare_and_swap_serializes_competing_authors(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    engine = create_engine(f"sqlite:///{tmp_path / 'shared.db'}", connect_args={'timeout':10})
    SQLModel.metadata.create_all(engine)
    path = '/memories/user/preferences.md'
    initial_hash = memory.memory_hash('original')
    with Session(engine) as setup:
        memory.ensure_store(setup, memory.resolve_store_id(path))
        setup.add(MemoryFile(path=path,user_id='owner',content='original',hash=initial_hash))
        setup.commit()
    barrier = Barrier(2)
    ensure = memory.ensure_store

    def synchronize_authors(session, store_id, **kwargs):
        store = ensure(session,store_id,**kwargs)
        barrier.wait(timeout=5)
        return store

    monkeypatch.setattr(memory,'ensure_store',synchronize_authors)
    def write(text):
        with Session(engine) as writer:
            try:
                memory.cas_write_memory(writer,path=path,content=text,expected_hash=initial_hash,check_cas=True)
                return 'saved'
            except memory.MemoryConflictError:
                writer.rollback()
                return 'conflict'
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(write,['author one','author two']))
    assert sorted(results) == ['conflict','saved']
    with Session(engine) as verify:
        assert verify.get(MemoryFile,path).content in {'author one','author two'}
        versions = verify.exec(select(MemoryVersion)).all()
        assert len(versions) == 1 and versions[0].content == 'original'
    engine.dispose()


def test_concurrent_default_store_creation_keeps_first_configuration(tmp_path, monkeypatch):
    from app.models import MemoryStore
    engine = create_engine(f"sqlite:///{tmp_path / 'race.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as reader:
        lookup = reader.get
        def competing_get(model, identity, **kwargs):
            row = lookup(model, identity, **kwargs)
            if model is MemoryStore and row is None:
                with Session(engine) as winner:
                    memory.ensure_store(winner, identity, name="先提交", shared=False)
            return row
        monkeypatch.setattr(reader, "get", competing_get)
        store = memory.ensure_store(reader, "user.archive", name="覆盖", shared=True)
        assert store.name == "先提交" and not store.shared
        assert len(reader.exec(select(MemoryStore)).all()) == 1
