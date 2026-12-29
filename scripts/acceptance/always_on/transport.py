"""Loopback Feishu protocol fixture and metered DeepSeek transport for isolated runs."""

import json
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from queue import Queue
from urllib.parse import urlsplit

import httpx
from lark_oapi.ws.pb.pbbp2_pb2 import Frame
from websockets.sync.server import serve

MODEL = "deepseek-flash"
# Reserve a full 1M input + 4096 output at peak prices before each network attempt.
# Persist even failed/ambiguous attempts. Never store prompts or keys in the ledger.
RESERVE = 2_032_768
LIMIT = 90_000_000  # micro-CNY, leaving headroom below the 100 CNY ceiling


def wait(probe, label, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if value := probe():
            return value
        time.sleep(0.2)
    raise TimeoutError(label)


class Meter:
    def __init__(self, path, key):
        self.key = key
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS requests(
                id INTEGER PRIMARY KEY, charge INTEGER NOT NULL, input INTEGER, output INTEGER, status INTEGER)""")

    def complete(self, payload):
        if (
            not self.key
            or payload.get("model") != MODEL
            or payload.get("stream")
            or payload.get("n", 1) != 1
            or len(json.dumps(payload).encode()) > 500_000
            or any(t.get("type") != "function" for t in payload.get("tools", []))
        ):
            raise ValueError("model request rejected")
        body = {
            k: payload[k]
            for k in ("model", "messages", "tools", "temperature", "tool_choice")
            if k in payload
        }
        body.update(max_tokens=min(4096, int(payload.get("max_tokens", 4096))), thinking={"type": "disabled"})
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            used = db.execute("SELECT coalesce(sum(charge),0) FROM requests").fetchone()[0]
            if used + RESERVE > LIMIT:
                raise ValueError("budget exhausted")
            rid = db.execute("INSERT INTO requests(charge) VALUES(?)", (RESERVE,)).lastrowid
        response = httpx.post(
            "https://api.deepseek.com/chat/completions",
            json=body,
            timeout=80,
            headers={"Authorization": "Bearer " + self.key},
            follow_redirects=False,
        )
        if not response.is_success:
            print("upstream HTTP", rid, response.status_code, flush=True)
        response.raise_for_status()
        data = response.json()
        usage = data["usage"]
        i, o = usage["prompt_tokens"], usage["completion_tokens"]
        if type(i) is not int or type(o) is not int or min(i, o) < 0:
            raise ValueError("invalid receipt")
        with sqlite3.connect(self.path) as db:
            db.execute(
                "UPDATE requests SET input=?,output=?,charge=?,status=200 WHERE id=?",
                (i, o, 2 * i + 8 * o, rid),
            )
        calls = data["choices"][0]["message"].get("tool_calls") or []
        print("model", rid, i, o, [c["function"]["name"] for c in calls], flush=True)
        return data

    def totals(self):
        with sqlite3.connect(self.path) as db:
            return db.execute("SELECT count(*),sum(input),sum(output),sum(charge) FROM requests").fetchone()


class Bridge:
    def __init__(self, meter):
        self.token = secrets.token_hex(32)
        self.sockets = Queue()
        self.sent = []
        self.accepted = {}
        self.drop_once = False
        self.meter = meter
        self.ws = serve(self.connected, "127.0.0.1", 0)
        self.current = None
        owner = self

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                try:
                    size = int(self.headers.get("content-length", 0))
                    if not 0 < size < 800000:
                        raise ValueError("invalid body")
                    path = urlsplit(self.path).path
                    request = json.loads(self.rfile.read(size))
                    if (
                        path == "/chat/completions"
                        and self.headers.get("Authorization") != "Bearer " + owner.token
                    ):
                        return self.send_error(403)
                    data = json.dumps(owner.post(path, request), ensure_ascii=False).encode()
                except Exception as e:
                    print("bridge rejected", type(e).__name__, self.path.split("?")[0], flush=True)
                    return self.send_error(400)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except ConnectionError:
                    pass  # A crash or intentional API restart may close the loopback connection.

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
        self.http.daemon_threads = False
        self.url = "http://127.0.0.1:%d" % self.http.server_port
        for server in (self.ws, self.http):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def connected(self, sock):
        self.sockets.put(sock)
        while sock.close_code is None:
            threading.Event().wait(0.1)

    def reconnect(self, timeout=20):
        self.current = self.sockets.get(timeout=timeout)

    def post(self, path, request):
        if path == "/callback/ws/endpoint":
            url = "ws://127.0.0.1:%d/?device_id=isolated&service_id=1" % self.ws.socket.getsockname()[1]
            return {
                "code": 0,
                "data": {
                    "URL": url,
                    "ClientConfig": {
                        "ReconnectCount": 8,
                        "ReconnectInterval": 1,
                        "ReconnectNonce": 0,
                        "PingInterval": 60,
                    },
                },
            }
        if path.startswith("/open-apis/auth/"):
            return {
                "code": 0,
                "expire": 7200,
                "tenant_access_token": "isolated",
                "app_access_token": "isolated",
            }
        if path == "/open-apis/im/v1/messages":
            self.sent.append(request)
            key = request.get("uuid") or secrets.token_hex(10)
            receipt = self.accepted.setdefault(key, "om_local_" + str(len(self.sent)))
            if self.drop_once and request.get("uuid"):
                self.drop_once = False
                return {"code": 999, "msg": "simulated missing acknowledgment"}
            return {"code": 0, "msg": "success", "data": {"message_id": receipt}}
        if path == "/chat/completions":
            return self.meter.complete(request)
        raise ValueError("unknown route")

    def emit(self, identity, text, *, chat="oc_fixture", sender="ou_fixture", card=None):
        event = {
            "sender": {"sender_id": {"open_id": sender}, "sender_type": "user"},
            "message": {
                "message_id": identity,
                "content": json.dumps({"text": text}),
                "message_type": "text",
                "chat_id": chat,
                "chat_type": "p2p",
            },
        }
        if card:
            event = {
                "action": {"value": card},
                "context": {"open_chat_id": chat},
                "operator": {"open_id": sender},
            }
        payload = {
            "schema": "2.0",
            "header": {
                "event_id": identity,
                "app_id": "fixture",
                "event_type": "card.action.trigger" if card else "im.message.receive_v1",
            },
            "event": event,
        }
        frame = Frame()
        frame.SeqID = frame.LogID = frame.service = frame.method = 1
        for name, value in dict(
            type="event", message_id=identity, trace_id=identity, sum="1", seq="0"
        ).items():
            h = frame.headers.add()
            h.key, h.value = name, value
        frame.payload = json.dumps(payload).encode()
        self.current.send(frame.SerializeToString())
        while True:
            ack = Frame()
            ack.ParseFromString(self.current.recv(timeout=10))
            if ack.method == 1:
                assert json.loads(ack.payload)["code"] == 200
                return

    def close(self):
        self.ws.shutdown()
        self.http.shutdown()
        self.http.server_close()
