"""H06 and H20 (holdout, 05.12.): correct answers shown as "Nicht bestätigt".

Live run 05.12. 07:55 on main showed two quote failures, no amount or year failure:
- H06: Apertus joins two verbatim pieces of one FAQ paragraph and drops the words in between.
- H20: the quote is verbatim, but from another retrieved chunk than the one cited.
"""

import unittest

from core.schemas import Answer, Citation
from core.verifier import snap_quotes, verify

BAG_FR = ("La franchise ordinaire s'élève à 300 francs par année civile et la quote-part maximale à 700 francs "
          "par année pour les adultes. Un assuré qui a opté pour une franchise de 300 francs paiera donc au maximum "
          "1000 francs par année civile. Les enfants jusqu'à 18 ans révolus ne paient pas de franchise et ils versent "
          "une quote-part de 350 francs au maximum. L'assuré peut cependant augmenter sa franchise.")
CSS_DE = ("Der Spitalbeitrag ist der Selbstbehalt, den Sie bei einem Spitalaufenthalt bezahlen. Er beträgt CHF 15 pro "
          "Spitaltag. Kinder bis 18 Jahre und Erwachsene in Ausbildung bis 25 Jahre bezahlen keinen Spitalbeitrag.")
BAG_DE = ("Der tägliche Beitrag an die Kosten des Aufenthaltes im Spital beträgt 15 Franken. Keinen Beitrag zu "
          "entrichten haben Kinder bis 18 Jahre, junge Erwachsene bis 25 Jahre, die in Ausbildung sind, und Frauen "
          "für Leistungen bei Mutterschaft.")


def _answer(text, *citations, language="de"):
    return Answer(status="answered", answer=text, language=language,
                  citations=[Citation(source=s, quote=q) for s, q in citations])


class JoinedFragmentsTest(unittest.TestCase):
    QUOTE = ("La quote-part maximale à 700 francs par année pour les adultes. Les enfants jusqu'à 18 ans révolus "
             "ne paient pas de franchise et ils versent une quote-part de 350 francs au maximum.")

    def test_h06_joined_sentences_get_an_ellipsis_and_pass(self):
        answer = _answer("Oui, la quote-part maximale est de 700 CHF par année pour les adultes, 350 CHF pour les enfants.",
                         ("bag_fr#8", self.QUOTE), language="fr")
        sources = {"bag_fr#8": BAG_FR}
        self.assertFalse(verify(answer, sources).passed)
        self.assertEqual(snap_quotes(answer, sources), ["bag_fr#8"])
        self.assertIn("…", answer.citations[0].quote)
        self.assertTrue(verify(answer, sources).passed, verify(answer, sources).failures)

    def test_a_piece_that_is_not_in_the_source_still_fails(self):
        quote = "La quote-part maximale à 700 francs par année pour les adultes. Les urgences sont gratuites pour tous."
        answer = _answer("Oui, 700 CHF.", ("bag_fr#8", quote), language="fr")
        snap_quotes(answer, {"bag_fr#8": BAG_FR})
        self.assertFalse(verify(answer, {"bag_fr#8": BAG_FR}).passed)

    def test_h06_words_left_out_inside_a_sentence_show_the_whole_source_sentence(self):
        quote = ("La quote-part maximale à 700 francs par année pour les adultes. Les enfants jusqu'à 18 ans "
                 "révolus versent une quote-part de 350 francs au maximum.")
        answer = _answer("Oui, 700 CHF par année, 350 CHF pour les enfants.", ("bag_fr#8", quote), language="fr")
        self.assertEqual(snap_quotes(answer, {"bag_fr#8": BAG_FR}), ["bag_fr#8"])
        self.assertIn("ne paient pas de franchise et ils versent", answer.citations[0].quote)
        self.assertTrue(verify(answer, {"bag_fr#8": BAG_FR}).passed)

    def test_a_word_that_is_not_in_the_source_is_not_repaired(self):
        quote = ("La quote-part maximale à 700 francs par année pour les adultes. Les enfants jusqu'à 18 ans "
                 "révolus versent toujours une quote-part de 350 francs au maximum.")
        answer = _answer("Oui, 700 CHF.", ("bag_fr#8", quote), language="fr")
        snap_quotes(answer, {"bag_fr#8": BAG_FR})
        self.assertFalse(verify(answer, {"bag_fr#8": BAG_FR}).passed)

    def test_short_pieces_are_not_stitched(self):
        answer = _answer("Oui.", ("bag_fr#8", "La franchise ordinaire. Les enfants."), language="fr")
        self.assertEqual(snap_quotes(answer, {"bag_fr#8": BAG_FR}), [])


