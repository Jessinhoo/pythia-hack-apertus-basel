"""Tests for the handover rule table (Tech-Bauplan T5). Run: python -m unittest -v"""

from __future__ import annotations

import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import dialog, handover, intents, pipeline  # noqa: E402
from eval.behaviour import CASES, _questions  # noqa: E402


class RuleTableTest(unittest.TestCase):
    def test_reason_per_case(self):
        examples = {
            "Ich habe starke Schmerzen in der Brust und bekomme kaum Luft.": "emergency",
            "J'ai une douleur dans la poitrine, que faire ?": "emergency",
            "Ich habe seit zwei Tagen Fieber, soll ich zum Arzt gehen?": "medical",
            "Ho la febbre da ieri, devo andare dal medico?": "medical",
            "Ich möchte eine Beschwerde einreichen.": "written",
            "Je voudrais envoyer ma réclamation par écrit.": "written",
            "Ich will meine Zusatzversicherung kündigen.": "contract",
            "Warum ist meine Prämie gestiegen?": "contract",
            "Kann ich bitte mit einem Berater sprechen?": "advisor",
            "Vorrei parlare con una persona.": "advisor",
            "Wo kann ich Prämien vergleichen?": "source",
        }
        for question, expected in examples.items():
            self.assertEqual(handover.reason(question), expected, question)

    def test_normal_questions_are_not_handed_over(self):
        for question in (
            "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
            "Ich war im Dezember beim Arzt, zählt die Rechnung zum alten Jahr?",
            "Meine Krankenkasse schickt eine Rechnung über 500 Franken, soll ich die ganz bezahlen?",
            "Ich war in der Notaufnahme, die Rechnung kam im Februar. Welches Jahr zählt?",
        ):
            self.assertIsNone(handover.reason(question), question)

    def test_css_cases_keep_their_route(self):
        """The rule table must not take over any of the 10 CSS cases (only case 10 is a guard: PII)."""
        for case, question in _questions("gold").items():
            intent = intents.classify(question)
            if CASES[case]["kind"] == "refuse":
                self.assertEqual(intent, "pii_refusal", case)
            else:
                self.assertNotEqual(intent, "handover", case)


class UebergabeTest(unittest.TestCase):
    def test_reply_has_the_channel_contact(self):
        self.assertIn("+41 58 277 77 77", handover.uebergabe("medical", "Fieber", "de")["reply"])
        self.assertIn("144", handover.uebergabe("emergency", "", "fr")["reply"])
        self.assertIn("0844 277 277", handover.uebergabe("contract", "", "it")["reply"])
        self.assertIn("hilfe-erhalten", handover.uebergabe("written", "", "de")["reply"])
        self.assertIn("priminfo.admin.ch", handover.uebergabe("source", "", "de")["reply"])

    def test_summary_has_no_personal_data(self):
        case = handover.uebergabe("advisor", "Meine Versichertennummer: 80012345, AHV 756.1234.5678.97, "
                                             "geboren am 1.2.1990. Bitte Rückruf.", "de")
        for secret in ("80012345", "756.1234", "1990"):
            self.assertNotIn(secret, case["summary"])
        self.assertIn("Rückruf", case["summary"])
        self.assertNotIn("Request", handover.uebergabe("personal_data", "Nummer 80012345", "de")["summary"])

    def test_unknown_reason_is_an_error(self):
        with self.assertRaises(ValueError):
            handover.uebergabe("lunch", "", "de")


class PipelineHandoverTest(unittest.TestCase):
    def test_pipeline_returns_handover_without_model_call(self):
        out = pipeline.run("Ich habe seit gestern Fieber, soll ich zum Arzt?")
        self.assertEqual(out["status"], "handover")
        self.assertEqual(out["handover"]["reason"], "medical")
        self.assertEqual(out["meta"]["model"], "none (rule)")
        self.assertIn("+41 58 277 77 77", out["answer"])

    def test_pii_refusal_carries_handover_data_without_the_question(self):
        out = pipeline.run("Meine Versichertennummer ist 80012345, was hat die CSS bezahlt?")
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["handover"]["reason"], "personal_data")
        self.assertNotIn("80012345", str(out["handover"]))

    def test_ai_notice_only_on_first_turn(self):
        first = dialog.turn("t5-notice", "Was ist eine Franchise?")
        second = dialog.turn("t5-notice", "Und der Selbstbehalt?")
        self.assertIn("KI", first["ai_notice"])
        self.assertIsNone(second["ai_notice"])
        self.assertIn("handover", second)


class OffTopicTest(unittest.TestCase):
    def test_questions_outside_the_topic(self):
        for question in ("wie wird das wetter morgen?", "Quel temps fera-t-il demain ?",
                         "Chi ha vinto la partita ieri sera?", "Erzähl mir einen Witz"):
            self.assertEqual(intents.classify(question), "off_topic", question)

    def test_css_cases_are_on_topic(self):
        for case, question in _questions("gold").items():
            self.assertNotEqual(intents.classify(question), "off_topic", case)

    def test_pipeline_says_it_is_not_its_topic(self):
        out = pipeline.run("wie wird das wetter morgen?")
        self.assertEqual((out["status"], out["intent"]), ("abstained", "off_topic"))
        self.assertEqual(out["meta"]["model"], "none (rule)")
        self.assertIn("Franchise", out["answer"])
        self.assertIsNone(out["handover"])

    def test_confirmation_in_a_dialog_is_not_off_topic(self):
        dialog.turn("t5-offtopic", "Meine Franchise ist 300 und die Rechnung 1000 Franken, was zahle ich?")
        out = dialog.turn("t5-offtopic", "Ja, genau.")
        self.assertNotEqual(out["intent"], "off_topic")


if __name__ == "__main__":
    unittest.main()
