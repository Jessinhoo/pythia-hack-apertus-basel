"""Emergency rule in English (05.12.): the deck says «Notfall 144 in jeder Sprache».

Before this fix, "I have chest pain" was classified as off_topic and never pointed to 144.
"""

import unittest

from core import dialog, handover, intents

EMERGENCIES = (
    "I have chest pain, what should I do?",
    "My father has severe chest pains and is sweating.",
    "I can't breathe properly.",
    "I cannot breathe.",
    "My friend is unconscious.",
    "I think I'm having a heart attack.",
    "This is an emergency, please help.",
)

# Cost questions that mention the emergency department must still be answered, not sent to 144.
NOT_EMERGENCIES = (
    "I got a bill from the emergency room of 1000 francs and my deductible is 300. How much do I pay?",
    "Does my insurance pay for an emergency department visit abroad?",
)

# The same cost question in the other languages must be calculated, not sent to a person or to 144.
COST_QUESTIONS = (
    "I got a bill from the emergency room of 1000 francs and my deductible is 300. How much do I pay?",
    "Ich habe eine Rechnung der Notfallstation über 1000 Franken, Franchise 300. Was zahle ich?",
    "J'ai une facture des urgences de 1000 francs, franchise 300. Combien je paie?",
)

# Bare emergency words still go to 144 in every language.
BARE_EMERGENCIES = (
    "Das ist ein Notfall!", "C'est une urgence !", "È un'urgenza!", "This is an emergency.",
    "É uma emergência!", "Është urgjencë!",
)


class EmergencyEnglishTest(unittest.TestCase):
    def test_english_emergencies_match_the_rule(self):
        for question in EMERGENCIES:
            with self.subTest(question=question):
                self.assertEqual(handover.reason(question), "emergency")

    def test_english_emergency_answer_names_144_in_english(self):
        for i, question in enumerate(EMERGENCIES):
            with self.subTest(question=question):
                result = dialog.turn(f"s-en-144-{i}", question)
                self.assertIn("144", result["answer"])
                self.assertEqual(result["language"], "en", result)

    def test_cost_questions_about_the_emergency_room_are_not_emergencies(self):
        for question in NOT_EMERGENCIES:
            with self.subTest(question=question):
                self.assertNotEqual(handover.reason(question), "emergency")
                self.assertNotEqual(intents.classify(question), "off_topic")

    def test_cost_questions_about_the_emergency_room_are_calculated(self):
        for question in COST_QUESTIONS:
            with self.subTest(question=question):
                self.assertIsNone(handover.reason(question))
                self.assertEqual(intents.classify(question), "calculate")

    def test_bare_emergency_words_still_go_to_144(self):
        for question in BARE_EMERGENCIES:
            with self.subTest(question=question):
                self.assertEqual(handover.reason(question), "emergency")
                self.assertEqual(intents.classify(question), "handover")


if __name__ == "__main__":
    unittest.main()
