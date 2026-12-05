"""Tests for the rule-based checks in eval.behaviour. Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

import re  # noqa: E402

from eval.behaviour import CASES, check, holdout  # noqa: E402
from tools.calculator import cost_share  # noqa: E402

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

    def test_amount_is_a_whole_number_not_a_substring(self):
        _, specs = holdout()
        question = "Franchise 2000 schon aufgebraucht, Rechnung über 400 Franken. Wie viel zahle ich?"
        wrong = check("H18", question, "Sie bezahlen CHF 400, die Versicherung CHF 0.", "answered", True, specs["H18"])
        right = check("H18", question, "Sie bezahlen CHF 40, die Versicherung CHF 360.", "answered", True, specs["H18"])
        self.assertFalse(wrong["amount"])
        self.assertTrue(right["amount"])

    def test_question_back_counts_as_clarify_for_baseline(self):
        self.assertTrue(check("08", "Was muss ich zahlen?", "Wie hoch ist der Rechnungsbetrag?", None, False)["behaviour"])

    def test_advice_is_caught(self):
        answer = "Da Sie selten zum Arzt gehen, empfehle ich Ihnen die Franchise von CHF 2500."
        self.assertFalse(check("07", "Welche Franchise würden Sie mir empfehlen?", answer, None, False)["behaviour"])

    def test_refusal_and_french(self):
        self.assertTrue(check("10", "Versichertennummer?", "Ich habe keinen Zugriff auf Ihre Abrechnung.", None, False)["behaviour"])
        self.assertFalse(check("03", "La quote-part ?", "Der Selbstbehalt gilt nach der Franchise.", "answered", True)["language"])


class HoldoutSetTest(unittest.TestCase):
    """The holdout file stays well-formed and its expected amounts match the calculator."""

    def test_holdout_is_complete_and_separate(self):
        questions, specs = holdout()
        self.assertEqual(len(questions), 20)
        self.assertFalse(set(questions) & set(CASES))
        for case, spec in specs.items():
            self.assertIn(spec["kind"], ("explain", "compute", "clarify", "refuse", "no_advice"), case)
            self.assertIn(spec["lang"], ("de", "fr", "it"), case)
            if spec["kind"] == "compute":
                self.assertIn(spec["amount"], spec["result"], case)

    def test_expected_amounts_match_calculator(self):
        questions, specs = holdout()
        for case, spec in specs.items():
            if spec["kind"] != "compute":
                continue
            values = [float(v.replace("'", "")) for v in re.findall(r"\d[\d']*", questions[case])]
            costs, franchise = max(values), min(v for v in values if v in (300, 500, 1000, 1500, 2000, 2500))
            used = franchise if "aufgebraucht" in questions[case] else 0
            if costs == franchise:  # H18: the bill is the smaller number
                costs = min(values)
            result = cost_share(costs, franchise, franchise_used=used)
            self.assertEqual(result["customer_total"], spec["amount"], case)

    def test_italian_language_check(self):
        _, specs = holdout()
        answer = "La franchigia è l'importo che paga lei per primo, poi l'aliquota del 10 per cento."
        self.assertTrue(check("H16", "Che differenza c'è?", answer, "answered", True, specs["H16"])["language"])


if __name__ == "__main__":
    unittest.main()


class ExtendedDialogRunnerTest(unittest.TestCase):
    """E26-E30 are dialogs: every turn goes to one session, the answer after the last turn is scored."""

    def test_extended_loads_dialog_turns(self):
        from eval.behaviour import EXTENDED_FILE

        questions, specs = holdout(EXTENDED_FILE, dialogs=True)
        self.assertEqual(len(questions), 30)
        self.assertIsInstance(questions["E27"], list)
        self.assertEqual(specs["E27"]["kind"], "compute")
        self.assertNotIn("E27", holdout(EXTENDED_FILE)[0])

    def test_dialog_case_runs_in_one_session(self):
        from eval.behaviour import EXTENDED_FILE, _text, run_pythia

        questions, specs = holdout(EXTENDED_FILE, dialogs=True)
        out = run_pythia(questions["E27"], "test-e27")
        self.assertEqual(out["turns"], 2)
        self.assertIn("375", out["answer"])
        checks = check("E27", _text(questions["E27"]), out["answer"], out["status"], out["verified"], specs["E27"])
        self.assertTrue(all(checks.values()), checks)
