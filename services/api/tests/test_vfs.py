"""虚拟文件系统：路径逃逸 / edit 唯一匹配 / 只读挂载。"""

from __future__ import annotations

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app import vfs
from app.models import MemoryFile
from app.seed import DEMO_USER

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
SQLModel.metadata.create_all(engine)


def test_root_ls():
    with Session(engine) as session:
        entries = vfs.ls(session, "/")
        names = {e["name"] for e in entries}
        assert names == {"memories", "projects", "kb", "workspace", "runs", "threads", "inbox"}


def test_memories_write_read_edit():
    with Session(engine) as session:
        path = "/memories/user/instructions.md"
        vfs.write(session, path, "第一条规则\n", actor="test")
        data = vfs.read(session, path)
        assert "第一条规则" in data["raw"]
        vfs.edit(session, path, "第一条规则", "更新后的规则", actor="test")
        data2 = vfs.read(session, path)
        assert "更新后的规则" in data2["raw"]


def test_edit_ambiguous_requires_replace_all():
    with Session(engine) as session:
        path = "/memories/user/note.md"
        vfs.write(session, path, "aaa aaa aaa", actor="test")
        with pytest.raises(vfs.VfsError) as ei:
            vfs.edit(session, path, "aaa", "b", actor="test")
        assert ei.value.code == "ambiguous"
        out = vfs.edit(session, path, "aaa", "b", replace_all=True, actor="test")
        assert out["path"] == path


def test_chief_memories_only():
    with Session(engine) as session:
        with pytest.raises(vfs.VfsError) as ei:
            vfs.write(
                session,
                "/workspace/hack.txt",
                "x",
                actor="chief",
                allow_memories_only=True,
            )
        assert ei.value.code == "forbidden"


def test_workspace_path_escape():
    with pytest.raises(vfs.VfsError) as ei:
        vfs._workspace_resolve("/workspace/../../etc/passwd")
    assert ei.value.code == "path_escape"


def test_kb_readonly():
    with Session(engine) as session:
        with pytest.raises(vfs.VfsError) as ei:
            vfs.write(session, "/kb/foo.md", "x", actor="test")
        assert ei.value.code == "readonly"


def test_grep_find():
    with Session(engine) as session:
        session.add(
            MemoryFile(
                path="/memories/user/index.md",
                user_id=DEMO_USER,
                content="hello persona 节奏编排师",
            )
        )
        session.commit()
        hits = vfs.grep(session, "节奏", "/memories")
        assert hits
        paths = vfs.find(session, "/memories", glob_pat="*.md")
        assert any(p.endswith("index.md") for p in paths)


def test_bounded_codepoint_pages_roundtrip_crlf_emoji_and_conflict():
    path = '/memories/user/page.md'
    original = '🙂' * 12020 + '\r\n尾声\r\n'
    with Session(engine) as session:
        vfs.write(session, path, original, actor='test')
        first = vfs.read(session, path, max_chars=12000)
        assert len(first['raw']) == 12000
        assert first['truncated'] and first['offsetUnit'] == 'unicode_codepoint'
        second = vfs.read(session, path, char_offset=first['nextCharOffset'], max_chars=12000, expected_hash=first['contentHash'])
        assert first['raw'] + second['raw'] == original
        assert second['nextCharOffset'] is None and not second['truncated']
        assert vfs.read(session, path, char_offset=12000, max_chars=12000)['raw'] == second['raw']
        vfs.write(session, path, 'changed', actor='test')
        with pytest.raises(vfs.VfsError) as exc:
            vfs.read(session, path, char_offset=12000, expected_hash=first['contentHash'])
        assert exc.value.code == 'conflict'


def test_grep_late_match_returns_centered_snippet_and_read_position():
    path = '/memories/user/grep-large.md'
    content = '🙂' * 20000 + 'NEEDLE' + 'x' * 1000
    with Session(engine) as session:
        vfs.write(session, path, content, actor='test')
        hit = vfs.grep(session, 'NEEDLE', path)[0]
        assert 'NEEDLE' in hit['text'] and len(hit['text']) <= 200
        assert hit['charOffset'] == 20000
        page = vfs.read(session, path, char_offset=hit['charOffset'], max_chars=100, expected_hash=hit['contentHash'])
        assert page['raw'].startswith('NEEDLE')


