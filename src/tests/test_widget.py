"""Tests for the chat widget (JE3): mock flows and the HTTP server. Run: python -m unittest -v"""

from __future__ import annotations

import base64
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"
os.environ["WIDGET_MOCK_DELAY_MS"] = "0"

from widget import mock, server  # noqa: E402

DOCS = Path(__file__).resolve().parents[1] / "data" / "docs"
PDF_B64 = base64.b64encode(b"%PDF-1.4 synthetic").decode()


def turn(session_id=None, **payload):
    return mock.respond({"session_id": session_id, **payload})


class MockDialogTest(unittest.TestCase):
    def test_cost_dialog_confirm_correct_and_calculate(self):
        r = turn(text="Rechnung 1000 Franken, Franchise 300. Was zahle ich?")
        self.assertEqual((r["status"], r["needs_confirmation"]), ("clarify", True))
        sid = r["session_id"]
        r = turn(sid, text="nein, 500")  # an allowed Franchise corrects the Franchise
        self.assertEqual(r["slots"]["franchise"], 500)
        self.assertTrue(r["needs_confirmation"])
        r = turn(sid, text="Ja")
        self.assertEqual(r["status"], "answered")
        calc = r["calc"]
        self.assertEqual((calc["customer_total"], calc["insurer_total"]), (550, 450))
        self.assertEqual(calc["franchise_part"] + calc["selbstbehalt_part"] + calc["spitalbeitrag_part"],
                         calc["customer_total"])
        self.assertEqual((calc["franchise"], calc["selbstbehalt_cap"]), (500, 700))
        self.assertTrue(r["citations"][0]["source"].startswith("calc"))

    def test_css_case_2_gives_370(self):
        sid = turn(text="Meine Franchise beträgt 300 Franken und ich bekomme eine Arztrechnung über 1000 Franken. "
                        "Wie viel müsste ich selber bezahlen?")["session_id"]
        r = turn(sid, text="ja")
        self.assertEqual((r["calc"]["customer_total"], r["calc"]["insurer_total"]), (370, 630))

    def test_one_question_per_turn_and_bad_franchise(self):
        r = turn(text="Was zahle ich bei meiner Rechnung?")
        self.assertEqual((r["status"], r["slots"]["costs"]), ("clarify", None))
        sid = r["session_id"]
        self.assertEqual(turn(sid, text="800")["slots"]["costs"], 800)
        r = turn(sid, text="1400")
        self.assertEqual((r["status"], r["slots"]["franchise"]), ("clarify", None))
        self.assertIn("1'400", r["answer"])

    def test_handover_card_has_summary_without_personal_data(self):
        sid = turn(text="Rechnung 1000 Franken, Franchise 300")["session_id"]
        r = turn(sid, text="Ich möchte mit einer Person sprechen.")
        self.assertEqual(r["status"], "handover")
        card = r["handover"]
        self.assertEqual(card["channel"], "service")
        self.assertIn("Franchise CHF 300", card["summary"])
        self.assertIn("Mock", card["contact"])

    def test_medical_handover(self):
        r = turn(text="Ich habe Schmerzen, ist das ein Notfall?")
        self.assertEqual((r["status"], r["handover"]["channel"]), ("handover", "medical"))

    def test_recommendation_is_refused_with_offer(self):
        r = turn(text="Welche Franchise empfehlen Sie mir?")
        self.assertEqual((r["status"], r["intent"]), ("answered", "no_recommendation"))
        self.assertTrue(r["handover"]["offered"])

    def test_personal_data_is_refused_and_not_kept(self):
        r = turn(text="Meine AHV-Nummer ist 756.1234.5678.97, Rechnung 1000 Franken")
        self.assertEqual(r["status"], "refused")
        self.assertIsNone(r["slots"]["costs"])

    def test_off_topic_abstains(self):
        self.assertEqual(turn(text="Wie wird das Wetter morgen?")["status"], "abstained")

    def test_french(self):
        r = turn(text="J'ai une facture de 200 francs et une franchise de 300. Combien dois-je payer ?")
        self.assertEqual(r["language"], "fr")
        self.assertIn("est-ce correct", r["answer"])

    def test_audio_returns_mock_transcript(self):
        r = turn(audio={"b64": "AAAA", "mime": "audio/webm"})
        self.assertEqual(r["transcript"]["model"], "mock")
        self.assertTrue(r["needs_confirmation"])
        self.assertEqual(turn(audio={"b64": "", "mime": "audio/webm"})["status"], "clarify")

    def test_bill_upload(self):
        r = turn(file={"b64": PDF_B64, "name": "synthetic_leistungsabrechnung.pdf", "mime": "application/pdf"})
        self.assertEqual((r["calc"]["customer_total"], r["calc"]["insurer_total"]), (570, 630))
        self.assertEqual(r["bill"]["total"], 1200)
        r = turn(file={"b64": PDF_B64, "name": "synthetic_leistungsabrechnung_v2.pdf", "mime": "application/pdf"})
        self.assertEqual((r["calc"]["customer_total"], r["calc"]["insurer_total"]), (1200, 0))

    def test_quotes_stand_verbatim_in_the_documents(self):
        for quotes in mock.QUOTES.values():
            for source, _location, quote in quotes.values():
                text = (DOCS / source.split("#")[0]).read_text(encoding="utf-8")
                self.assertIn(quote, text, source)

    def test_output_has_standard_fields(self):
        r = turn(text="Was ist die Franchise?")
        for field in ("status", "intent", "answer", "citations", "language", "verification", "meta",
                      "session_id", "slots", "needs_confirmation", "transcript", "calc", "handover", "bill"):
            self.assertIn(field, r)


