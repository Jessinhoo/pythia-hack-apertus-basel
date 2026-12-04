"""Small HTTP server for the chat widget (JE3). Standard library only.

    python -m widget.server                # http://127.0.0.1:8000
    python -m widget.server --port 8000 --host 127.0.0.1

Routes:
- GET  /                 the widget page (static/index.html)
- GET  /static/<file>    widget assets; /static/tokens.css is app/tokens.css (one source for the design tokens)
- GET  /health           {"ok": true, "backend": "mock"}
- POST /api/turn         one turn, JSON in and out (docs/schnittstellen.md, section 6)
- POST /api/reset        {"session_id": ...} drops a session

The backend is the mock (widget/mock.py). JE4 swaps it for core.dialog.turn and
speech.stt behind the same route. Nothing from a request is logged or stored:
audio and files are decoded in memory and dropped after the turn.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import logging
import os
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from widget import mock

WIDGET_DIR = Path(__file__).parent
STATIC_DIR = WIDGET_DIR / "static"
TOKENS_CSS = WIDGET_DIR.parent / "app" / "tokens.css"
MAX_BODY_BYTES = 14 * 1024 * 1024  # 10 MB file as base64 plus JSON
MAX_DECODED_BYTES = 10 * 1024 * 1024
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}
# Short pause so the loading state is visible in the mock; 0 disables it.
MOCK_DELAY_MS = int(os.environ.get("WIDGET_MOCK_DELAY_MS", "600") or 0)

log = logging.getLogger("widget")


class BadRequest(ValueError):
    pass


def parse_turn(body: bytes) -> dict[str, Any]:
    """Validate a /api/turn body; returns the request for the backend. Raises BadRequest."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BadRequest("body must be JSON") from exc
    if not isinstance(data, dict):
        raise BadRequest("body must be a JSON object")
    kinds = [k for k in ("text", "audio", "file") if data.get(k) not in (None, "")]
    if len(kinds) != 1:
        raise BadRequest("send exactly one of text, audio, file")
    request: dict[str, Any] = {"session_id": data.get("session_id") if isinstance(data.get("session_id"), str) else None,
                               "language_hint": data.get("language_hint")}
    kind = kinds[0]
    if kind == "text":
        if not isinstance(data["text"], str) or len(data["text"]) > 2000:
            raise BadRequest("text must be a string of at most 2000 characters")
        request["text"] = data["text"]
        return request
    part = data[kind]
    if not isinstance(part, dict) or not isinstance(part.get("b64"), str):
        raise BadRequest(f"{kind} must be an object with b64")
    try:
        raw = base64.b64decode(part["b64"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BadRequest(f"{kind}.b64 is not valid base64") from exc
    if len(raw) > MAX_DECODED_BYTES:
        raise BadRequest(f"{kind} is larger than 10 MB")
    if kind == "file" and raw and not raw.startswith(b"%PDF"):
        part = {**part, "b64": ""}  # not a PDF: the backend answers with "upload a PDF"
    request[kind] = {"b64": part["b64"] if raw else "", "mime": str(part.get("mime") or ""),
                     "name": str(part.get("name") or "")[:200]}
    return request


class Handler(BaseHTTPRequestHandler):
    server_version = "PythiaWidget/1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - signature of the base class
        log.debug("%s %s", self.command, self.path.split("?")[0])  # path only, never bodies

    # --- GET ----------------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._json(HTTPStatus.OK, {"ok": True, "backend": "mock"})
        if path in ("/", "/index.html"):
            return self._file(STATIC_DIR / "index.html")
        if path == "/static/tokens.css":
            return self._file(TOKENS_CSS)
        if path.startswith("/static/"):
            name = path.removeprefix("/static/")
            target = (STATIC_DIR / name).resolve()
            if "/" not in name and target.parent == STATIC_DIR.resolve() and target.is_file():
                return self._file(target)
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    # --- POST ---------------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY_BYTES:
            self.close_connection = True
            return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large (max 10 MB)"})
        body = self.rfile.read(length)
        if path == "/api/turn":
            try:
                request = parse_turn(body)
            except BadRequest as exc:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            try:
                result = mock.respond(request)
            except Exception:  # noqa: BLE001 - never leak a trace to the browser
                log.exception("Backend failed")
                return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "backend failed"})
            if MOCK_DELAY_MS:
                time.sleep(MOCK_DELAY_MS / 1000)
            return self._json(HTTPStatus.OK, result)
        if path == "/api/reset":
            try:
                session_id = json.loads(body or b"{}").get("session_id")
            except (json.JSONDecodeError, AttributeError):
                session_id = None
            if isinstance(session_id, str):
                mock.reset(session_id)
            return self._json(HTTPStatus.OK, {"ok": True})
        self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    # --- Helpers ------------------------------------------------------------------
    def _headers(self, status: HTTPStatus, content_type: str, length: int) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "microphone=(self)")
        self.end_headers()

    def _json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(data))
        self.wfile.write(data)

    def _file(self, path: Path) -> None:
        data = path.read_bytes()
        self._headers(HTTPStatus.OK, CONTENT_TYPES.get(path.suffix, "application/octet-stream"), len(data))
        self.wfile.write(data)


def make_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pythia chat widget (mock backend)")
    parser.add_argument("--host", default=os.environ.get("WIDGET_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("WIDGET_PORT", "8000")))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    server = make_server(args.host, args.port)
    print(f"Widget (mock backend) at http://{args.host}:{args.port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
