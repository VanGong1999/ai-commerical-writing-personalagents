import asyncio,hashlib,importlib,os
from pathlib import Path
import pytest
from sqlmodel import Session,select
from app.models import AnalysisReport,UsageEvent
from test_kb_ingest_integrity import pipeline,doc_job


def test_changed_same_path_bytes_stop_before_any_model_call(pipeline,tmp_path,monkeypatch):
 module,s=pipeline;path=tmp_path/'source.txt';path.write_bytes(b'original')
 doc,job=doc_job(s,str(path));doc.hash=hashlib.sha256(b'original').hexdigest();s.commit()
 path.write_bytes(b'replaced')
 calls=[]
 async def forbidden(*a,**kw):calls.append(1);raise AssertionError('must not infer changed source')
 monkeypatch.setattr(module,'chat_completion',forbidden)
 handlers=importlib.import_module('worker_handlers')
 with pytest.raises(handlers.JobCancelledError):asyncio.run(handlers.handle_kb_analyze(s,job))
 assert not calls and not s.exec(select(AnalysisReport)).all()


@pytest.mark.parametrize('change',['write','replace','restored_mtime','symlink'])
def test_mid_model_file_change_rejects_output_retains_usage(pipeline,tmp_path,monkeypatch,change):
 from types import SimpleNamespace
 module,s=pipeline;target=tmp_path/'real.txt';target.write_text('original source')
 path=tmp_path/'source.txt'
 if change=='symlink':path.symlink_to(target)
 else:path.write_text('original source')
 doc,job=doc_job(s,str(path));doc.hash=hashlib.sha256(path.read_bytes()).hexdigest();s.commit()
 calls=[]
 async def model(*a,**kw):
  calls.append(1);old=path.stat()
  if change=='replace':
   fresh=tmp_path/'replacement.txt';fresh.write_text('changed! source');fresh.replace(path)
  elif change=='symlink':
   fresh=tmp_path/'other.txt';fresh.write_text('changed! source');path.unlink();path.symlink_to(fresh)
  else:
   path.write_text('changed! source')
   if change=='restored_mtime':os.utime(path,ns=(old.st_atime_ns,old.st_mtime_ns))
  return SimpleNamespace(content='{"markdown":"late output"}',model='MiniMax-M3.1-Flash',prompt_tokens=12,completion_tokens=5)
 monkeypatch.setattr(module,'chat_completion',model)
 handlers=importlib.import_module('worker_handlers')
 with pytest.raises(handlers.JobCancelledError):asyncio.run(handlers.handle_kb_analyze(s,job))
 s.refresh(doc);assert doc.status=="failed"
 assert len(calls)==1 and not s.exec(select(AnalysisReport)).all()
 assert len(s.exec(select(UsageEvent)).all())==1


def test_legacy_missing_hash_pins_first_read_bytes_across_restart(pipeline,tmp_path,monkeypatch):
 module,s=pipeline;path=tmp_path/'legacy.txt';path.write_text('first source')
 doc,job=doc_job(s,str(path));identity,work=doc.id,job.id
 asyncio.run(module.analyze_document(s,doc,job))
 with Session(s.get_bind()) as other:
  proof=other.get(type(job),work).payload.get('sourceByteAdmission')
  assert proof and proof['rawHash']==hashlib.sha256(b'first source').hexdigest()
 path.write_text('other source')
 calls=[]
 async def forbidden(*a,**kw):calls.append(1);raise AssertionError('must not infer changed legacy source')
 monkeypatch.setattr(module,'chat_completion',forbidden)
 handlers=importlib.import_module('worker_handlers')
 with Session(s.get_bind()) as restarted:
  with pytest.raises(handlers.JobCancelledError):asyncio.run(handlers.handle_kb_analyze(restarted,restarted.get(type(job),work)))
 assert not calls


def test_large_source_is_opened_once_and_later_guards_only_stat(pipeline,tmp_path,monkeypatch):
 module,s=pipeline;path=tmp_path/'large.txt';path.write_text('中文😀\n'*100000)
 doc,job=doc_job(s,str(path));doc.hash=hashlib.sha256(path.read_bytes()).hexdigest();s.commit()
 opened=[];original=Path.open
 def observe(self,*a,**kw):
  if self==path:opened.append(1)
  return original(self,*a,**kw)
 monkeypatch.setattr(Path,'open',observe)
 scopes=[];model=module.chat_completion
 async def capture(*a,**kw):
  scopes.append(module.current_fence(s,job));return await model(*a,**kw)
 monkeypatch.setattr(module,'chat_completion',capture)
 asyncio.run(module.analyze_document(s,doc,job))
 for _ in range(20):scopes[0].guard()
 assert len(opened)==1


def test_repeat_canonical_ingest_keeps_verified_file_identity(pipeline):
 module,s=pipeline
 doc,job=doc_job(s,'inline:canonical source')
 asyncio.run(module.ingest_document(s,doc,job));path=Path(doc.storage_uri);before=path.stat().st_ino
 from app.models import Job
 again=Job(type='kb.ingest',user_id=doc.user_id,payload={'docId':doc.id});s.add(again);s.commit()
 asyncio.run(module.ingest_document(s,doc,again))
 assert path.stat().st_ino==before
