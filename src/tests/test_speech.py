"""Offline tests for speech.stt (no model download). Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from speech import stt


class FakeModel:
    def __init__(self, detected, probs):
        self.detected, self.probs = detected, probs

    def detect_language(self, audio):
        return self.detected, self.probs[0][1], self.probs


class LanguagePickTest(unittest.TestCase):
    def test_allowed_language_is_kept(self):
        model = FakeModel("fr", [("fr", 0.9), ("de", 0.05)])
        self.assertEqual(stt._pick_language(model, None, ["de", "fr"]), ("fr", 0.9))

    def test_dialect_misdetection_falls_back_to_allowed(self):
        # Swiss German is sometimes detected as Dutch or Luxembourgish.
        model = FakeModel("nl", [("nl", 0.5), ("lb", 0.2), ("de", 0.15), ("fr", 0.01)])
        self.assertEqual(stt._pick_language(model, None, ["de", "fr"]), ("de", 0.15))

    def test_settings_from_env(self):
        with mock.patch.dict(os.environ, {"STT_LANGUAGES": "de, fr ,it", "STT_MODEL": "x/y"}):
            self.assertEqual(stt.allowed_languages(), ["de", "fr", "it"])
            self.assertEqual(stt.model_name(), "x/y")


if __name__ == "__main__":
    unittest.main()
