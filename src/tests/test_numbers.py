"""Tests for speech.numbers (number words -> digits after STT). Run: python -m pytest -q tests/test_numbers.py"""

from __future__ import annotations

import unittest

from core import dialog, verifier
from speech.numbers import parse_number, words_to_digits


class ParseNumberTest(unittest.TestCase):
    def test_standard_german(self):
        cases = {
            "dreihundert": 300, "fünfhundert": 500, "tausend": 1000, "eintausend": 1000,
            "zweitausendfünfhundert": 2500, "dreiundzwanzig": 23, "zweitausendzwanzig": 2020,
            "neunzehnhundertsiebenundneunzig": 1997, "viertausendzweihundertfünfzig": 4250,
            "vierhundertsiebzehn": 417, "zwölfhundert": 1200, "dreissig": 30, "dreißig": 30,
            "hundertzwanzig": 120, "einhundertzehn": 110, "zwölf": 12, "sieben": 7, "null": 0,
            "eins": 1, "siebzehn": 17, "tausendfünfhundert": 1500,
        }
        for word, value in cases.items():
            self.assertEqual(parse_number(word), value, word)

    def test_swiss_german_forms(self):
        cases = {
            "drüühundert": 300, "drühundert": 300, "föifhundert": 500, "füfhundert": 500,
            "zwöitusig": 2000, "zwöituusig": 2000, "tusig": 1000, "eitusig": 1000,
            "zwänzg": 20, "füfzg": 50, "föifzg": 50, "sächzg": 60, "drissg": 30,
            "einezwänzg": 21, "föifezwänzg": 25, "zwöiezwänzg": 22, "zwöitusigföifhundert": 2500,
            "sibehundert": 700, "nüünhundert": 900, "zwöi": 2, "drüü": 3, "föif": 5,
        }
        for word, value in cases.items():
            self.assertEqual(parse_number(word), value, word)

    def test_not_numbers(self):
        for word in ("ein", "eine", "einen", "eis", "zäh", "nacht", "achtung", "acht's", "franchise",
                     "hundertprozentig", "zwanzigfachen", "tausende", "drei-"):
            self.assertIsNone(parse_number(word), word)


class WordsToDigitsTest(unittest.TestCase):
    def test_sentences(self):
        self.assertEqual(words_to_digits("Ich habe eine Rechnung über dreihundert Franken."),
                         "Ich habe eine Rechnung über 300 Franken.")
        self.assertEqual(words_to_digits("Meine Franchise ist zweitausendfünfhundert Franken."),
                         "Meine Franchise ist 2500 Franken.")
        self.assertEqual(words_to_digits("Es waren drei Komma fünf Prozent."), "Es waren 3,5 Prozent.")
        self.assertEqual(words_to_digits("Dreihundert Stutz für den Arzt"), "300 Franken für den Arzt")
        self.assertEqual(words_to_digits("zwei tausend fünf hundert"), "2500")
        self.assertEqual(words_to_digits("ein tausend Franken, ein Arzt"), "1000 Franken, ein Arzt")
        self.assertEqual(words_to_digits("Im Jahr neunzehnhundertsiebzehn"), "Im Jahr 1917")
        self.assertEqual(words_to_digits("I ha e Rächnig vo drüühundert Stutz"),
                         "I ha e Rächnig vo 300 Franken")

    def test_text_without_numbers_is_unchanged(self):
        text = "Ein Arzt hat eine Nacht lang Acht gegeben, das ist zäh."
        self.assertEqual(words_to_digits(text), text)
        self.assertEqual(words_to_digits("Bereits 1'200 Franken"), "Bereits 1'200 Franken")

    def test_pipeline_reads_converted_amounts(self):
        text = words_to_digits("Ich habe eine Rechnung über tausend Franken und eine Franchise von dreihundert.")
        found, _ = dialog.extract(text)
        self.assertEqual((found["costs"], found["franchise"]), (1000, 300))
        self.assertIn(300.0, verifier.numbers(text))
        self.assertIn(1000.0, verifier.amounts(text))


if __name__ == "__main__":
    unittest.main()
