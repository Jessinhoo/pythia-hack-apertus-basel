"""Jury simulation 05.12. (BS03): «Was kommt bei der nächsten Rechnung auf mich zu?» without amounts must
go to the calculator path, which asks for the missing amounts instead of explaining in general."""
import os
import unittest
from unittest import mock

from core import intents


class NextBillIntentTest(unittest.TestCase):
    def test_next_bill_is_a_cost_question(self):
        for q in ("Meine Franchise ist zum Teil schon bezahlt. Was kommt bei der nächsten Rechnung auf mich zu?",
                  "Mi Franchise isch zum Dail scho zaalt. Was kunnt bi dr nägschte Rächnig uf mi zue?"):
            self.assertEqual(intents.classify(q), "calculate", q)

    def test_general_question_stays_an_explanation(self):
        self.assertEqual(intents.classify("Was kommt nach der Franchise auf mich zu?"), "answer")

    def test_mock_asks_for_the_bill(self):
        from core import pipeline

        with mock.patch.dict(os.environ, {"LLM_MODE": "mock"}):
            out = pipeline.run("Meine Franchise ist zum Teil schon bezahlt. Was kommt bei der nächsten Rechnung auf mich zu?")
        self.assertEqual(out["status"], "clarify")


if __name__ == "__main__":
    unittest.main()
