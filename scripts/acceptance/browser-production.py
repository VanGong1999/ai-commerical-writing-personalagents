"""Run with Playwright Chromium and two Vite build directories. No live services."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "services/api"


def serve(ui, port):
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    from sqlmodel import Session
    import uvicorn
    from app.main import app
    from app.models import Project, KnowledgeDoc
    from app.db import init_db, engine
    from app.seed import DEMO_USER

    init_db()
    with Session(engine) as session:
        session.add(Project(id="test-p", title="样书", format="manju", stage="S0_SETUP", user_id=DEMO_USER))
        session.add(KnowledgeDoc(id="test-doc", title="样例", doc_type="txt", storage_uri="inline:测试", user_id=DEMO_USER))
        session.commit()
    app.mount("/assets", StaticFiles(directory=ui / "assets"))

    @app.get("/{name:path}")
    def home(name: str):
        return FileResponse(ui / "index.html")

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=2)


@contextmanager
def server(ui):
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        cwd = Path(tmp) / "services/api"
        cwd.mkdir(parents=True)
        env = dict(BROWSER_TEST_ISOLATED="1", PATH=os.environ["PATH"], HOME=tmp, PYTHONPATH=str(API),
                   DATABASE_URL=f"sqlite:///{tmp}/test.db", REDIS_URL="redis://127.0.0.1:1/0",
                   API_CORS_ORIGINS=origin, LOCAL_API_REQUIRE_TOKEN="false", SEED_ON_START="true")
        child = subprocess.Popen([API / ".venv/bin/python", Path(__file__).resolve(), "--serve",
                                  ui.resolve(), str(port)], env=env, cwd=cwd)
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(100):
                if child.poll() is not None:
                    raise RuntimeError("Isolated server failed")
                try:
                    opener.open(origin + "/health", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise TimeoutError("Isolated API start")
            yield origin
        finally:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def check(studio, kb):
    from playwright.sync_api import sync_playwright

    routes = re.findall(r'path: "([^"]+)"', (ROOT / "apps/ai-writing/src/router.tsx").read_text())
    paths = [r.replace("/projects/$id", "/projects/test-p").replace(
        "$format", "manju?projectId=test-p").replace("$id", "test-doc") for r in routes]
    assert "/memory" in paths and "/kb/graph/test-doc" in paths
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for ui, targets in [(studio, paths), (kb, ["/"])]:
            with server(ui) as origin:
                page = browser.new_page()
                page.route("**/*", lambda route: route.continue_() if
                           route.request.url.startswith(origin + "/") else route.abort())
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("response", lambda r: errors.append((r.status, r.url.split("?")[0][len(origin):]))
                        if r.status >= 400 else None)
                for path in targets:
                    errors.clear()
                    page.goto(origin + path, wait_until="domcontentloaded", timeout=15000)
                    page.wait_for_function("document.body.innerText.trim().length > 30", timeout=8000)
                    # The shell holds an event stream open. Wait for rendered content.
                    if ui == studio:
                        page.locator(".app-main").first.wait_for(state="visible")
                    page.wait_for_timeout(600)
                    if path == "/memory":
                        codes = page.evaluate("""async () => Promise.all(Array.from({length:10},
                            async () => (await fetch('/api/v1/memory/stores?project_id=race')).status))""")
                        assert codes == [200] * 10, codes
                    if path == "/kb/graph/test-doc":
                        page.get_by_text("这份文档还没有图谱", exact=False).first.wait_for(timeout=8000)
                        assert errors and all(e == (404, "/api/v1/kb/graph/test-doc") for e in errors), errors
                    else:
                        assert not errors, (path, errors)
                    print(ui.name, path, "OK", flush=True)
                page.close()
        browser.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Requires Python assertions")
    if len(sys.argv) == 4 and sys.argv[1] == "--serve" and os.getenv("BROWSER_TEST_ISOLATED") == "1":
        serve(Path(sys.argv[2]), int(sys.argv[3]))
    elif len(sys.argv) == 3:
        check(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        raise SystemExit("Pass the studio and knowledge-base Vite build directories")
