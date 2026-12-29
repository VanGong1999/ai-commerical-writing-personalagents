"""Isolated cross-process acceptance. Requires Python from services/api/.venv and Node 22."""

import argparse
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import redis
from dotenv import dotenv_values
from transport import MODEL, Bridge, Meter, wait

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
API = ROOT / "services/api"


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Stack:
    def __init__(self, folder, bridge):
        self.home = folder
        self.db = folder / "app.db"
        self.bridge = bridge
        self.cwd = folder / "services/api"
        self.cwd.mkdir(parents=True)
        self.processes = {}
        self.api = "http://127.0.0.1:%d" % port()
        self.redis_port = port()
        self.redis_pass = secrets.token_hex(18)
        self.env = dict(
            PATH=os.environ["PATH"],
            LD_LIBRARY_PATH=os.getenv("LD_LIBRARY_PATH", ""),
            TMPDIR=str(folder),
            HOME=str(folder),
            NO_PROXY="127.0.0.1,localhost",
            PYTHONPATH=os.pathsep.join(map(str, [API, ROOT / "services/job-worker"])),
            DATABASE_URL=f"sqlite:///{self.db}",
            API_BASE=self.api,
            SEED_ON_START="false",
            REDIS_URL=f"redis://:{self.redis_pass}@127.0.0.1:{self.redis_port}/0",
            FEISHU_APP_ID="fixture",
            FEISHU_APP_SECRET="fixture",
            FEISHU_BOT_OPEN_ID="ou_fixture_bot",
            FEISHU_ALLOWED_OPEN_IDS="ou_fixture",
            SCHEDULER_INTERVAL_S="1",
            DEEPSEEK_API_KEY=bridge.token,
            DEEPSEEK_MODEL=MODEL,
            DEEPSEEK_BASE_URL=bridge.url,
            LLM_DEFAULT_PROVIDER="deepseek",
            LLM_MIN_REQUEST_INTERVAL_S="0",
            LLM_CONTEXT_WINDOW_TOKENS="65536",
            PERSONAL_AGENT_MAX_OUTPUT_TOKENS="2048",
            AGENT_SESSION_ROOT=str(folder / "sessions"),
            AGENT_OTEL_ENABLED="false",
            AGENT_COMPACT_TRIGGER_TOKENS="1400",
            AGENT_HANDOFF_AFTER_COMPACTIONS="2",
            USE_PI_AGENT_WORKER="true",
            AGENT_WORKER_CONCURRENCY="2",
        )

    def start(self, mode):
        if mode == "redis":
            cmd = [
                "redis-server",
                "--bind",
                "127.0.0.1",
                "--port",
                str(self.redis_port),
                "--dir",
                str(self.home),
                "--appendonly",
                "no",
                "--save",
                "",
                "--requirepass",
                self.redis_pass,
            ]
        elif mode == "context":
            cmd = ["node", "--experimental-strip-types", HERE / "context.mjs"]
        elif mode == "worker":
            cmd = ["node", "--experimental-strip-types", ROOT / "services/agent-worker/src/index.js"]
        else:
            cmd = [
                sys.executable,
                HERE / "child.py",
                "scheduler" if mode == "scheduler2" else mode,
                self.bridge.url.split(":")[-1],
                self.api.split(":")[-1],
            ]
        assert mode not in self.processes
        env = self.env.copy()
        if mode in {"worker", "context"}:
            # The Node config loads missing settings from the development checkout.
            for k in dotenv_values(ROOT / ".env"):
                env.setdefault(k, "")
        log_path = self.home / (mode + ".log")
        with log_path.open("ab") as log:
            start_offset = log.tell()
            proc = subprocess.Popen(cmd, cwd=self.cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
        self.processes[mode] = proc
        if mode in ("scheduler", "scheduler2"):
            wait(
                lambda: proc.poll() is None and b"scheduler started" in log_path.read_bytes()[start_offset:],
                "scheduler startup",
            )
        if mode in ("feishu", "crash"):
            self.bridge.reconnect()
        if mode == "redis":
            client = redis.Redis.from_url(self.env["REDIS_URL"])

            def ready():
                try:
                    return client.ping() and proc.poll() is None
                except redis.ConnectionError:
                    return False

            wait(ready, "redis")
        if mode == "api":

            def health():
                try:
                    return httpx.get(self.api + "/health", trust_env=False).is_success and proc.poll() is None
                except httpx.TransportError:
                    return False

            wait(health, "api")
        return proc

    def stop(self, mode):
        p = self.processes.pop(mode)
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def close(self):
        for mode in reversed(list(self.processes)):
            self.stop(mode)

    def rows(self, sql, *args):
        with sqlite3.connect(self.db) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql, args)]

    def seed(self):
        os.environ.clear()
        os.environ.update(self.env)
        os.chdir(self.cwd)
        sys.path[:0] = [str(API), str(ROOT / "services/feishu")]
        from app.bot_registry import seed_system_bots
        from app.db import engine, init_db
        from app.models import Artifact, Project
        from app.seed import DEMO_USER
        from session import find_or_create_conversation
        from sqlmodel import Session

        init_db()
        with Session(engine) as db:
            seed_system_bots(db)
            project = Project(
                id="studio-e2e", user_id=DEMO_USER, title="灯塔来信", format="manju", stage="S0_SETUP"
            )
            db.add(project)
            db.add(
                Artifact(
                    project_id=project.id,
                    type="core_hook",
                    status="accepted",
                    title="停电夜灯塔收到未来来信",
                    body_markdown="守塔人林乔在全城停电的夜晚收到未来来信。",
                )
            )
            db.commit()
            c = find_or_create_conversation(db, open_id="ou_fixture", chat_id="oc_fixture")
            c.project_id = project.id
            db.add(c)
            db.commit()
            self.cid = c.id


