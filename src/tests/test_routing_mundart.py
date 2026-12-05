"""Routing after speech recognition (Jack's Mundart audios, 05.12.). Run: python -m pytest -q tests

The texts are the real STT transcripts of BE02_S069.mp3 and VS03_S099.mp3 (Flix and turbo), plus the dialect text.
"""

from __future__ import annotations

import os
import unittest

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import dialog, handover, intents  # noqa: E402

BE02 = (
    "Ich habe nächstes Jahr wahrscheinlich eine Knie-Operation. Welche Franchise werden für mich am günstigsten? "
    "Sagt mir einfach, was ich nehme.",
    "Ich habe nächstes Jahr wahrscheinlich eine Knieoperation. Welche Franchise wäre für mich am günstigsten? "
    "Sagt mir einfach, was ich nehmen soll.",
    "I ha nächschts Jahr wahrschinlech e Chnüüoperation. Weli Franchise wär de für mi am günschtigschte? "
    "Säget mer eifach, was i söu näh.",
)
VS03 = (
    "Ich wählte die Krankenkasse, Kindu. Hättet ihr das bitte für mich machen?",
    "Ich wählte die Krankenkasse, Kinder. Hättet ihr das bitte für mich gemacht?",
    "Ich wellti d Chrankchassa chindu. Chenntet Ihr das bitte fer mich machu?",
)


class MundartRoutingTest(unittest.TestCase):
    def test_be02_is_a_recommendation_request(self):
        for text in BE02:
            with self.subTest(text=text):
                self.assertEqual(intents.classify(text), "no_recommendation")
                result = dialog.turn(None, text)
                self.assertIn("priminfo.admin.ch", result["answer"])

    def test_vs03_is_a_cancellation(self):
        for text in VS03:
            with self.subTest(text=text):
                self.assertEqual(handover.reason(text), "contract")
                self.assertEqual(intents.classify(text), "handover")
                self.assertIn("0844 277 277", dialog.turn(None, text)["answer"])

    def test_children_questions_stay_answers(self):
        for text in ("Wie hoch ist die Franchise bei der Krankenkasse für Kinder?",
                     "Zahlt die Krankenkasse bei Kindern weniger Selbstbehalt?"):
            with self.subTest(text=text):
                self.assertIsNone(handover.reason(text))


if __name__ == "__main__":
    unittest.main()


class ScorerZeroAmountTest(unittest.TestCase):
    def test_franchise_chf_0_is_not_invented(self):
        from eval import behaviour

        question = ("Meine Franchise von 2000 Franken ist dieses Jahr schon aufgebraucht. Jetzt kommt noch eine "
                    "Rechnung über 400 Franken. Wie viel zahle ich davon?")
        answer = ("Sie bezahlen CHF 40, die Versicherung CHF 360. Kosten CHF 400: Franchise CHF 0 + Selbstbehalt "
                  "CHF 40 (10 % von CHF 400) = Kundenanteil CHF 40; Versicherung CHF 360.")
        spec = {"kind": "compute", "lang": "de", "amount": 40, "result": [2000, 400, 40, 360, 700]}
        checks = behaviour.check("H18", question, answer, "answered", True, spec)
        self.assertTrue(checks["no_invented"], checks)
        self.assertFalse(behaviour.check("H18", question, answer + " Dazu CHF 123.", "answered", True, spec)["no_invented"])
