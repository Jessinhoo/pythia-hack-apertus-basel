"""Jury simulation 05.12. (ZH02): questions across the turn of the year get the treatment-date rule."""
import os
import unittest
from unittest import mock

from core import intents, model, pipeline

ZH02 = ("Ich hatte am 30. Dezember einen Skiunfall und war bei denen bis am 4. Januar im Spital. "
        "Wie wird das jetzt auf die 2 Jahre aufteilt, bei der Franchise und beim Selbstbehalt?")


class YearEndHintTest(unittest.TestCase):
    def test_pattern(self):
        for q in (ZH02, "I ha im Dezämber e Behandlig gha, d Rechnung esch im Januar cho. Für welches Johr zellt das?",
                  "Wenn ich übers Jahresende in Behandlung bin, was gilt?"):
            self.assertTrue(intents.YEAR_END.search(q), q)
        for q in ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
                  "Im neuen Jahr hatte ich als erstes eine Rechnung über 200 Franken, Franchise 500. Muss ich die ganz selber zahlen?"):
            self.assertFalse(intents.YEAR_END.search(q), q)

    def _system_prompt(self, question: str) -> str:
        seen = []

        def fake_chat(messages, **_):
            seen.append(messages[0]["content"])
            raise RuntimeError("stop")

        with mock.patch.dict(os.environ, {"LLM_MODE": "mock"}), mock.patch.object(model, "chat", fake_chat):
            try:
                pipeline.run(question)
            except Exception:  # noqa: BLE001 - only the prompt matters here
                pass
        return seen[0] if seen else ""

    def test_hint_only_for_year_end_explanations(self):
        self.assertIn("date of treatment", self._system_prompt(ZH02))
        self.assertNotIn("date of treatment", self._system_prompt("Was ist der Unterschied zwischen Franchise und Selbstbehalt?"))


if __name__ == "__main__":
    unittest.main()
