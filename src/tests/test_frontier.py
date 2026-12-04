"""Offline tests for the frontier benchmark (no network, no key). Run: python -m unittest -v"""

from __future__ import annotations

import os
import sys
import types
import unittest
from unittest import mock

from core import model
from eval import behaviour


class FakeMessages:
    def __init__(self, sink):
        self.sink = sink

    def create(self, **request):
        self.sink.update(request)
        block = types.SimpleNamespace(type="text", text="Sie zahlen CHF 530.")
        usage = types.SimpleNamespace(input_tokens=40, output_tokens=12)
        return types.SimpleNamespace(content=[block], usage=usage, model=request["model"])


def fake_sdk(sink):
    client = types.SimpleNamespace(messages=FakeMessages(sink))
    return types.SimpleNamespace(Anthropic=lambda **kwargs: client)


class ChatFrontierTest(unittest.TestCase):
    def test_system_message_becomes_system_field(self):
        sink = {}
        with mock.patch.dict(sys.modules, {"anthropic": fake_sdk(sink)}), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test", "BENCH_CLAUDE_MODEL": "claude-x"}):
            out = model.chat_frontier([{"role": "system", "content": "Kurz."}, {"role": "user", "content": "Frage"}])
        self.assertEqual(sink["system"], "Kurz.")
        self.assertEqual(sink["messages"], [{"role": "user", "content": "Frage"}])
        self.assertEqual(sink["model"], "claude-x")
        self.assertEqual(out["content"], "Sie zahlen CHF 530.")
        self.assertEqual(out["usage"], {"input_tokens": 40, "output_tokens": 12})

    def test_missing_key_is_a_clear_error(self):
        with mock.patch.dict(sys.modules, {"anthropic": fake_sdk({})}), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                model.chat_frontier([{"role": "user", "content": "Frage"}])

    def test_product_path_never_calls_claude(self):
        # Only eval.behaviour may use the frontier model (T6: evaluation only).
        from pathlib import Path

        src = Path(__file__).resolve().parents[1]
        users = [p for p in src.rglob("*.py") if "chat_frontier" in p.read_text(encoding="utf-8")
                 and "tests" not in p.parts]
        self.assertEqual(sorted(p.relative_to(src).as_posix() for p in users),
                         ["core/model.py", "eval/behaviour.py"])


class ExtraWaitTest(unittest.TestCase):
    def test_percent_of_the_faster_system(self):
        self.assertEqual(behaviour.extra_wait({"baseline": 6.0, "claude": 4.0}), 50)
        self.assertEqual(behaviour.extra_wait({"baseline": 3.0, "claude": 4.0}), -25)
        self.assertIsNone(behaviour.extra_wait({"baseline": 6.0}))


if __name__ == "__main__":
    unittest.main()
