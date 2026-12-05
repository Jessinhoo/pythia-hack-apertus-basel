"""Printable page (PDF via the browser) and the appointment request (app/followup.py)."""

from __future__ import annotations

import os
import unittest
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import unquote

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from app import followup  # noqa: E402
from core import pipeline  # noqa: E402

QUESTION = "Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Was zahle ich?"
NOW = datetime(2026, 12, 5, 11, 0)


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ("meta", "br"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.errors.append(tag)


class PrintablePageTest(unittest.TestCase):
    def setUp(self):
        result = pipeline.run(QUESTION)
        self.history = followup.add([], QUESTION, result)
        followup.add(self.history, QUESTION, result)

    def test_page_has_summary_and_print_button_and_is_well_formed(self):
        page = followup.html_page(self.history, "de", now=NOW)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("370", page)
        self.assertIn("window.print()", page)
        self.assertIn("Drucken / als PDF speichern", page)
        self.assertIn("05.12.2026 11:00", page)
        self.assertIn("@media print", page)
        parser = _Tags()
        parser.feed(page)
        self.assertEqual(parser.errors, [])
        self.assertEqual(parser.stack, [])

    def test_page_escapes_the_question(self):
        result = pipeline.run(QUESTION)
        history = followup.add([], QUESTION + " <script>alert(1)</script>", result)
        page = followup.html_page(history, "de", now=NOW)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)

    def test_page_in_every_language_keeps_special_letters(self):
        for language in followup.TEXT:
            page = followup.html_page(self.history, language, now=NOW)
            self.assertIn(f'lang="{language}"', page)
            self.assertIn(followup.TEXT[language]["print"], page)
        self.assertIn("Štampaj", followup.html_page(self.history, "sr", now=NOW))
        self.assertIn("ë", followup.html_page(self.history, "sq", now=NOW))


class AppointmentTest(unittest.TestCase):
    def setUp(self):
        self.history = followup.add([], QUESTION, pipeline.run(QUESTION))

    def test_request_names_day_slot_channel_and_no_booking(self):
        text = followup.appointment_text(self.history, "08.12.2026", "am", "callback", "de")
        self.assertIn("Rückruf, am 08.12.2026, Vormittag", text)
        self.assertIn("370", text)
        self.assertIn("Buchung", followup.TEXT["de"]["appt_note"])

    def test_mail_has_no_recipient_and_fits(self):
        link = followup.appointment_mail(self.history, "08.12.2026", "pm", "visit", "fr")
        self.assertTrue(link.startswith("mailto:?subject="))
        self.assertIn("Entretien en agence", unquote(link))
        self.assertLessEqual(len(link.split("&body=", 1)[1]), followup.MAIL_LIMIT)

    def test_every_language_formats(self):
        for language in followup.TEXT:
            for slot in ("am", "pm"):
                for channel in ("callback", "visit"):
                    followup.appointment_text(self.history, "08.12.2026", slot, channel, language)


if __name__ == "__main__":
    unittest.main()
