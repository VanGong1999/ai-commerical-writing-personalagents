"""Run the actual app entrypoints with only SDK endpoints redirected to loopback."""

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main():
    folder = Path(os.environ["TMPDIR"])
    if (
        not folder.name.startswith("always-on-")
        or Path.cwd() != folder / "services/api"
        or os.environ.get("DATABASE_URL") != f"sqlite:///{folder}/app.db"
        or os.environ.get("FEISHU_APP_ID") != "fixture"
        or os.environ.get("FEISHU_APP_SECRET") != "fixture"
    ):
        raise RuntimeError("Only run this helper in the isolated acceptance stack")
    import lark_oapi as lark

    url = "http://127.0.0.1:%d" % int(sys.argv[2])
    builder, client = lark.Client.builder, lark.ws.Client
    lark.Client.builder = staticmethod(lambda: builder().domain(url))
    lark.ws.Client = lambda *a, **kw: client(*a, **kw, domain=url)
    mode = sys.argv[1]
    if mode == "api":
        import uvicorn

        uvicorn.run("app.main:app", host="127.0.0.1", port=int(sys.argv[3]), log_level="warning")
        return
    if mode == "crash":
        from app import agent_inbox

        submit = agent_inbox.submit_event

        def interrupt(*args, **kw):
            row = submit(*args, **kw)
            if kw.get("source") == "feishu":
                os._exit(78)
            return row

        agent_inbox.submit_event = interrupt
        mode = "feishu"
    if mode not in ("scheduler", "feishu"):
        raise ValueError(mode)
    runpy.run_path(str(ROOT / "services" / mode / "main.py"), run_name="__main__")


if __name__ == "__main__":
    main()