class WrongChunkTest(unittest.TestCase):
    QUOTE = BAG_DE

    def test_h20_verbatim_quote_from_another_retrieved_chunk_is_reattributed(self):
        answer = _answer("Ja, Erwachsene zahlen 15 Franken Spitalbeitrag pro Tag.", ("css_de#6", self.QUOTE))
        sources = {"css_de#6": CSS_DE, "bag_de#4": BAG_DE}
        self.assertFalse(verify(answer, sources).passed)
        self.assertEqual(snap_quotes(answer, sources), ["bag_de#4"])
        self.assertEqual(answer.citations[0].source, "bag_de#4")
        self.assertTrue(verify(answer, sources).passed, verify(answer, sources).failures)

    def test_quote_from_a_chunk_that_was_not_retrieved_still_fails(self):
        answer = _answer("Ja, 15 Franken pro Tag.", ("css_de#6", self.QUOTE))
        sources = {"css_de#6": CSS_DE}
        self.assertEqual(snap_quotes(answer, sources), [])
        self.assertFalse(verify(answer, sources).passed)


class InventedYearRepairTest(unittest.TestCase):
    """H12 (05.12.): "an die Franchise des Jahres 2025" for a question without a year."""

    def test_invented_year_triggers_the_repair_round(self):
        from core.pipeline import AMOUNT_REPAIR, _invented_amounts
        source = {"bag_de#3": "Massgebend ist das Datum der Behandlung, nicht das Datum der Rechnung."}
        answer = _answer("Es zählt die Franchise des Jahres 2025, also das Behandlungsjahr.",
                         ("bag_de#3", "Massgebend ist das Datum der Behandlung"))
        invented = _invented_amounts(answer, source, "Ich war am 28. Dezember in der Notaufnahme.")
        self.assertEqual(invented, "year 2025")
        self.assertIn("year of treatment", AMOUNT_REPAIR)

    def test_answer_without_year_needs_no_repair(self):
        from core.pipeline import _invented_amounts
        source = {"bag_de#3": "Massgebend ist das Datum der Behandlung, nicht das Datum der Rechnung."}
        answer = _answer("Es zählt die Franchise des Behandlungsjahres.",
                         ("bag_de#3", "Massgebend ist das Datum der Behandlung"))
        self.assertEqual(_invented_amounts(answer, source, "Notaufnahme am 28. Dezember?"), "")


class RentiertTest(unittest.TestCase):
    """Jury simulation 05.12.: "Rentiert sich die höchste Franchise?" needs the neutral template."""

    def test_rentiert_with_franchise_is_a_recommendation(self):
        from core import intents
        for q in ("Rentiert sich die höchste Franchise?", "Rentiert es sich, die Franchise zu erhöhen?",
                  "Lohnt es sich, eine höhere Franchise zu nehmen?", "Isch d Franchise vo 2500 rentiert für mi?"):
            with self.subTest(q=q):
                self.assertEqual(intents.classify(q), "no_recommendation")

    def test_lohnt_es_sich_without_franchise_stays_as_before(self):
        from core import intents
        self.assertNotEqual(intents.classify("Lohnt es sich, die Rechnung einzureichen?"), "no_recommendation")


class DotThousandsTest(unittest.TestCase):
    """Jury simulation 05.12.: "fattura di 2.000 franchi" was read as CHF 2, the bot asked for the bill."""

    def test_dot_as_thousands_separator(self):
        from core import dialog
        for q, costs in (("Ho una franchigia di 300 franchi e una fattura di 2.000 franchi. Quanto pago?", 2000),
                         ("Franchise 300, Rechnung 12.500 Franken, was zahle ich?", 12500),
                         ("Franchise 300, Rechnung 1.234.000 Franken?", 1234000)):
            with self.subTest(q=q):
                self.assertEqual(dialog.extract(q)[0]["costs"], costs)

    def test_decimals_stay_decimals(self):
        from core import dialog
        self.assertEqual(dialog.extract("Franchise 300, Rechnung 450.50 Franken")[0]["costs"], 450.5)
        self.assertEqual(dialog.extract("Franchise 300, Rechnung 1'000.- Franken")[0]["costs"], 1000)
        self.assertEqual(dialog.extract("franchise 1000, facture 1500,50 francs")[0]["costs"], 1500.5)


if __name__ == "__main__":
    unittest.main()
