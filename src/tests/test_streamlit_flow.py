"""Streamlit flows of JE2 with AppTest (mock backend, no audio model). Run: python -m pytest -q"""

from __future__ import annotations

import os
import unittest
from pathlib import Path

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover - streamlit is in requirements.txt
    AppTest = None

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
HEARD = {"text": "Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Wie viel muss ich zahlen?",
         "text_raw": "Ich habe eine Rechnung über tausend Franken und eine Franchise von dreihundert. "
                     "Wie viel muss ich zahlen?",
         "language": "de", "latency_ms": 6200, "model": "/models/flix-swissgerman-full-ct2"}

HEARD_FR = {"text": "J'ai une facture de 1000 francs et une franchise de 300. Combien dois-je payer ?",
            "language": "fr", "latency_ms": 2100, "model": "deepdml/faster-whisper-large-v3-turbo-ct2"}


@unittest.skipIf(AppTest is None, "streamlit testing not available")
class StreamlitFlowTest(unittest.TestCase):
    def _app(self) -> "AppTest":
        return AppTest.from_file(APP, default_timeout=60)

    def _html(self, at) -> str:
        return " ".join(str(getattr(element, "body", "")) for element in at.get("html"))

    def test_spoken_amount_waits_for_yes(self):
        at = self._app()
        at.session_state["transcript"] = dict(HEARD)
        at.run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["result"])  # nothing computed yet
        self.assertIn("Ich habe verstanden: Rechnung 1&#x27;000 Franken, Franchise 300 Franken. Stimmt das?", self._html(at))
        self.assertIn("Erkannt mit Flix (Schweizerdeutsch) in 6.2 s · Zahlwörter in Ziffern umgewandelt",
                      self._html(at))
        at.button(key="amount_yes").click().run()
        self.assertEqual(at.session_state["result"]["status"], "answered")
        self.assertIn("370", at.session_state["result"]["answer"])
        page = self._html(at)
        self.assertIn("<strong>Berechnung</strong>", page)  # not the internal "calc"
        self.assertNotIn("<strong>calc</strong>", page)
        self.assertIn("KI-Assistenten", page)

    def test_no_asks_for_a_correction(self):
        at = self._app()
        at.session_state["transcript"] = dict(HEARD)
        at.run()
        at.button(key="amount_no").click().run()
        self.assertIsNone(at.session_state["result"])
        self.assertIn("Korrigieren Sie den Betrag", self._html(at))
        at.text_area(key="question").set_value("Rechnung 1200 Franken, Franchise 300, was zahle ich?")
        at.button(key="ask").click().run()  # typed: no second read-back
        self.assertEqual(at.session_state["result"]["status"], "answered")
        self.assertNotIn("Korrigieren Sie den Betrag", self._html(at))

    def test_french_question_gets_french_read_back_and_buttons(self):
        at = self._app()
        at.session_state["transcript"] = dict(HEARD_FR)
        at.run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["result"])
        self.assertIn("compris : facture 1&#x27;000 francs, franchise 300 francs. Est-ce correct ?", self._html(at))  # ' is escaped
        self.assertEqual(at.button(key="amount_yes").label, "Oui, calculer")
        self.assertEqual(at.button(key="amount_no").label, "Non, corriger")
        at.button(key="amount_no").click().run()
        self.assertIn("Corrigez le montant", self._html(at))
        self.assertNotIn("Korrigieren Sie den Betrag", self._html(at))

    def test_french_yes_computes(self):
        at = self._app()
        at.session_state["transcript"] = dict(HEARD_FR)
        at.run()
        at.button(key="amount_yes").click().run()
        self.assertEqual(at.session_state["result"]["status"], "answered")
        self.assertIn("370", at.session_state["result"]["answer"])

    def test_typed_question_is_answered_without_read_back(self):
        at = self._app()
        at.run()
        at.text_area(key="question").set_value("Rechnung 1000 Franken, Franchise 300, was zahle ich?")
        at.button(key="ask").click().run()
        self.assertEqual(at.session_state["result"]["status"], "answered")
        self.assertNotIn("Stimmt das?", self._html(at))

    def test_evaluation_view(self):
        at = self._app()
        at.query_params["view"] = "evaluation"
        at.run()
        self.assertFalse(at.exception)
        page = self._html(at)
        self.assertIn("Spracherkennung pro Dialekt", page)
        self.assertIn("Art. 24d URG", page)
        self.assertEqual(len(at.text_area), 0)  # the question card is not drawn


if __name__ == "__main__":
    unittest.main()
