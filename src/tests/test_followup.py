"""Follow-up after the conversation (app/followup.py): summary, own mail / WhatsApp, advice by a person."""

from __future__ import annotations

import os
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from app import followup  # noqa: E402
from core import pipeline  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
QUESTION = "Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Was zahle ich?"
NOW = datetime(2026, 12, 5, 11, 0)


def label(citation, language):
    return ("Berechnung", "") if str(citation.get("source", "")).startswith("calc") else (str(citation.get("source")), "")


class FollowupTest(unittest.TestCase):
    def setUp(self):
        self.result = pipeline.run(QUESTION)
        self.history = followup.add([], QUESTION, self.result)

    def test_summary_has_question_amount_sources_and_next_steps(self):
        text = followup.summary(self.history, "de", label, now=NOW)
        self.assertIn("Ihre Frage: " + QUESTION, text)
        self.assertIn("370", text)
        self.assertIn("Quellen:", text)
        self.assertIn("0844 277 277", text)
        self.assertIn(followup.AGENCIES, text)
        self.assertIn("keine Produktempfehlung", text)
        self.assertIn("05.12.2026 11:00", text)
        self.assertNotIn("<", text)  # plain text, no HTML

    def test_only_shown_answers_are_kept(self):
        history = followup.add([], "spielt barcelona morgen?", pipeline.run("spielt barcelona morgen?"))
        self.assertEqual(history, [])
        for _ in range(followup.MAX_HISTORY + 3):
            followup.add(history, QUESTION, self.result)
        self.assertEqual(len(history), followup.MAX_HISTORY)

    def test_links_open_the_callers_own_apps_without_recipient(self):
        mail = followup.mail_link(self.history, "de", label)
        self.assertTrue(mail.startswith("mailto:?subject="))
        self.assertIn("370", unquote(mail))
        whatsapp = followup.whatsapp_link(self.history, "de", label)
        self.assertTrue(whatsapp.startswith("https://wa.me/?text="))
        self.assertIn("370", unquote(whatsapp))

    def test_long_conversation_fits_into_the_mail_link(self):
        history = []
        for _ in range(followup.MAX_HISTORY):
            followup.add(history, QUESTION, self.result)
        mail = followup.mail_link(history, "de", label)
        body = mail.split("&body=", 1)[1]
        self.assertLessEqual(len(body), followup.MAIL_LIMIT)
        self.assertIn("Kurzfassung", unquote(body))
        self.assertIn("1.", followup.summary(history, "de", label))  # the download keeps everything

    def test_all_languages_have_all_texts(self):
        keys = set(followup.TEXT["de"])
        for language, texts in followup.TEXT.items():
            self.assertEqual(set(texts), keys, language)
            for key in ("next_phone", "next_advice", "next_compare"):
                followup.TEXT[language][key].format(phone="x", hours="y", contact="c", agency="a", priminfo="p")

    def test_summary_follows_the_answer_language(self):
        result = pipeline.run("J'ai une facture de 1000 francs et une franchise de 300. Combien dois-je payer ?")
        history = followup.add([], "J'ai une facture de 1000 francs", result)
        self.assertEqual(followup.language_of(history), result.get("language") if result.get("language") in followup.TEXT else "de")
        if result.get("language") == "fr":
            self.assertIn("Votre question", followup.summary(history, label=label))


@unittest.skipIf(AppTest is None, "streamlit testing not available")
class FollowupFlowTest(unittest.TestCase):
    def test_box_appears_after_an_answer_and_links_only_after_consent(self):
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get("expandable")), 0)  # nothing before the first answer
        at.text_area(key="question").set_value(QUESTION)
        at.button(key="ask").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state["history"]), 1)
        self.assertEqual(len(at.get("link_button")), 1)  # agency link only, no mail/WhatsApp yet
        self.assertTrue(any("tel:+41844277277" in h.proto.body for h in at.get("html")))  # help popover
        at.checkbox(key="followup_consent").check().run()
        self.assertFalse(at.exception)
        urls = [str(b.proto.url) for b in at.get("link_button")]
        self.assertTrue(any(u.startswith("mailto:") for u in urls))
        self.assertTrue(any(u.startswith("https://wa.me/") for u in urls))
        # printable page (PDF via the browser) and the appointment request, also only after consent
        self.assertIn("followup_pdf", [b.key for b in at.get("download_button")])
        self.assertTrue(any("Rückruf" in unquote(u) for u in urls if u.startswith("mailto:")))
        at.radio(key="followup_channel").set_value("visit").run()
        self.assertFalse(at.exception)
        urls = [str(b.proto.url) for b in at.get("link_button")]
        self.assertTrue(any("Agentur" in unquote(u) for u in urls if u.startswith("mailto:")))


if __name__ == "__main__":
    unittest.main()
