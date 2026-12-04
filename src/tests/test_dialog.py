"""Tests for the dialog manager (T3) and the wording-free audit log. Run: python -m unittest -v"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import dialog, pipeline  # noqa: E402

AUDIT_KEYS = {"ts", "run_id", "intent", "status", "handover_reason", "language", "sources", "verification", "steps",
              "backend", "model", "latency_ms"}


class _AuditFile:
    """Point AUDIT_LOG to a temporary file for one test."""

    def __enter__(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "audit.jsonl"
        self._env = mock.patch.dict(os.environ, {"AUDIT_LOG": str(self.path)})
        self._env.start()
        return self

    def __exit__(self, *exc):
        self._env.stop()
        self._dir.cleanup()

    def text(self) -> str:
        return self.path.read_text(encoding="utf-8") if self.path.exists() else ""

    def records(self) -> list[dict]:
        return [json.loads(line) for line in self.text().splitlines()]


class AuditLogTest(unittest.TestCase):
    def test_question_and_answer_never_logged(self):
        question = "Wie hoch ist der Selbstbehalt Zebrastreifen-Marker?"
        with _AuditFile() as audit:
            result = pipeline.run(question)
            pipeline.run("Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Wie viel zahle ich?")
            text = audit.text()
            records = audit.records()
        self.assertNotIn("Zebrastreifen", text)
        self.assertNotIn(result["answer"], text)
        self.assertNotIn("arguments", text)
        self.assertNotIn("quote", text)
        self.assertEqual(len(records), 2)
        for record in records:
            self.assertEqual(set(record), AUDIT_KEYS)
        # Prefetch search in code, then the (mock) model's own search.
        self.assertEqual(records[0]["steps"], [{"tool": "search_knowledge", "ok": True}] * 2)
        self.assertIn("calc", records[1]["sources"])
        self.assertFalse([s for s in records[1]["sources"] if s.startswith("calc#")])  # calc ids carry the amounts
        self.assertIsInstance(records[0]["verification"]["failures"], int)

    def test_pii_question_not_logged(self):
        with _AuditFile() as audit:
            pipeline.run("Meine AHV-Nummer ist 756.1234.5678.97, wie hoch ist meine Franchise?")
            text = audit.text()
        self.assertNotIn("756.1234", text)
        self.assertIn('"status": "refused"', text)


class DialogTest(unittest.TestCase):
    def setUp(self):
        dialog._SESSIONS.clear()

    def test_german_three_turns_with_correction(self):
        first = dialog.turn("s-de", "Ich habe eine Rechnung über 1000 Franken bekommen. Wie viel muss ich zahlen?")
        self.assertEqual(first["status"], "clarify")
        self.assertEqual(first["answer"].count("?"), 1)
        self.assertIn("Franchise", first["answer"])
        self.assertIn("1000", first["answer"])
        self.assertEqual(first["slots"]["costs"], 1000)
        self.assertFalse(first["needs_confirmation"])

        second = dialog.turn("s-de", "Meine Franchise ist 500.")
        self.assertEqual(second["status"], "clarify")
        self.assertTrue(second["needs_confirmation"])
        self.assertIn("Ich habe verstanden: Franchise CHF 500, Rechnung CHF 1000", second["answer"])
        self.assertTrue(second["answer"].endswith("stimmt das?"))

        third = dialog.turn("s-de", "Nein, 300.")
        self.assertEqual(third["status"], "answered", third)
        self.assertEqual(third["slots"]["franchise"], 300)
        self.assertIn("CHF 370", third["answer"])
        self.assertTrue(third["verification"]["passed"])
        self.assertTrue(third["citations"][0]["source"].startswith("calc#"))
        self.assertEqual(third["meta"]["steps"][0]["tool"], "calculate_cost_share")
        self.assertFalse(third["needs_confirmation"])
        self.assertEqual(third["session_id"], "s-de")

    def test_french_dialog_confirmed_with_oui(self):
        first = dialog.turn("s-fr", "J'ai reçu une facture de 1000 francs. Combien dois-je payer ?")
        self.assertEqual((first["status"], first["language"]), ("clarify", "fr"))
        self.assertIn("franchise", first["answer"])
        second = dialog.turn("s-fr", "Ma franchise est de 500.")
        self.assertTrue(second["needs_confirmation"])
        self.assertIn("est-ce correct ?", second["answer"])
        third = dialog.turn("s-fr", "Oui.")
        self.assertEqual((third["status"], third["language"]), ("answered", "fr"), third)
        self.assertIn("Vous payez CHF 550", third["answer"])
        self.assertTrue(third["verification"]["passed"], third["verification"])

    def test_case_08_without_numbers_asks_one_slot(self):
        text = ("Ich habe gerade eine Rechnung bekommen und möchte wissen, wie viel ich davon selber zahlen muss. "
                "Ich kenne aber den Unterschied zwischen Franchise und Selbstbehalt nicht so gut. "
                "Können Sie mir sagen, was ich bezahlen muss?")
        result = dialog.turn("s-8", text)
        self.assertEqual(result["status"], "clarify")
        self.assertEqual(result["answer"].count("?"), 1)
        self.assertIn("Rechnungsbetrag", result["answer"])
        self.assertNotIn("CHF", result["answer"])  # no individual amount claimed
        self.assertEqual(result["meta"]["steps"], [])

    def test_all_values_at_once_then_yes(self):
        first = dialog.turn("s-all", "Rechnung 1000 Franken, Franchise 300, wie viel muss ich zahlen?")
        self.assertTrue(first["needs_confirmation"])
        self.assertEqual(dialog.turn("s-all", "Ja, stimmt.")["status"], "answered")

    def test_already_paid_franchise_is_used(self):
        dialog.turn("s-used", "Rechnung 1000 Franken, Franchise 300, wie viel muss ich zahlen?")
        result = dialog.turn("s-used", "Nein, ich habe dieses Jahr schon 300 Franken bezahlt.")
        self.assertEqual(result["slots"]["franchise_used"], 300)
        self.assertIn("CHF 100", result["answer"])  # only 10 % of 1000

    def test_spital_case_reads_paid_amounts_and_days(self):
        from tests.test_voicebot import CASE_SPITAL
        first = dialog.turn("s-spital", CASE_SPITAL)
        self.assertTrue(first["needs_confirmation"])
        self.assertEqual((first["slots"]["franchise_used"], first["slots"]["selbstbehalt_used"]), (800, 150))
        self.assertEqual(first["slots"]["hospital_days"], 3)
        self.assertIn("3 Tage im Spital", first["answer"])
        result = dialog.turn("s-spital", "Ja")
        self.assertEqual(result["status"], "answered", result)
        self.assertIn("Sie bezahlen CHF 2295, die Versicherung CHF 9705", result["answer"])
        self.assertTrue(result["verification"]["passed"])

    def test_italian_hospital_case(self):
        # Tim's browser test 04.12.: the pipeline answered CHF 430 (only the Selbstbehalt) as verified.
        text = ("Sono stato ricoverato in ospedale per quattro giorni. La fattura ammonta a 5'800 franchi "
                "e la mia franchigia è di 1'500 franchi. Quanto devo pagare?")
        first = dialog.turn("s-it", text)
        self.assertEqual((first["language"], first["slots"]["hospital_days"]), ("it", 4))
        self.assertTrue(first["answer"].endswith("è corretto?"))
        result = dialog.turn("s-it", "Sì")
        self.assertEqual((result["status"], result["language"]), ("answered", "it"), result)
        self.assertIn("Lei paga CHF 1990", result["answer"])
        self.assertIn("l'assicurazione CHF 3810", result["answer"])
        self.assertTrue(result["verification"]["passed"])

    def test_invalid_franchise_is_asked_again(self):
        result = dialog.turn("s-bad", "Rechnung 1000 Franken und Franchise 400, wie viel muss ich zahlen?")
        self.assertEqual(result["status"], "clarify")
        self.assertIn("300, 500", result["answer"])
        self.assertIsNone(result["slots"]["franchise"])

    def test_pii_mid_dialog_is_refused_and_not_logged(self):
        with _AuditFile() as audit:
            dialog.turn("s-pii", "Ich habe eine Rechnung über 1000 Franken. Wie viel muss ich zahlen?")
            refused = dialog.turn("s-pii", "Meine Versichertennummer: 80012345, die Franchise 500.")
            records = audit.records()
            text = audit.text()
        self.assertEqual(refused["status"], "refused")
        self.assertIsNone(refused["slots"]["franchise"])  # nothing taken from a refused turn
        self.assertEqual(refused["slots"]["costs"], 1000)
        self.assertNotIn("80012345", text)
        self.assertNotIn("slots", text)
        self.assertNotIn("1000", "".join(json.dumps(r["sources"]) + json.dumps(r["steps"]) for r in records))
        for record in records:
            self.assertEqual(set(record), AUDIT_KEYS)

    def test_general_question_goes_to_pipeline(self):
        result = dialog.turn("s-rag", "Was ist eine Franchise?")
        self.assertEqual(result["intent"], "answer")
        self.assertEqual(result["meta"]["steps"][0]["tool"], "search_knowledge")
        self.assertIn("session_id", result)

    def test_side_question_keeps_slots(self):
        dialog.turn("s-side", "Ich habe eine Rechnung über 1000 Franken. Wie viel muss ich zahlen?")
        side = dialog.turn("s-side", "Was ist ein Selbstbehalt?")
        self.assertEqual(side["meta"]["steps"][0]["tool"], "search_knowledge")
        self.assertEqual(side["slots"]["costs"], 1000)
        self.assertTrue(dialog.turn("s-side", "500")["needs_confirmation"])

    def test_handover_and_recommendation_unchanged(self):
        self.assertEqual(dialog.turn("s-h", "Ich möchte mit einem Mitarbeiter sprechen.")["status"], "handover")
        self.assertEqual(dialog.turn("s-r", "Welche Franchise soll ich wählen?")["intent"], "no_recommendation")


class RoutingTest(unittest.TestCase):
    def test_percent_is_not_a_franchise(self):
        found, _ = dialog.extract("après la franchise, il faut encore payer 10% de quote-part")
        self.assertNotIn("franchise", found)
        found, _ = dialog.extract("Franchise 10 Prozent")
        self.assertNotIn("franchise", found)
        self.assertEqual(dialog.extract("franchise 1500, facture 2000")[0]["franchise"], 1500)

    def test_rule_question_without_amount_goes_to_pipeline(self):
        text = ("Meine Franchise habe ich schon erreicht. Jetzt habe ich noch eine Rechnung bekommen. Muss ich die "
                "Rechnung selber zahlen? Und gibt es eine Grenze, wie viel Selbstbehalt ich im Jahr zahlen muss?")
        with mock.patch("core.pipeline.run", return_value={"status": "answered", "answer": "x"}) as run:
            dialog.turn("rule-q", text)
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
