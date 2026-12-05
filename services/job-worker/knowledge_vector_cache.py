"""Shared SQLite corpus snapshot and guarded activation of complete Milvus builds."""
import json
from uuid import uuid4

_DDL='''CREATE TABLE IF NOT EXISTS knowledge_vector_cache (
    id TEXT PRIMARY KEY, space_id TEXT NOT NULL, record TEXT NOT NULL)'''
_STATE='''CREATE TABLE IF NOT EXISTS knowledge_vector_state (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), space_id TEXT NOT NULL,
    generation TEXT NOT NULL, collection_name TEXT, count INTEGER NOT NULL, corpus_id TEXT NOT NULL DEFAULT '')'''


def _ensure(connection):
    connection.exec_driver_sql(_DDL);connection.exec_driver_sql(_STATE)
    columns={row[1] for row in connection.exec_driver_sql('PRAGMA table_info(knowledge_vector_state)')}
    if 'corpus_id' not in columns:
        from sqlalchemy.exc import OperationalError
        try:connection.exec_driver_sql("ALTER TABLE knowledge_vector_state ADD COLUMN corpus_id TEXT NOT NULL DEFAULT ''")
        except OperationalError:
            if 'corpus_id' not in {row[1] for row in connection.exec_driver_sql('PRAGMA table_info(knowledge_vector_state)')}:raise


def replace_rows(rows,space_id,*,corpus_id=""):
    from app.db import engine
    from app.job_worker_lease import guard_current_worker
    generation=uuid4().hex
    with engine.begin() as connection:
        _ensure(connection);guard_current_worker(connection,write=True)
        connection.exec_driver_sql('DELETE FROM knowledge_vector_cache')
        if rows:
            connection.exec_driver_sql('INSERT INTO knowledge_vector_cache VALUES (?,?,?)',
                [(row['id'],space_id,json.dumps(row,ensure_ascii=False,separators=(',',':'))) for row in rows])
        connection.exec_driver_sql('INSERT OR REPLACE INTO knowledge_vector_state (singleton,space_id,generation,collection_name,count,corpus_id) VALUES (1,?,?,NULL,?,?)',
                                  (space_id,generation,len(rows),corpus_id))
    return generation


def activate_collection(space_id,generation,name):
    from app.db import engine
    from app.job_worker_lease import guard_current_worker
    with engine.begin() as connection:
        _ensure(connection);guard_current_worker(connection,write=True)
        result=connection.exec_driver_sql('UPDATE knowledge_vector_state SET collection_name=? WHERE singleton=1 AND space_id=? AND generation=?',
                                           (name,space_id,generation))
        return result.rowcount==1


def read_state(space_id,*,corpus_id=None):
    from app.db import engine
    with engine.begin() as connection:
        _ensure(connection)
        row=connection.exec_driver_sql('SELECT generation,collection_name,count FROM knowledge_vector_state WHERE singleton=1 AND space_id=?'+(' AND corpus_id=?' if corpus_id is not None else ''),(space_id,corpus_id) if corpus_id is not None else (space_id,)).first()
        return dict(generation=row[0],collection=row[1],count=row[2]) if row else None


def read_rows(space_id,*,corpus_id=None):
    from app.db import engine
    with engine.begin() as connection:
        _ensure(connection)
        condition=' AND EXISTS (SELECT 1 FROM knowledge_vector_state WHERE singleton=1 AND space_id=? AND corpus_id=?)' if corpus_id is not None else ''
        result=connection.exec_driver_sql('SELECT record FROM knowledge_vector_cache WHERE space_id=?'+condition,(space_id,space_id,corpus_id) if corpus_id is not None else (space_id,))
        for row in result:yield json.loads(row[0])
