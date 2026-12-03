"""Streamlit demo frontend (HA09), styled with the shared Pythia design tokens.

Start with `./scripts/run_demo.sh`. Branding rules: tab "Branding" of the
project sheet. Colors, fonts, spacing, radius and the focus ring come from
`tokens.css` only; `theme.css` maps them onto Streamlit's widgets.
"""

from __future__ import annotations

import html
import logging
import os
import threading
from pathlib import Path
from typing import Any

import streamlit as st

from app import mock
from core import pipeline

APP_DIR = Path(__file__).parent
log = logging.getLogger(__name__)

# Real pipeline when .env names a model; DEMO_MOCK=1 forces synthetic answers.
USE_MOCK = os.getenv("DEMO_MOCK") == "1" or not pipeline.is_available()
backend = mock if USE_MOCK else pipeline

# --- UI strings (all in one place) -------------------------------------------
TITLE = "PYTHIA"
EYEBROW = "Built on Apertus"
LABEL_QUESTION = "Deine Frage"
BTN_ASK = "Fragen"
BTN_CLEAR = "Leeren"
LOADING = "Apertus antwortet"
ERROR_LABEL = "Fehler"
ERROR_TEXT = "Die Antwort konnte nicht erstellt werden."
ERROR_HINT = "Prüfe die Verbindung und stelle die Frage noch einmal."
SOURCES = "Quellen"
NO_SOURCES = "Keine Quelle für diese Antwort."
MOCK_TAG = "Mock"
LIVE_TAG = "Apertus"
FOOTER = "Team Pythia · Built on Apertus · Studentisches Projekt"

# The error icon is drawn in theme.css (.app-error__icon): st.html strips inline SVG.
ERROR_ICON = '<span class="app-error__icon" aria-hidden="true"></span>'


def esc(value: Any) -> str:
    """Escape any dynamic text before it goes into HTML."""
    return html.escape(str(value), quote=True)


# --- Styling -------------------------------------------------------------------
def load_styles() -> None:
    """Inject tokens.css exactly once, then the Streamlit mapping in theme.css."""
    tokens = (APP_DIR / "tokens.css").read_text(encoding="utf-8")
    theme = (APP_DIR / "theme.css").read_text(encoding="utf-8")
    st.html(f"<style>{tokens}</style><style>{theme}</style>")


# --- Rendering -----------------------------------------------------------------
def header() -> None:
    st.html(
        '<header class="app-band app-band--header">'
        f'<p class="py-eyebrow">{esc(EYEBROW)}</p>'
        f'<h1 class="py-h1 app-wordmark">{esc(TITLE)}</h1>'
        "</header>"
    )


def footer() -> None:
    st.html(f'<footer class="app-band app-band--footer"><p>{esc(FOOTER)}</p></footer>')


def loading_html() -> str:
    return (
        '<div class="py-card app-loading" role="status">'
        f"<p>{esc(LOADING)}</p>"
        '<div class="app-progress" aria-hidden="true"><div class="app-progress__bar"></div></div>'
        "</div>"
    )


def error_html() -> str:
    return (
        '<div class="app-error" role="alert">'
        f'<div class="app-error__head">{ERROR_ICON}<strong>{esc(ERROR_LABEL)}</strong></div>'
        f"<p>{esc(ERROR_TEXT)}</p>"
        f"<p>{esc(ERROR_HINT)}</p>"
        "</div>"
    )


def sources_html(sources: list[dict[str, Any]]) -> str:
    """Source block under every answer, also when there are no sources."""
    if sources:
        items = "".join(
            f"<li><strong>{esc(s.get('document', ''))}</strong>"
            + (f", {esc(s['location'])}" if s.get("location") else "")
            + "</li>"
            for s in sources
        )
        # Numbered: position n matches the [n] citations in the answer.
        body = f"<ol>{items}</ol>"
    else:
        body = f"<p>{esc(NO_SOURCES)}</p>"
    return f'<aside class="py-sources" aria-label="{esc(SOURCES)}"><h2>{esc(SOURCES)}</h2>{body}</aside>'


def answer_html(result: dict[str, Any], is_mock: bool = USE_MOCK) -> str:
    tag = MOCK_TAG if is_mock else f"{LIVE_TAG} · {result.get('runtime_s', '?')} s"
    return (
        '<article class="py-card app-answer">'
        f'<span class="py-tag">{esc(tag)}</span>'
        f'<p class="app-answer__text">{esc(result["answer"])}</p>'
        f"{sources_html(result.get('sources', []))}"
        "</article>"
    )


@st.cache_resource
def warm_up_backend() -> threading.Thread:
    """Load the embedding model once per server in the background, so the
    page renders at once and the first question is fast."""
    thread = threading.Thread(target=pipeline.warm_up, name="warm-up", daemon=True)
    thread.start()
    return thread


# --- State ---------------------------------------------------------------------
def _clear() -> None:
    st.session_state["question"] = ""
    st.session_state["result"] = None
    st.session_state["error"] = False


def main() -> None:
    st.set_page_config(page_title="Pythia", layout="centered", initial_sidebar_state="collapsed")
    load_styles()
    if not USE_MOCK:
        warm_up_backend()

    st.session_state.setdefault("result", None)
    st.session_state.setdefault("error", False)

    header()

    with st.form("ask_form", border=True):
        question = st.text_area(LABEL_QUESTION, key="question", height=120)
        col_ask, col_clear, _ = st.columns([1, 1, 4])
        asked = col_ask.form_submit_button(BTN_ASK, type="primary")
        col_clear.form_submit_button(BTN_CLEAR, type="secondary", on_click=_clear)

    slot = st.empty()

    if asked and question.strip():
        slot.html(loading_html())
        try:
            st.session_state["result"] = backend.ask(question.strip())
            st.session_state["error"] = False
        except Exception:  # noqa: BLE001 - any backend failure shows the error state
            log.exception("Backend call failed")
            st.session_state["result"] = None
            st.session_state["error"] = True

    # Preview a state without typing: ?state=loading | error | answer
    preview = st.query_params.get("state")
    if preview == "loading":
        slot.html(loading_html())
    elif preview == "error" or st.session_state["error"]:
        slot.html(error_html())
    elif preview == "answer":
        slot.html(answer_html(mock.sample("Vorschau"), is_mock=True))
    elif st.session_state["result"] is not None:
        slot.html(answer_html(st.session_state["result"]))
    else:
        slot.empty()

    footer()


main()
