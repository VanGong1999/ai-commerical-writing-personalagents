"""Offline transport checks. The parent transport is replaced before use."""
import asyncio
from pathlib import Path
import runpy
import sqlite3
import unittest
from unittest.mock import patch

import httpx

evaluation = runpy.run_path(str(Path(__file__).with_name("deepseek-personal-intents.py")))


class BudgetTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE attempts(scenario TEXT,status INTEGER,input INTEGER,output INTEGER)")
        self.transport = evaluation["BudgetTransport"](self.db)

    def send(self, **changes):
        payload = dict(model=evaluation["MODEL"], max_tokens=1024, thinking={"type": "disabled"})
        payload.update(changes)
        req = httpx.Request("POST", evaluation["BASE"] + "/chat/completions", json=payload)
        return asyncio.run(self.transport.handle_async_request(req))

    @patch.object(httpx.AsyncHTTPTransport, "handle_async_request")
    def test_refuses_unbudgeted_requests(self, send):
        for change in (dict(model="alternate"), dict(stream=True), dict(n=2),
                       dict(max_tokens=1025), dict(messages=["x" * 120000])):
            with self.assertRaisesRegex(RuntimeError, "outside"):
                self.send(**change)
        send.assert_not_called()
        self.assertEqual(self.db.execute("SELECT count(*) FROM attempts").fetchone()[0], 0)

    @patch.object(httpx.AsyncHTTPTransport, "handle_async_request")
    def test_timeouts_and_restarts_share_cap_and_success_records_usage(self, send):
        send.side_effect = [httpx.ReadTimeout("simulated")] * 7 + [
            httpx.Response(200, json={"usage": {"prompt_tokens": 50, "completion_tokens": 4}})]
        for _ in range(7):
            with self.assertRaises(httpx.ReadTimeout):
                self.send()
        self.send()
        self.transport = evaluation["BudgetTransport"](self.db)
        with self.assertRaisesRegex(RuntimeError, "hard limit"):
            self.send()
        self.assertEqual(send.call_count, 8)
        self.assertEqual(self.db.execute(
            "SELECT count(*),sum(input),sum(output) FROM attempts").fetchone(), (8, 50, 4))


if __name__ == "__main__":
    unittest.main()
