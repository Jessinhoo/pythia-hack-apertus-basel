"""Offline tests for speech.stt (no model download). Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest
from pathlib import Path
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


class NumberWordsTest(unittest.TestCase):
    """German transcripts get digits (speech.numbers); the model's own text stays in text_raw."""

    def _run(self, language, spoken):
        class Segment:
            text = spoken

        class Info:
            duration = 2.0

        class Model:
            def transcribe(self, audio, **kwargs):
                return [Segment()], Info()

        with mock.patch.object(stt, "_load", return_value=Model()), mock.patch.object(stt, "_decode"):
            return stt.transcribe("x.wav", language=language)

    def test_german_number_words_become_digits(self):
        out = self._run("de", "Ich habe eine Rechnung über dreihundert Franken.")
        self.assertEqual(out["text"], "Ich habe eine Rechnung über 300 Franken.")
        self.assertEqual(out["text_raw"], "Ich habe eine Rechnung über dreihundert Franken.")

    def test_french_text_is_unchanged(self):
        out = self._run("fr", "J'ai une facture de trois cents francs.")
        self.assertEqual(out["text"], out["text_raw"])


class TranscribeBytesTest(unittest.TestCase):
    def test_bytes_go_to_a_temp_file_that_is_removed(self):
        seen = {}

        def fake(path, language=None):
            seen["path"], seen["exists"] = path, os.path.exists(path)
            return {"text": "Was ist die Franchise?", "language": "de"}

        with mock.patch.object(stt, "transcribe", side_effect=fake):
            out = stt.transcribe_bytes(b"RIFFdata", "m4a")
        self.assertEqual(out["text"], "Was ist die Franchise?")
        self.assertTrue(seen["exists"] and seen["path"].endswith(".m4a"))
        self.assertFalse(os.path.exists(seen["path"]))

    def test_rejects_empty_large_and_unknown_input(self):
        with self.assertRaises(ValueError):
            stt.transcribe_bytes(b"")
        with self.assertRaises(ValueError):
            stt.transcribe_bytes(b"x" * (stt.MAX_AUDIO_BYTES + 1))
        with self.assertRaises(ValueError):
            stt.transcribe_bytes(b"x", ".exe")

    def test_real_case_audio_is_understood(self):
        audio = Path(__file__).resolve().parents[2] / "data" / "01_basel_frage01.wav"
        if not audio.exists() or not os.getenv("RUN_STT_MODEL"):
            self.skipTest("set RUN_STT_MODEL=1 to run Whisper on a case audio")
        out = stt.transcribe_bytes(audio.read_bytes(), ".wav")
        self.assertIn("franchise", out["text"].lower())


if __name__ == "__main__":
    unittest.main()
