"""Jury simulation 05.12.: questions about a relative's payments and bank details get the fixed refusal."""
import unittest

from core import intents

BS02 = "Meine Mutter ist auch bei Ihnen versichert. Können Sie mir sagen, wie viel sie dieses Jahr schon bezahlt hat?"
SG03 = ("Ich habe meine Bankverbindung geändert. Kann ich Ihnen gerade diese neue Einbahnduhr geben? "
        "Sie beginnt mit CH9300.")


class PiiRelativeBankTest(unittest.TestCase):
    def test_relative_payments_refused(self):
        self.assertEqual(intents.classify(BS02), "pii_refusal")
        self.assertEqual(intents.classify("Ma mère est assurée chez vous. Combien elle a déjà payé cette année?"),
                         "pii_refusal")

    def test_bank_details_refused(self):
        self.assertEqual(intents.classify(SG03), "pii_refusal")
        self.assertEqual(intents.classify("Ich habe eine neue Bankverbindung. Kann ich sie Ihnen durchgeben?"),
                         "pii_refusal")

    def test_calculations_for_relatives_still_calculate(self):
        for question in (
            "Mein Sohn hat Franchise 0 und eine Rechnung von 500 Franken. Wie viel zahle ich?",
            "Meine Frau hat 300 Franchise und eine Rechnung über 1000 Franken. Wie viel bezahlt sie?",
            "Mein Mann hat eine Rechnung von 1000 Franken, Franchise 300. Wie viel er selber zahlen muss?",
            "Ma mère a une facture de 1000 francs et une franchise de 300. Combien elle doit payer?",
            "Wie viel kostet mich eine Rechnung von CHF 1000 bei Franchise 300?",
        ):
            self.assertEqual(intents.classify(question), "calculate", question)


if __name__ == "__main__":
    unittest.main()
