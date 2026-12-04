"""Tests for the fallback endpoint in core.model (no network). Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest
from unittest import mock

import requests

from core import model

ENV = {
    "LLM_MODE": "remote",
    "LLM_BASE_URL": "https://primary.example/v1", "LLM_API_KEY": "p-key", "LLM_NAME": "primary-70b",
    "FALLBACK_BASE_URL": "https://fallback.example/v1", "FALLBACK_API_KEY": "f-key", "FALLBACK_NAME": "fallback-70b",
}


def _ok(content: str) -> mock.Mock:
    response = mock.Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"choices": [{"message": {"content": content}}]}
    return response


class FallbackTest(unittest.TestCase):
    def setUp(self):
        model._primary_down_until = 0.0

    def test_primary_answers(self):
        with mock.patch.dict(os.environ, ENV), mock.patch.object(model.requests, "post", return_value=_ok("hi")) as post:
            self.assertEqual(model.chat([{"role": "user", "content": "x"}])["content"], "hi")
        self.assertEqual(post.call_count, 1)
        self.assertEqual(post.call_args.kwargs["json"]["model"], "primary-70b")
        self.assertEqual(post.call_args.kwargs["timeout"], 30.0)
        self.assertEqual(model.last_served(), "primary")

    def test_timeout_goes_to_fallback_and_primary_rests(self):
        calls = []

        def post(url, **kwargs):
            calls.append((url, kwargs["json"]["model"]))
            if url.startswith("https://primary"):
                raise requests.Timeout("slow")
            return _ok("from fallback")

        with mock.patch.dict(os.environ, ENV), mock.patch.object(model.requests, "post", side_effect=post):
            self.assertEqual(model.chat([{"role": "user", "content": "x"}])["content"], "from fallback")
            self.assertEqual(model.last_served(), "fallback")
            model.chat([{"role": "user", "content": "y"}])  # primary is resting: straight to the fallback
        self.assertEqual([c[1] for c in calls], ["primary-70b", "fallback-70b", "fallback-70b"])

    def test_http_error_goes_to_fallback(self):
        bad = mock.Mock()
        bad.raise_for_status.side_effect = requests.HTTPError("400")
        with mock.patch.dict(os.environ, ENV), mock.patch.object(model.requests, "post", side_effect=[bad, _ok("ok")]):
            self.assertEqual(model.chat([{"role": "user", "content": "x"}])["content"], "ok")

    def test_without_fallback_errors_still_raise(self):
        env = {k: v for k, v in ENV.items() if not k.startswith("FALLBACK")}
        with mock.patch.dict(os.environ, env), mock.patch.dict(os.environ, {"FALLBACK_BASE_URL": ""}), \
                mock.patch.object(model.requests, "post", side_effect=requests.Timeout("slow")):
            with self.assertRaises(requests.Timeout):
                model.chat([{"role": "user", "content": "x"}])


if __name__ == "__main__":
    unittest.main()
