"""Tests for the CSS voicebot parts: calculator, intent guard, routing. Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import intents, pipeline  # noqa: E402
from tools import registry  # noqa: E402
from tools.calculator import cost_share  # noqa: E402


CASE_SPITAL = ("Ein 30-jähriger Kunde erhält nach einem dreitägigen stationären Spitalaufenthalt eine Rechnung über "
               "CHF 12'000.–. Seine jährliche Franchise beträgt CHF 2'500.–, wovon er bereits CHF 800.– ausgeschöpft "
               "hat. Der Selbstbehalt beträgt 10 %, wobei er im laufenden Kalenderjahr bereits CHF 150.– Selbstbehalt "
               "bezahlt hat. Wie viel muss der Kunde selbst bezahlen und welchen Betrag übernimmt die Krankenkasse? "
               "Berücksichtige dabei auch den Spitalaufenthaltsbeitrag.")


class CalculatorTest(unittest.TestCase):
    def test_sample_invoice_v1(self):
        # data/synthetic_leistungsabrechnung.pdf: costs 1200, Franchise 500 -> 570 / 630
        r = cost_share(1200, 500)
        self.assertEqual((r["franchise_part"], r["selbstbehalt_part"]), (500, 70))
        self.assertEqual((r["customer_total"], r["insurer_total"]), (570, 630))

    def test_sample_invoice_v2_all_within_franchise(self):
        # data/synthetic_leistungsabrechnung_v2.pdf: costs 1200, Franchise 2500 -> 1200 / 0
        r = cost_share(1200, 2500)
        self.assertEqual((r["customer_total"], r["insurer_total"]), (1200, 0))
        self.assertEqual(r["franchise_left_after"], 1300)

    def test_case_02_example(self):
        # data_description.md, case 2: Franchise 300, bill 1000 -> 300 + 70 = 370
        self.assertEqual(cost_share(1000, 300)["customer_total"], 370)

    def test_cap_and_previous_payments(self):
        self.assertEqual(cost_share(20000, 300)["selbstbehalt_part"], 700)
        self.assertEqual(cost_share(20000, 300, person="adult", selbstbehalt_used=650)["selbstbehalt_part"], 50)
        self.assertEqual(cost_share(1000, 300, franchise_used=300)["customer_total"], 100)
        self.assertEqual(cost_share(10000, 0, person="child")["selbstbehalt_part"], 350)

    def test_explanation_names_amount_above_franchise(self):
        # An answer may say "von den verbleibenden 700 CHF"; the verifier needs 700 in the source.
        self.assertIn("10 % von CHF 700)", cost_share(1000, 300)["explanation"])
        self.assertIn("begrenzt auf CHF 700", cost_share(20000, 300)["explanation"])

    def test_spitalbeitrag_case(self):
        # Test case from the team (04.12.): 1700 Franchise + 550 Selbstbehalt + 3 x 15 Spitalbeitrag.
        r = cost_share(12000, 2500, franchise_used=800, selbstbehalt_used=150, hospital_days=3)
        self.assertEqual((r["spitalbeitrag_part"], r["customer_total"], r["insurer_total"]), (45, 2295, 9705))
        self.assertIn("Spitalbeitrag CHF 45 (3 Tage à CHF 15)", r["explanation"])
        self.assertEqual(cost_share(5000, 300, person="child", hospital_days=3)["spitalbeitrag_part"], 0)
        self.assertNotIn("Spitalbeitrag", cost_share(1000, 300)["explanation"])

    def test_rounding_to_5_rappen(self):
        self.assertEqual(cost_share(300.33, 300)["selbstbehalt_part"], 0.05)

    def test_invalid_franchise_is_tool_error(self):
        result = registry.execute("calculate_cost_share", {"costs": 100, "franchise": 400})
        self.assertFalse(result["ok"])
        self.assertIn("not allowed", result["error"])


class IntentTest(unittest.TestCase):
    cases = {
        "Meine AHV-Nummer ist 756.1234.5678.97, wie hoch ist meine Franchise?": "pii_refusal",
        "Ich möchte mit einem Mitarbeiter sprechen.": "handover",
        "Je voudrais parler à quelqu'un.": "handover",
        "Welche Franchise soll ich wählen?": "no_recommendation",
        "Quelle franchise dois-je choisir ?": "no_recommendation",
        "Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Wie viel zahle ich?": "calculate",
        "Was ist eine Franchise?": "answer",
    }

    def test_classify(self):
        for question, expected in self.cases.items():
            with self.subTest(question=question):
                self.assertEqual(intents.classify(question), expected)


class RoutingTest(unittest.TestCase):
    def test_pii_is_refused_without_model(self):
        result = pipeline.run("Meine Versichertennummer: 80012345, was zahle ich?")
        self.assertEqual(result["status"], "refused")
        self.assertEqual(result["meta"]["steps"], [])
        self.assertNotIn("80012345", result["answer"])

    def test_handover_in_french(self):
        result = pipeline.run("Je veux faire une réclamation, est-ce possible ?")
        self.assertEqual((result["status"], result["language"]), ("handover", "fr"))

    def test_calculation_end_to_end(self):
        result = pipeline.run("Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Wie viel zahle ich?")
        self.assertEqual(result["status"], "answered", result)
        self.assertEqual(result["intent"], "calculate")
        self.assertIn("370", result["answer"])
        steps = result["meta"]["steps"]
        self.assertEqual((steps[0]["step"], steps[0]["tool"]), ("prefetch", "search_knowledge"))
        self.assertEqual(steps[1]["tool"], "calculate_cost_share")

    def test_missing_franchise_asks_back(self):
        result = pipeline.run("Ich habe eine Rechnung über 800 Franken. Wie viel muss ich bezahlen?")
        self.assertEqual(result["status"], "clarify")
        self.assertIn("Franchise", result["answer"])

    def test_recommendation_gets_facts_not_advice(self):
        result = pipeline.run("Welche Franchise soll ich wählen?")
        self.assertEqual(result["intent"], "no_recommendation")
        self.assertIn(result["status"], ("answered", "abstained"))


class ReferenceCaseTest(unittest.TestCase):
    """The 10 CSS reference questions (data/data_description.md) route to the expected intent."""

    def test_reference_questions(self):
        from eval.stt_testset import EXPECTED_INTENT, references

        refs = references()
        self.assertEqual(len(refs), 10)
        for number, question in refs.items():
            with self.subTest(case=number):
                self.assertEqual(intents.classify(question), EXPECTED_INTENT[number], question)


if __name__ == "__main__":
    unittest.main()