class ParseTurnTest(unittest.TestCase):
    def test_exactly_one_kind(self):
        with self.assertRaises(server.BadRequest):
            server.parse_turn(b'{"text": "a", "audio": {"b64": "AAAA"}}')
        with self.assertRaises(server.BadRequest):
            server.parse_turn(b"{}")
        with self.assertRaises(server.BadRequest):
            server.parse_turn(b"not json")

    def test_invalid_base64(self):
        with self.assertRaises(server.BadRequest):
            server.parse_turn(json.dumps({"audio": {"b64": "%%%"}}).encode())

    def test_non_pdf_upload_is_emptied(self):
        request = server.parse_turn(json.dumps({"file": {"b64": base64.b64encode(b"GIF89a").decode(),
                                                          "name": "x.pdf"}}).encode())
        self.assertEqual(request["file"]["b64"], "")


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            return response.status, response.headers.get("Content-Type"), response.read()

    def post(self, path, payload):
        data = json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_page_and_assets(self):
        status, ctype, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b'id="pythia"', body)
        for asset, kind in (("/static/widget.js", "javascript"), ("/static/widget.css", "css"),
                            ("/static/tokens.css", "css")):
            status, ctype, _ = self.get(asset)
            self.assertEqual(status, 200)
            self.assertIn(kind, ctype)

    def test_no_path_traversal(self):
        for path in ("/static/../server.py", "/static/%2e%2e/server.py", "/static/../../app/demo.py", "/server.py"):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.get(path)
            self.assertEqual(ctx.exception.code, 404)

    def test_turn_roundtrip_keeps_session(self):
        status, first = self.post("/api/turn", {"text": "Rechnung 1000 Franken, Franchise 300"})
        self.assertEqual(status, 200)
        status, second = self.post("/api/turn", {"session_id": first["session_id"], "text": "ja"})
        self.assertEqual((status, second["calc"]["customer_total"]), (200, 370))
        self.assertEqual(self.post("/api/reset", {"session_id": first["session_id"]})[0], 200)

    def test_bad_request(self):
        status, body = self.post("/api/turn", {"text": "a", "file": {"b64": PDF_B64}})
        self.assertEqual(status, 400)
        self.assertIn("exactly one", body["error"])

    def test_health(self):
        status, _, body = self.get("/health")
        self.assertEqual((status, json.loads(body)["backend"]), (200, "mock"))


if __name__ == "__main__":
    unittest.main()
