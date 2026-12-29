from sqlmodel import Session, SQLModel, create_engine

from app.models import Artifact, Project, utcnow
from app.routers.projects import list_artifacts


def test_chapter_lookup_limits_loaded_text_and_respects_project_type_and_trash(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'chapters.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for project_id in ("work", "other"):
            session.add(Project(id=project_id, user_id="demo", title="书", format="male_long", stage="S0"))
        for key, number in (("chapterNo", 99), ("chapter_no", "99"), ("episodeNo", 99), ("episode_no", 99)):
            session.add(Artifact(id=key, project_id="work", title="稿", type="manuscript", body_json={key: number}))
        for name in ("future", "other", "deleted", "outline"):
            session.add(Artifact(id=name, project_id="other" if name == "other" else "work", title=name,
                                 type="chapter_outline" if name == "outline" else "manuscript",
                                 deleted_at=utcnow() if name == "deleted" else None,
                                 body_json={"chapterNo": 100 if name == "future" else 99}))
        session.commit()
        rows = list_artifacts("work", type="manuscript", chapter_no=99, session=session)
        assert {row.id for row in rows} == {"chapterNo", "chapter_no", "episodeNo", "episode_no"}
        assert len(list_artifacts("work", type="manuscript", session=session)) == 5
    engine.dispose()
