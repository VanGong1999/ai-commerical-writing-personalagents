import hashlib,json
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.kb_read_pages import kb_text_page,resolve_knowledge_article


def test_unicode_query_pages_bound_the_entire_json_and_preserve_exact_source():
 text=('中文😀\r\n"\\'*12000)+'定位锚点K91：仓库钥匙归陈墨。'+('尾段🌙'*3000)
 h=hashlib.sha256(text.encode()).hexdigest()
 page=kb_text_page(text,source='documents',identity='doc',title='原文',offset=0,limit=12000,query='定位锚点K91',max_bytes=1200)
 assert page['contentHash']==h and page['offsetUnit']=='unicode_codepoint'
 assert page['matchOffset']==text.index('定位锚点K91')
 assert page['text']==text[page['offset']:page['endCharOffset']]
 assert len(json.dumps(page,ensure_ascii=False,separators=(',',':')).encode())<=1200
 assert page['nextOffset']==page['endCharOffset'] and page['nextOffset']>page['offset']
 following=kb_text_page(text,source='documents',identity='doc',title='原文',offset=page['nextOffset'],limit=200,expected_hash=h)
 assert following['text']==text[page['nextOffset']:following['endCharOffset']]
 with pytest.raises(HTTPException) as e:kb_text_page(text+'改版',source='documents',identity='doc',title='原文',expected_hash=h)
 assert e.value.status_code==409


def test_empty_search_and_out_of_range_offsets_do_not_invent_content():
 page=kb_text_page('原文😀',source='documents',identity='doc',title='原文',offset=100,query='不存在')
 assert page['text']=='' and page['matched'] is False and page['nextOffset'] is None
 assert page['offset']==page['endCharOffset']==3


def test_methodology_resolution_is_exact_and_never_takes_the_first_suffix():
 rows=[{'id':'one','path':'A/shared.md'},{'id':'two','path':'B/shared.md'}]
 assert resolve_knowledge_article(rows,'one')['path']=='A/shared.md'
 assert resolve_knowledge_article(rows,'B/shared.md')['id']=='two'
 for key in ['shared.md','../A/shared.md','A/../A/shared.md']:
  with pytest.raises(HTTPException):resolve_knowledge_article(rows,key)
 with pytest.raises(HTTPException):resolve_knowledge_article(rows+[{'id':'one','path':'C.md'}],'one')


def test_physical_methodology_files_keep_crlf_and_never_guess_a_suffix(tmp_path,monkeypatch):
 from app.routers import kb
 root=tmp_path/'knowledge';(root/'00-meta').mkdir(parents=True);(root/'A').mkdir();(root/'B').mkdir()
 original='开头😀\r\n'*100+'锚点K91：仅属于A文件。\r\n'
 (root/'A'/'shared.md').write_bytes(original.encode())
 (root/'B'/'shared.md').write_text('另一份原文，不能选错。')
 (root/'00-meta'/'search-index.json').write_text(json.dumps([{'id':'one','path':'A/shared.md','title':'原文A'},{'id':'two','path':'B/shared.md','title':'原文B'}]))
 monkeypatch.setattr(kb,'_KNOWLEDGE_ROOT',root,raising=False)
 out=kb.get_knowledge_doc('one',offset=0,limit=2000,query='锚点K91',max_bytes=8192)
 assert out['sourceId']=='methodology:A/shared.md'
 assert out['matchOffset']==original.index('锚点K91')
 assert out['contentHash']==hashlib.sha256(original.encode()).hexdigest()
 with pytest.raises(HTTPException) as e:kb.get_knowledge_doc('shared.md',offset=0,limit=100)
 assert e.value.status_code==404
