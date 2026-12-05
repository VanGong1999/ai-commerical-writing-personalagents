from io import BytesIO

import pytest
from docx import Document
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from starlette.testclient import TestClient

from app.main import app, api
from app.db import get_session
from app.routers import kb

@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    def sessions():
        with Session(engine) as session:
            yield session
    previous = api.dependency_overrides.get(get_session)
    api.dependency_overrides[get_session] = sessions
    monkeypatch.setattr(kb, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(kb, "enqueue_job", lambda *args: None)
    monkeypatch.setattr(kb, "publish_job_event", lambda *args: None)
    try:
        yield TestClient(app)
    finally:
        if previous is None:
            api.dependency_overrides.pop(get_session, None)
        else:
            api.dependency_overrides[get_session] = previous
        engine.dispose()


def test_upload_docx_creates_doc_and_job(client):
    document = Document()
    document.add_paragraph("玉帝测试段落：此文档只用于验证上传和分析入队。")
    source = BytesIO()
    document.save(source)
    res = client.post(
        "/api/v1/kb/docs?title=西游测试&doc_type=novel",
        files={"file": ("sample.docx", source.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["title"] == "西游测试"
    assert data["id"]
    # analyze enqueue
    res2 = client.post(f"/api/v1/kb/docs/{data['id']}/analyze")
    assert res2.status_code == 200
    assert res2.json()["jobId"]


def test_search_partition_shape(client):
    res = client.get("/api/v1/kb/search", params={"q": "玉帝"})
    assert res.status_code == 200
    body = res.json()
    assert "docs" in body
    assert "local" in body
    assert "answer" in body
