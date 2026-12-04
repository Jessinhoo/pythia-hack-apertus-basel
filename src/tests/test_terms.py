"""Tests for speech.terms (misheard domain terms after STT). Run: python -m pytest -q tests/test_terms.py"""

from __future__ import annotations

import unittest

from app.streamlit_app import heard_html
from core import dialog
from speech.terms import fix_terms


class FixTermsTest(unittest.TestCase):
    def test_live_mishearings_from_04_12(self):
        # Basel German over the microphone, Flix output on 04.12.
        text, fixed = fix_terms("Ich habe eine Rechnung von 1'500 Franken und eine Fondsscheisse von 500 Franken.")
        self.assertEqual(text, "Ich habe eine Rechnung von 1'500 Franken und eine Franchise von 500 Franken.")
        self.assertEqual(fixed, ["Franchise"])
        text, fixed = fix_terms("eine Fondskrise von 300. Wie viel bezahlt die Sicherung?")
        self.assertEqual(text, "eine Franchise von 300. Wie viel bezahlt die Versicherung?")
        self.assertEqual(fixed, ["Franchise", "Versicherung"])

    def test_near_misses(self):
        cases = {
            "Frantschise": "Franchise", "Franschise": "Franchise", "Selbstgehalt": "Selbstbehalt",
            "Spitalbeitraag": "Spitalbeitrag", "wie viel die Tätversicherung übernimmt": "wie viel die Versicherung übernimmt",
        }
        for heard, expected in cases.items():
            self.assertEqual(fix_terms(heard)[0], expected, heard)

    def test_correct_and_unrelated_words_stay(self):
        for text in (
            "Meine Franchise ist 300 Franken, der Selbstbehalt 10 Prozent.",
            "Welche Franchisen gibt es? Wie hoch ist mein Selbstbehalts-Anteil?",
            "Ich wohne in Frankreich und zahle in Franken.", "Die Absicherung im Alter",
            "La mia franchigia è di 1000 franchi.", "Quelle est ma franchise?", "Die Grundversicherung zahlt.",
        ):
            self.assertEqual(fix_terms(text), (text, []), text)

    def test_pipeline_reads_the_fixed_question(self):
        text, _ = fix_terms("Ich habe eine Rechnung von 1000 Franken und eine Fondskrise von 300.")
        slots, _ = dialog.extract(text)
        self.assertEqual(slots.get("franchise"), 300)
        self.assertEqual(slots.get("costs"), 1000)


class HeardNoteTest(unittest.TestCase):
    def test_note_names_fixed_terms_once(self):
        heard = {"text": "eine Franchise von 300", "text_raw": "eine Fondskrise von 300", "terms_fixed": ["Franchise", "Franchise"],
                 "model": "flix", "latency_ms": 1000, "language": "de"}
        html = heard_html(heard)
        self.assertIn("Fachwörter vereinheitlicht (Franchise)", html)
        self.assertNotIn("Zahlwörter", html)

    def test_digits_note_only_for_number_words(self):
        heard = {"text": "300 Franken", "text_raw": "dreihundert Franken", "terms_fixed": [], "model": "flix",
                 "latency_ms": 1000, "language": "de"}
        self.assertIn("Zahlwörter in Ziffern umgewandelt", heard_html(heard))


if __name__ == "__main__":
    unittest.main()
