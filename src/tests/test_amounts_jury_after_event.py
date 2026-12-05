"""Jury simulation 05.12.: LU02 (last year's amount), SG01 (two bills), VS01 (Franchise paid without "bereits")."""
import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import dialog  # noqa: E402

LU02 = ("Letztes Jahr zahlte ich 700 Franken Selbstbehalt. Jetzt im Januar habe ich eine Behandlung für 1'400 Franken. "
        "Die Franchise ist 300. Was muss ich zahlen?")
SG01 = ("Grüezi, ich habe eine Franchise von 1'000 Franken. Dieses Jahr sind 2 Rechnungen gekommen, eine über 600 und "
        "eine über 900 Franken. Was zahle ich hier insgesamt?")
VS01 = ("Grüeß dich. Die Laborechnung über 420 Franken kam, nachdem 180 Franken Franchise bezahlt wurden. "
        "Die Franchise ist 500. Was muss ich davon bezahlen?")


class AmountsAfterEventTest(unittest.TestCase):
    def test_last_year_is_not_the_bill(self):
        self.assertEqual(dialog.extract(LU02)[0], {"franchise": 300.0, "costs": 1400.0})

    def test_two_bills_are_added(self):
        self.assertEqual(dialog.extract(SG01)[0]["costs"], 1500.0)

    def test_franchise_paid_without_bereits(self):
        found = dialog.extract(VS01)[0]
        self.assertEqual((found["costs"], found["franchise"], found["franchise_used"]), (420.0, 500.0, 180.0))


if __name__ == "__main__":
    unittest.main()
