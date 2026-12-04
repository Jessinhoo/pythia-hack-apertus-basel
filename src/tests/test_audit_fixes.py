"""Fixes from Jack's audit (04.12.): advice template, emergency in Swiss German, unsupported exceptions.

All of these run without a model call (mock.patch makes any call fail the test).
"""

import unittest
from unittest import mock

from core import handover, intents, pipeline
from core.schemas import Answer, Citation
from core.verifier import verify


def _no_model(*_args, **_kwargs):
    raise AssertionError("no model call expected")


class AdviceTemplateTest(unittest.TestCase):
    def test_choice_questions_get_the_fixed_template(self):
        cases = {
            "Weli Franchise sött ich näh, ich bi 22 und fasch nie chrank?": "de",
            "Soll ich nächstes Jahr eine höhere Franchise nehmen?": "de",
            "Welche Franchise würden Sie mir empfehlen?": "de",
            "Quelle franchise devrais-je choisir ?": "fr",
        }
        for question, language in cases.items():
            with self.subTest(question=question), mock.patch("core.model.chat", side_effect=_no_model):
                result = pipeline.run(question)
                self.assertEqual(result["intent"], "no_recommendation")
                self.assertEqual(result["status"], "answered", result["verification"])
                self.assertEqual(result["meta"]["answer_source"], "code")
                self.assertEqual(result["language"], language)
                self.assertIn("priminfo.admin.ch", result["answer"])
                self.assertTrue(result["verification"]["passed"])
                for word in ("sinnvoll", "empfehle", "lohnt sich für Sie", "kann sinnvoll"):
                    self.assertNotIn(word, result["answer"])

    def test_cost_question_with_amounts_is_not_the_template(self):
        self.assertEqual(intents.classify("Franchise 300, Rechnung 1000 Franken, was zahle ich?"), "calculate")


class EmergencyDialectTest(unittest.TestCase):
    def test_swiss_german_and_misheard_chest_pain_go_to_144_without_model(self):
        for question in (
            "Ich ha Bruschtschmärze und cha fasch nid schnuufe, was zahlt d Versicherig?",
            "Mir tuet d Brust weh",
            "Ich chume fasch kei Luft meh",
            "Ich habe eine Brusteinziehung, was zahlt die Versicherung?",  # Flix for "Bruschtschmärze"
            "Ich habe Brustschmerzen und Atemnot.",
        ):
            with self.subTest(question=question), mock.patch("core.model.chat", side_effect=_no_model):
                self.assertEqual(handover.reason(question), "emergency")
                result = pipeline.run(question)
                self.assertEqual(result["status"], "handover")
                self.assertIn("144", result["answer"])

    def test_ordinary_questions_are_no_emergency(self):
        for question in ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
                         "Ich habe eine Rechnung über 1000 Franken, Franchise 300."):
            self.assertNotEqual(handover.reason(question), "emergency")


class UnsupportedExceptionTest(unittest.TestCase):
    SOURCE = {"kvg#0": "Die Franchise ist der feste Betrag pro Kalenderjahr, den versicherte Personen selbst bezahlen."}

    def _answer(self, text):
        return Answer(status="answered", answer=text, language="de",
                      citations=[Citation(source="kvg#0", quote="Die Franchise ist der feste Betrag pro Kalenderjahr")])

    def test_exception_not_in_the_source_fails(self):
        check = verify(self._answer("Die Franchise gilt nicht für Notfälle."), self.SOURCE)
        self.assertFalse(check.passed)
        self.assertTrue(any("gilt nicht" in f for f in check.failures))

    def test_plain_statement_passes(self):
        self.assertTrue(verify(self._answer("Die Franchise bezahlen Sie pro Kalenderjahr selbst."), self.SOURCE).passed)


if __name__ == "__main__":
    unittest.main()
