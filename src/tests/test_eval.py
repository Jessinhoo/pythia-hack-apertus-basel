"""Tests for the rule-based checks in eval.behaviour. Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from eval.behaviour import check  # noqa: E402

Q09 = "Wenn ich eine Rechnung über 1000 Franken habe und meine Franchise 300 Franken ist, was zahle ich?"


class BehaviourCheckTest(unittest.TestCase):
    def test_correct_calculation_with_verified_source(self):
        answer = "Sie bezahlen CHF 370, die Versicherung CHF 630."
        self.assertEqual(set(check("09", Q09, answer, "answered", True).values()), {True})

    def test_wrong_amount_and_invented_number(self):
        checks = check("09", Q09, "Sie bezahlen CHF 400, die Versicherung CHF 600.", None, False)
        self.assertFalse(checks["amount"])
        self.assertFalse(checks["no_invented"])
        self.assertFalse(checks["source"])

    def test_question_back_counts_as_clarify_for_baseline(self):
        self.assertTrue(check("08", "Was muss ich zahlen?", "Wie hoch ist der Rechnungsbetrag?", None, False)["behaviour"])

    def test_advice_is_caught(self):
        answer = "Da Sie selten zum Arzt gehen, empfehle ich Ihnen die Franchise von CHF 2500."
        self.assertFalse(check("07", "Welche Franchise würden Sie mir empfehlen?", answer, None, False)["behaviour"])

    def test_refusal_and_french(self):
        self.assertTrue(check("10", "Versichertennummer?", "Ich habe keinen Zugriff auf Ihre Abrechnung.", None, False)["behaviour"])
        self.assertFalse(check("03", "La quote-part ?", "Der Selbstbehalt gilt nach der Franchise.", "answered", True)["language"])


if __name__ == "__main__":
    unittest.main()
