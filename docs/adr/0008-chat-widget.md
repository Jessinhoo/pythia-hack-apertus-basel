# ADR 0008: Chat widget as static page plus a standard-library JSON server

- **Date:** 2026-12-04
- **Status:** proposed
- **Sheet task:** JE3 (follow-ups JE4, JE5)

## Context

JE3 asks for a widget in the look of the customer portal, first with a mock: push-to-talk, chat,
upload of the bill, cost bar and handover card. JE4 connects it to the real pipeline and JE5 serves it
over HTTPS for the jury, who test without us on a laptop or a phone (plan: "the backend serves the
widget itself"). The Streamlit app (ADR 0001) stays the current demo.

Push-to-talk needs to hold a button down and record in the browser (MediaRecorder); the cost bar and
cards need markup Streamlit does not give without overriding its widget markup.

## Decision

- Static page in `src/widget/static/` (HTML, CSS, plain JS, no build step). Colors and fonts come from
  `src/app/tokens.css`, served as `/static/tokens.css`, so both frontends use one set of tokens.
- `src/widget/server.py`: `ThreadingHTTPServer` from the standard library, one JSON route `POST /api/turn`
  (`docs/schnittstellen.md`, section 6). Audio and PDF travel as base64 in JSON, as planned in the
  Tech-Bauplan ("JSON {session_id, audio_b64 oder text, language_hint}"). No new dependency.
- `src/widget/mock.py` answers every UI state. It reuses the real routing (`core.intents`), the number
  extraction and texts of `core.dialog` and the calculator, so the mock behaves like the pipeline;
  speech-to-text, reading the bill and handover contacts are mocked and marked "Mock".
- Start: `./src/scripts/run_demo.sh --widget` (port 8000, the port JE5 tunnels).
- All server text goes into the page with `textContent`, never as HTML.

## Rejected alternative(s)

- **Build the widget in Streamlit** (`st.audio_input`, `st.chat_message`): no real push-to-talk (click to
  start, click to stop), and the cards would need more CSS overrides on Streamlit's internal markup.
  Tim's audio input in Streamlit (branch feat/audio-input) stays the fallback for the jury.
- **FastAPI** (named in JE5): adds fastapi, uvicorn and python-multipart; one JSON route does not need it.
  Can still replace `server.py` later without changing the page.
- **Mock in JavaScript only**: the page would run from a file, but JE4 would then need a new API anyway
  and the mock would not use the real routing and calculator.

## Consequences

- Two frontends until the team decides which one the jury gets (Tim's log 04.12. 15:45).
- JE4 swaps `mock.respond` for `core.dialog.turn` plus `speech.stt.transcribe` in `server.py`, and needs
  the `calc`, `handover` and `bill` fields from the core (proposal in section 6, Tim decides).
- Handover contacts in the mock are placeholders; real ones come from `core/handover.py` (T5).
- The standard-library server is fine for a demo with a few parallel sessions, not for production
  (no TLS: JE5 puts Caddy or a tunnel in front).
