"""Offline budget tests. No network access or application credentials required."""

import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx
from transport import LIMIT, MODEL, RESERVE, Meter


class MeterTests(TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "ledger.db"
        self.meter = Meter(self.path, "fake")
        self.body = {"model": MODEL, "messages": [{"role": "user", "content": "synthetic"}]}

    @patch("transport.httpx.post")
    def test_invalid_requests_never_leave_loopback(self, post):
        for overrides in [
            {"model": "other"},
            {"stream": True},
            {"n": 2},
            {"tools": [{"type": "web_search"}]},
        ]:
            with self.assertRaises(ValueError):
                self.meter.complete({**self.body, **overrides})
        post.assert_not_called()
        self.assertEqual(self.meter.totals()[0], 0)

    @patch("transport.httpx.post")
    def test_ambiguous_failure_stays_reserved_across_restart(self, post):
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO requests(charge) VALUES(?)", (LIMIT - RESERVE,))
        post.side_effect = httpx.ReadTimeout("timeout")
        with self.assertRaises(httpx.ReadTimeout):
            self.meter.complete(self.body)
        self.assertEqual(self.meter.totals()[-1], LIMIT)
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            Meter(self.path, "fake").complete(self.body)
        post.assert_called_once()

    @patch("transport.httpx.post")
    def test_success_settles_at_peak_rate(self, post):
        post.return_value.json.return_value = {
            "usage": {"prompt_tokens": 40, "completion_tokens": 5},
            "choices": [{"message": {"content": "ok"}}],
        }
        self.meter.complete({**self.body, "max_tokens": 20000})
        self.assertEqual(self.meter.totals(), (1, 40, 5, 120))
        self.assertFalse(post.call_args.kwargs["follow_redirects"])
        self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 4096)

    @patch("transport.httpx.post")
    def test_invalid_usage_keeps_reservation(self, post):
        post.return_value.json.return_value = {"usage": {"prompt_tokens": -10, "completion_tokens": 0}}
        with self.assertRaises(ValueError):
            self.meter.complete(self.body)
        self.assertEqual(self.meter.totals()[-1], RESERVE)