def test_artifact_paths_disambiguate_titles_and_reject_missing_names():
    from app.models import Artifact
    with Session(engine) as session:
        a = Artifact(project_id='page-project', type='draft', title='same title', body_markdown='first')
        b = Artifact(project_id='page-project', type='draft', title='same title', body_markdown='second')
        session.add(a); session.add(b); session.commit()
        directory = '/projects/page-project/artifacts/draft'
        entries = vfs.ls(session, directory)
        assert len({e['path'] for e in entries}) == 2
        assert {vfs.read(session, e['path'])['raw'] for e in entries} == {'first', 'second'}
        for name in ['missing', 'same_title']:
            with pytest.raises(vfs.VfsError):
                vfs.read(session, directory + '/' + name + '.md')


def test_worker_default_read_caps_single_line_and_preserves_legacy_ui():
    path = '/memories/projects/page-scope/bible/large.md'
    with Session(engine) as session:
        vfs.write(session, path, 'x' * 50000, actor='test')
        page = vfs.read(session, path, project_id='page-scope', agent_id='agent')
        assert 0 < len(page['raw']) < 8192 and page['nextCharOffset'] == len(page['raw'])
        assert len(vfs.read(session, path)['raw']) == 50000
        assert len(vfs.read(session, path, max_chars=999999, project_id='page-scope', agent_id='agent')['raw']) == len(page['raw'])


def test_read_line_boundary_pages_preserve_newlines_and_workspace_crlf(tmp_path, monkeypatch):
    monkeypatch.setattr(vfs, 'WORKSPACE_ROOT', tmp_path)
    original = 'abc\r\n🙂z\r\nend\n'
    (tmp_path / 'crlf.txt').write_bytes(original.encode('utf-8'))
    with Session(engine) as session:
        page = vfs.read(session, '/workspace/crlf.txt', limit=1, max_chars=12000)
        assert page['raw'] == 'abc\r\n'
        rest = vfs.read(session, '/workspace/crlf.txt', char_offset=page['nextCharOffset'], expected_hash=page['contentHash'], max_chars=12000)
        assert page['raw'] + rest['raw'] == original
        assert rest['offset'] == 2


def test_find_does_not_report_nonexistent_artifact_as_file():
    with Session(engine) as session:
        assert vfs.find(session, '/projects/page-project/artifacts/draft/missing.md') == []


def test_search_zero_hit_budget_returns_no_results():
    with Session(engine) as session:
        path = '/memories/user/search-budget.md'
        vfs.write(session, path, 'needle', actor='test')
        assert vfs.grep(session, 'needle', path, max_hits=0) == []
        assert vfs.find(session, path, max_hits=0) == []


def test_write_canonical_artifact_path_updates_same_record_and_rejects_ambiguous_title():
    from app.models import Artifact
    from sqlmodel import select
    with Session(engine) as session:
        from app.models import Project
        session.add(Project(id='canonical-edit',user_id=DEMO_USER,title='Write fixture',format='manju',stage='S0_SETUP'))
        session.commit()
        first = Artifact(project_id='canonical-edit',type='draft',title='same',body_markdown='one')
        second = Artifact(project_id='canonical-edit',type='draft',title='same',body_markdown='two')
        session.add_all([first,second])
        session.commit()
        path = f'/projects/canonical-edit/artifacts/draft/{first.id}.md'
        result = vfs.write(session,path,'revised',actor='user')
        assert result['artifactId'] == first.id
        assert len(session.exec(select(Artifact).where(Artifact.project_id=='canonical-edit')).all()) == 2
        assert vfs.read(session,path)['raw'] == 'revised'
        with pytest.raises(vfs.VfsError) as error:
            vfs.write(session,'/projects/canonical-edit/artifacts/draft/same.md','wrong',actor='user')
        assert error.value.code == 'ambiguous'


def test_worker_vfs_response_budget_counts_chinese_numbering_and_json():
    import json
    path='/memories/projects/utf8-budget/bible/long.md'
    original=('汉🙂\r\n'*5000)+'END'
    with Session(engine) as session:
        vfs.write(session,path,original,actor='test')
        chunks=[];cursor=0
        while True:
            page=vfs.read(session,path,char_offset=cursor,project_id='utf8-budget',agent_id='agent')
            assert len(json.dumps(page,ensure_ascii=False,separators=(',',':')).encode())<=8192
            chunks.append(page['raw'])
            if page['nextCharOffset'] is None:break
            assert page['nextCharOffset']>cursor
            cursor=page['nextCharOffset']
        assert ''.join(chunks)==original
