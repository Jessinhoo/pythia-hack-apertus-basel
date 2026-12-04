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


class InventedYearTest(unittest.TestCase):
    """Holdout H12 (Jack's hand reading of run #80): the answer named 2024 for a question without a year."""
    SOURCE = {"kvg#0": "Die Franchise ist der feste Betrag pro Kalenderjahr, den versicherte Personen selbst bezahlen."}
    QUESTION = "Ich war am 28. Dezember in der Notaufnahme, die Rechnung kam erst im Februar. Welches Jahr zählt?"

    def _answer(self, text):
        return Answer(status="answered", answer=text, language="de",
                      citations=[Citation(source="kvg#0", quote="Die Franchise ist der feste Betrag pro Kalenderjahr")])

    def test_year_not_in_question_or_source_fails(self):
        check = verify(self._answer("Die Kosten zählen zur Franchise des Jahres 2024."), self.SOURCE, self.QUESTION)
        self.assertFalse(check.passed)
        self.assertTrue(any("year 2024" in f for f in check.failures), check.failures)

    def test_year_from_the_question_and_franchise_amounts_pass(self):
        question = "Gilt meine Franchise von 2000 Franken auch 2026?"
        text = "Ja, die Franchise von CHF 2000 gilt pro Kalenderjahr, also auch 2026."
        check = verify(self._answer(text), self.SOURCE, question)
        self.assertFalse(any(f.startswith("year") for f in check.failures), check.failures)

    def test_answer_without_year_passes(self):
        text = "Die Kosten zählen zur Franchise des Jahres, in dem Sie behandelt wurden."
        self.assertTrue(verify(self._answer(text), self.SOURCE, self.QUESTION).passed)


class SnapQuoteTest(unittest.TestCase):
    """Holdout 04.12. with the official sources (#110): Apertus quoted "Die Beteiligung" for "Diese Beteiligung"."""
    CHUNK = ("**Was versteht man unter Kostenbeteiligung?**\nDie Versicherten müssen sich an den Kosten beteiligen. "
             "Diese Beteiligung besteht aus einem jährlichen fixen Betrag (Franchise) und 10 Prozent der Kosten.")

    def _answer(self, quote):
        return Answer(status="answered", answer="Die Franchise ist ein fester Jahresbetrag.", language="de",
                      citations=[Citation(source="bag#8", quote=quote)])

    def test_one_changed_word_is_snapped_to_the_source(self):
        from core.verifier import snap_quotes
        answer = self._answer("Die Beteiligung besteht aus einem jährlichen fixen Betrag (Franchise) und 10 Prozent der Kosten.")
        self.assertEqual(snap_quotes(answer, {"bag#8": self.CHUNK}), ["bag#8"])
        self.assertTrue(answer.citations[0].quote.startswith("Diese Beteiligung"))
        self.assertTrue(verify(answer, {"bag#8": self.CHUNK}).passed)

    def test_a_different_statement_is_not_snapped(self):
        from core.verifier import snap_quotes
        answer = self._answer("Die Franchise entfällt bei Notfällen vollständig.")
        self.assertEqual(snap_quotes(answer, {"bag#8": self.CHUNK}), [])
        self.assertFalse(verify(answer, {"bag#8": self.CHUNK}).passed)


if __name__ == "__main__":
    unittest.main()
