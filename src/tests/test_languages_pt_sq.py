"""Portuguese and Albanian (jury simulation 05.12.: cost questions in pt/sq failed). Run: python -m pytest -q tests

The pt/sq texts were not checked by native speakers; these tests only check routing, amounts and language.
"""

from __future__ import annotations

import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import dialog, handover, intents  # noqa: E402
from speech import stt  # noqa: E402

CASES = {
    "pt": {
        "calc": "Tenho uma fatura de 1000 francos e a minha franquia é de 300. Quanto tenho de pagar?",
        "yes": "Sim",
        "paid": "Paga CHF 370",
        "explain": "Como funciona a franquia e a participação de 10 %?",
        "recommend": "Qual franquia devo escolher? Vale a pena uma franquia alta?",
        "emergency": "Tenho dor no peito e não consigo respirar.",
    },
    "sq": {
        "calc": "Kam një faturë prej 1000 frangash dhe franshiza ime është 300. Sa duhet të paguaj?",
        "yes": "Po",
        "paid": "Ju paguani CHF 370",
        "explain": "Si funksionon franshiza dhe pjesëmarrja 10 %?",
        "recommend": "Cilën franshizë duhet të zgjedh? A ia vlen franshiza e lartë?",
        "emergency": "Kam dhimbje në gjoks dhe nuk mund të marr frymë.",
    },
    # Spanish (added 05.12., not checked by native speakers).
    "es": {
        "calc": "Tengo una factura de 1000 francos y mi franquicia es de 300. ¿Cuánto tengo que pagar?",
        "yes": "Sí",
        "paid": "Usted paga CHF 370",
        "explain": "¿Cómo funciona la franquicia y el copago del 10 %?",
        "recommend": "¿Qué franquicia debo elegir? ¿Vale la pena una franquicia alta?",
        "emergency": "Tengo dolor en el pecho y no puedo respirar.",
    },
    # Serbian/Bosnian/Croatian, Latin script (added 05.12., not checked by native speakers).
    "sr": {
        "calc": "Imam račun od 1000 franaka i moja franšiza je 300. Koliko moram platiti?",
        "yes": "Da",
        "paid": "Vi plaćate CHF 370",
        "explain": "Kako funkcioniše franšiza i participacija od 10 %?",
        "recommend": "Koju franšizu da izaberem? Isplati li se visoka franšiza?",
        "emergency": "Imam bol u grudima i ne mogu da dišem.",
    },
}


class LanguagePtSqTest(unittest.TestCase):
    def test_language_detected(self):
        for language, case in CASES.items():
            for key in ("calc", "explain", "recommend", "emergency"):
                with self.subTest(language=language, key=key):
                    self.assertEqual(intents.language(case[key]), language)

    def test_bill_300_1000_gives_370(self):
        for language, case in CASES.items():
            with self.subTest(language=language):
                session = f"s-{language}-calc"
                first = dialog.turn(session, case["calc"])
                self.assertEqual(first["language"], language, first)
                self.assertTrue(first["needs_confirmation"], first)
                self.assertIn("1000", first["answer"])
                result = dialog.turn(session, case["yes"])
                self.assertEqual((result["status"], result["language"]), ("answered", language), result)
                self.assertIn(case["paid"], result["answer"])
                self.assertTrue(result["verification"]["passed"], result["verification"])

    def test_spoken_bill_is_read_back_in_language(self):
        for language, case in CASES.items():
            with self.subTest(language=language):
                question = dialog.amount_question(case["calc"], language)
                self.assertIsNotNone(question)
                self.assertIn(dialog.TEXT[language]["heard"].split(":")[0], question)

    def test_explanation_question_is_answered_not_off_topic(self):
        for language, case in CASES.items():
            with self.subTest(language=language):
                self.assertEqual(intents.classify(case["explain"]), "answer")
                result = dialog.turn(f"s-{language}-explain", case["explain"])
                self.assertEqual(result["language"], language, result)
                self.assertNotEqual(result.get("intent"), "off_topic", result)
                self.assertNotIn("CHF 370", result["answer"])

    def test_recommendation_is_refused_with_facts(self):
        for language, case in CASES.items():
            with self.subTest(language=language):
                self.assertEqual(intents.classify(case["recommend"]), "no_recommendation")
                result = dialog.turn(f"s-{language}-rec", case["recommend"])
                self.assertEqual(result["language"], language, result)
                self.assertIn("priminfo.admin.ch", result["answer"])
                self.assertIn("0844 277 277", result["answer"])

    def test_emergency_goes_to_144(self):
        for language, case in CASES.items():
            with self.subTest(language=language):
                self.assertEqual(handover.reason(case["emergency"]), "emergency")
                result = dialog.turn(f"s-{language}-144", case["emergency"])
                self.assertIn("144", result["answer"])
                self.assertEqual(result["language"], language, result)

    def test_fixed_texts_exist_in_every_language(self):
        for language in ("pt", "sq"):
            with self.subTest(language=language):
                self.assertIn(language, handover.AI_NOTICE)
                for reply in intents.FIXED_REPLIES.values():
                    self.assertIn(language, reply)
                for grund in handover.REASONS:
                    self.assertTrue(handover.uebergabe(grund, "", language)["reply"])
                self.assertEqual(set(dialog.TEXT[language]), set(dialog.TEXT["de"]))

    def test_speech_recognition_allows_pt_and_sq(self):
        os.environ.pop("STT_LANGUAGES", None)
        self.assertEqual(stt.allowed_languages(), ["de", "fr", "it", "en", "pt", "sq", "sr", "hr", "bs", "es"])

    def test_existing_languages_unchanged(self):
        for text, language in {
            "Ich habe eine Rechnung über 1000 Franken. Wie viel muss ich zahlen?": "de",
            "J'ai une facture de 1000 francs. Combien dois-je payer ?": "fr",
            "Ho una fattura di 1000 franchi e una franchigia di 300. Quanto devo pagare?": "it",
            "I have a bill of 1000 francs and a deductible of 300. How much do I pay?": "en",
            "Ha e Rächnig vo 1000 Stutz übercho, mini Franchise isch 300. Wieviel mues ich zahle?": "de",
        }.items():
            with self.subTest(text=text):
                self.assertEqual(intents.language(text), language)


if __name__ == "__main__":
    unittest.main()
