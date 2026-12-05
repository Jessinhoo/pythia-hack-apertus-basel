"""Jury simulation LU01 (05.12.): a child named in Swiss German or by STT ("Mein Junge") gets the child cap."""
import unittest

from core import dialog

LU01 = "Grüss. Mein Junge ging eine Operation für 10'000 Fr. Franchise 0. Wie viel Selbstbehalt kommt maximal?"


class ChildMundartTest(unittest.TestCase):
    def test_lu01_is_child(self):
        found = dialog.extract(LU01)[0]
        self.assertEqual(found.get("person"), "child")
        self.assertEqual(found.get("franchise"), 0)

    def test_swiss_german_child_words(self):
        for text in ("Min Bueb het e Rächnig vo 500 Franke, Franchise null.",
                     "Üses Meitli het e Rächnig vo 500 Franke, Franchise null.",
                     "S Chind het e Rächnig vo 500 Franke, Franchise null."):
            self.assertEqual(dialog.extract(text)[0].get("person"), "child", text)

    def test_young_adult_stays_adult(self):
        found = dialog.extract("Ich bin junge Erwachsene, Rechnung 1000 Franken, Franchise 300. Was zahle ich?")[0]
        self.assertEqual(found.get("person"), "adult")


if __name__ == "__main__":
    unittest.main()
