"""Tests for the UI extras (app.extras): off-topic card, cost split, translation guard."""

from __future__ import annotations

import os
import unittest
from unittest import mock

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from app import extras  # noqa: E402
from core import intents, pipeline  # noqa: E402


class OffTopicCardTest(unittest.TestCase):
    def test_card_is_friendly_and_names_the_topics(self):
        card = extras.off_topic_html("de")
        self.assertIn("Haha, guter Versuch!", card)
        for topic in ("Franchise", "Selbstbehalt", "Spitalbeitrag"):
            self.assertIn(topic, card)
        self.assertNotIn("Keine Quelle", card)
        self.assertNotIn("Durchsucht", card)
        self.assertNotIn("belegen", card)

    def test_every_language_has_card_and_examples(self):
        for language in ("de", "fr", "it"):
            self.assertIn(language, extras.OFF_TOPIC)
            self.assertGreaterEqual(len(extras.examples(language)), 3)
        self.assertEqual(extras.examples("xx"), extras.EXAMPLES["de"])

    def test_examples_are_on_topic(self):
        for language, questions in extras.EXAMPLES.items():
            for question in questions:
                self.assertNotEqual(intents.classify(question), "off_topic", question)

    def test_unknown_language_falls_back_to_german(self):
        self.assertIn("guter Versuch", extras.off_topic_html("xx"))

    def test_barcelona_is_off_topic(self):
        result = pipeline.run("spielt barcelona morgen?")
        self.assertEqual((result["status"], result["intent"]), ("abstained", "off_topic"))


class CostSplitTest(unittest.TestCase):
    def test_calculation_from_a_real_run(self):
        result = pipeline.run("Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Was zahle ich?")
        calc = extras.calculation(result)
        self.assertIsNotNone(calc)
        self.assertEqual((calc["customer_total"], calc["insurer_total"]), (370.0, 630.0))
        bar = extras.cost_bar_html(calc)
        self.assertIn("CHF 370", bar)
        self.assertIn("CHF 630", bar)
        self.assertIn("width:37%", bar)

    def test_arguments_as_json_string(self):
        result = {
            "status": "answered",
            "citations": [{"source": "calc#1000-300"}],
            "meta": {"steps": [{"tool": "calculate_cost_share", "ok": True,
                                "arguments": '{"costs": 1000, "franchise": 300}'}]},
        }
        self.assertEqual(extras.calculation(result)["customer_total"], 370.0)

    def test_no_calculation_without_calc_source_or_for_review(self):
        steps = [{"tool": "calculate_cost_share", "ok": True, "arguments": {"costs": 1000, "franchise": 300}}]
        self.assertIsNone(extras.calculation({"status": "answered", "citations": [], "meta": {"steps": steps}}))
        self.assertIsNone(extras.calculation({"status": "needs_review", "citations": [{"source": "calc#x"}],
                                              "meta": {"steps": steps}}))

    def test_broken_arguments_do_not_crash(self):
        result = {"status": "answered", "citations": [{"source": "calc#x"}],
                  "meta": {"steps": [{"tool": "calculate_cost_share", "ok": True, "arguments": "{oops"}]}}
        self.assertIsNone(extras.calculation(result))
        result["meta"]["steps"][0]["arguments"] = {"costs": 100, "franchise": 123}  # not an allowed Franchise
        self.assertIsNone(extras.calculation(result))

    def test_steps_add_up(self):
        from tools.calculator import cost_share

        calc = cost_share(12000, 2500, franchise_used=800, selbstbehalt_used=150, hospital_days=3)
        lines = extras.steps(calc)
        self.assertIn("Spitalbeitrag", " ".join(lines))
        self.assertIn(extras.chf(calc["customer_total"]), lines[-1])
        self.assertIn("<details", extras.steps_html(calc))

    def test_labels_follow_the_language(self):
        from tools.calculator import cost_share

        calc = cost_share(1000, 300)
        for language, you, insurer, summary in (
            ("fr", "Vous payez", "Assurance", "Voici mon calcul"),
            ("it", "Lei paga", "Assicurazione", "Ecco il mio calcolo"),
            ("de", "Sie zahlen", "Versicherung", "So rechne ich"),
        ):
            with self.subTest(language=language):
                bar = extras.cost_bar_html(calc, language)
                self.assertIn(you, bar)
                self.assertIn(insurer, bar)
                details = extras.steps_html(calc, language)
                self.assertIn(summary, details)
                self.assertIn("CHF 370", extras.steps(calc, language)[-1])
        self.assertIn("Sie zahlen", extras.cost_bar_html(calc, "xx"))  # unknown language: German

    def test_chf_format(self):
        self.assertEqual(extras.chf(1234.5), "CHF 1'234.50")
        self.assertEqual(extras.chf(300), "CHF 300")

    def test_bar_keeps_both_parts_visible(self):
        bar = extras.cost_bar_html({"customer_total": 1.0, "insurer_total": 9999.0})
        self.assertIn("width:2%", bar)


class TranslationTest(unittest.TestCase):
    TEXT = "Sie zahlen CHF 370 (Franchise CHF 300 + Selbstbehalt CHF 70). Die Versicherung zahlt CHF 630."

    def test_translation_with_same_amounts_is_shown(self):
        reply = {"content": "You pay CHF 370 (deductible CHF 300 + co-payment CHF 70). The insurer pays CHF 630."}
        with mock.patch.object(extras.model, "chat", return_value=reply):
            self.assertTrue(extras.translate(self.TEXT, "en").startswith("You pay"))

    def test_changed_amount_is_rejected(self):
        reply = {"content": "You pay CHF 380 (deductible CHF 300 + co-payment CHF 70). The insurer pays CHF 630."}
        with mock.patch.object(extras.model, "chat", return_value=reply):
            self.assertIsNone(extras.translate(self.TEXT, "en"))

    def test_number_formats_may_differ(self):
        self.assertEqual(extras._numbers("CHF 1'000.50"), extras._numbers("CHF 1,000.50"))
        self.assertEqual(extras._numbers("CHF 12,50"), extras._numbers("CHF 12.50"))

    def test_failed_call_and_unknown_language(self):
        with mock.patch.object(extras.model, "chat", side_effect=RuntimeError("down")):
            self.assertIsNone(extras.translate(self.TEXT, "fr"))
        self.assertIsNone(extras.translate(self.TEXT, "xx"))


if __name__ == "__main__":
    unittest.main()


class JurySmallFixesTest(unittest.TestCase):
    """Jury simulation 05.12.: labels in the answer's language, children's cap."""

    def test_french_sources_title_and_no_german_formula(self):
        from app import streamlit_app

        calc = {"source": "calc-1", "quote": "Kosten CHF 1000: Franchise CHF 300", "location": "Rechner"}
        html = streamlit_app.sources_html([calc], "fr")
        self.assertIn("<h2>Sources</h2>", html)
        self.assertIn("Calcul", html)
        self.assertNotIn("Kosten CHF", html)
        self.assertIn("Kosten CHF", streamlit_app.sources_html([calc], "de"))

    def test_calc_source_names_children_cap(self):
        from app import streamlit_app

        for language, (_, text) in streamlit_app.CALC_SOURCE_BY_LANGUAGE.items():
            with self.subTest(language=language):
                self.assertIn("350", text)