def recovery(stack):
    b = stack.bridge
    p = stack.start("crash")
    try:
        b.emit("om_crash", "请查看当前项目进度")
    except Exception:
        if p.wait(timeout=8) != 78:
            raise
    assert p.wait(timeout=8) == 78
    assert stack.rows("SELECT status FROM agentevent") == [{"status": "ingress_ready"}]
    stack.start("feishu")
    wait(lambda: stack.rows("SELECT 1 FROM agentevent WHERE source='feishu'"), "replay")
    b.emit("om_crash", "请查看当前项目进度")
    b.emit("om_denied", "/status", sender="ou_stranger")
    b.current.close()
    b.reconnect()
    b.emit("om_reconnect", "/status")
    wait(lambda: b.sent, "status after reconnect")
    assert len(stack.rows("SELECT 1 FROM agentevent WHERE source='feishu'")) == 1
    assert not stack.rows("SELECT 1 FROM agentevent WHERE dedupe_key='om_denied'")
    assert len(b.sent) == 1 and b.sent[0]["receive_id"] == "oc_fixture" and "灯塔来信" in b.sent[0]["content"]
    print(
        "PASS crash rollback, listener restart, duplicate rejection, sender filter and WS reconnect",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=["recovery", "timer", "team", "context", "recurring"])
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--logs", type=Path)
    args = parser.parse_args()
    if not __debug__ or (args.case != "recovery" and not args.live):
        parser.error("Requires assertions and explicit --live for real model tests")
    if args.case == "recovery" and args.live:
        parser.error("recovery never needs a real model")
    key = (
        (os.getenv("DEEPSEEK_API_KEY") or dotenv_values(ROOT / ".env").get("DEEPSEEK_API_KEY"))
        if args.live
        else None
    )
    if args.live and (not key or not args.ledger or not args.ledger.is_absolute()):
        parser.error("Provide DeepSeek key and an absolute --ledger path")
    if args.logs:
        dest = args.logs.resolve()
        dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="always-on-") as tmp:
        meter = Meter(args.ledger or Path(tmp) / "meter.db", key)
        bridge = Bridge(meter)
        stack = Stack(Path(tmp), bridge)
        try:
            stack.start("redis")
            stack.seed()
            if args.case == "recovery":
                recovery(stack)
            elif args.case == "context":
                stack.start("api")
                code = stack.start("context").wait(timeout=240)
                print((stack.home / "context.log").read_text()[-1200:])
                assert code == 0
            else:
                from scenarios import run

                run(stack, args.case)
        finally:
            stack.close()
            bridge.close()
            print("ledger: requests, input, output, micro-CNY", meter.totals(), flush=True)
            if args.logs:
                for log in Path(tmp).glob("*.log"):
                    shutil.copyfile(log, dest / log.name)
                if stack.db.exists():
                    with sqlite3.connect(stack.db) as db, sqlite3.connect(dest / "snapshot.db") as copy:
                        db.backup(copy)


if __name__ == "__main__":
    main()
