import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine
from app import vfs
from app.models import Artifact, Project, utcnow


@pytest.mark.parametrize('target', ['project', 'artifact'])
def test_file_write_and_edit_cannot_bypass_trash(target):
    engine = create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project = Project(id='p',user_id='u',title='Draft',format='manju',stage='S0_SETUP')
        artifact = Artifact(id='a',project_id='p',type='manuscript',title='Draft',body_markdown='original')
        session.add_all([project,artifact])
        session.commit()
        row = project if target=='project' else artifact
        row.deleted_at=utcnow()
        session.add(row)
        session.commit()
        path='/projects/p/artifacts/manuscript/a.md'
        for operation in [lambda: vfs.write(session,path,'overwritten'), lambda: vfs.edit(session,path,'original','overwritten')]:
            with pytest.raises((HTTPException,vfs.VfsError)) as error:
                operation()
            if isinstance(error.value, HTTPException):
                assert error.value.status_code==409
            else:
                assert error.value.code=="not_found"
            session.rollback()
        session.refresh(artifact)
        assert artifact.body_markdown=='original'
        assert artifact.version==1
        if target=='project':
            with pytest.raises(HTTPException):
                vfs.write(session,'/memories/projects/p/bible/world.md','new facts')


def test_shared_memory_writer_resolves_trashed_project_from_path():
    from app.memory_service import cas_write_memory
    engine=create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Project(id='p',user_id='u',title='Trash',format='manju',stage='S0_SETUP',deleted_at=utcnow()))
        session.commit()
        with pytest.raises(HTTPException) as error:
            cas_write_memory(session,path='/memories/projects/p/bible/truth.md',content='changed')
        assert error.value.status_code==409


def test_trash_is_hidden_from_normal_file_discovery_and_reads():
    from sqlmodel import select
    engine=create_engine('sqlite://')
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        project=Project(id='p',user_id='u',title='Live',format='manju',stage='S0_SETUP')
        live=Artifact(id='live',project_id='p',type='manuscript',title='Live',body_markdown='current')
        trashed=Artifact(id='trash',project_id='p',type='manuscript',title='Trash',body_markdown='discarded',deleted_at=utcnow())
        session.add_all([project,live,trashed]);session.commit()
        paths=vfs.find(session,'/projects/p')
        assert any('/live.md' in path for path in paths)
        assert all('/trash.md' not in path for path in paths)
        with pytest.raises(vfs.VfsError):
            vfs.read(session,'/projects/p/artifacts/manuscript/trash.md')
        project.deleted_at=utcnow();session.add(project);session.commit()
        assert not vfs.find(session,'/projects/p')
        assert all(row['path']!='/projects/p' for row in vfs.ls(session,'/projects'))
