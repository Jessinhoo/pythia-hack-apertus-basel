"""Streamlit demo frontend (HA09), styled with the shared Pythia design tokens.

Start with `./scripts/run_demo.sh`. Look: styled after the public css.ch website
(values and sources in `tokens.css`), no CSS logo, marked as a prototype.
Colors, fonts, spacing, radius and the focus ring come from `tokens.css` only;
`theme.css` maps them onto Streamlit's widgets.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import html
import logging
import threading
from pathlib import Path
from typing import Any

import streamlit as st

from app import evaluation, extras, followup, links, mock
from core import dialog, handover, intents, pipeline
from knowledge import store
from speech import numbers

APP_DIR = Path(__file__).parent
log = logging.getLogger(__name__)

# --- UI strings (all in one place) -------------------------------------------
TITLE = "Pythia"
EYEBROW = "Prototyp für die CSS · Built on Apertus"
LEAD = "Fragen zu Franchise, Selbstbehalt und Spitalbeitrag. Mit Rechnung und Quelle."
LABEL_QUESTION = "Was möchten Sie wissen?"
PLACEHOLDER = "z. B. Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Was zahle ich?"
BTN_ASK = "Fragen"
BTN_CLEAR = "Leeren"
LABEL_RECORD = "Frage sprechen"
# Shown from the end of a recording until the text stands in the field (Flix on CPU: 5 to 15 s).
STT_LOADING = "Wird transkribiert …"
STT_ERROR = "Die Aufnahme konnte nicht verarbeitet werden. Bitte noch einmal aufnehmen oder die Frage tippen."
STT_EMPTY = "In der Aufnahme war keine Frage zu hören. Bitte noch einmal aufnehmen."
# Shown after a spoken franc amount; the bot computes only after "Ja" (core.dialog.amount_question).
# In the language of the question (STT result, else detected from the text), like the read-back itself.
AMOUNT_YES = {"de": "Ja, rechnen", "fr": "Oui, calculer", "it": "Sì, calcola", "en": "Yes, calculate",
              "pt": "Sim, calcular", "sq": "Po, llogarit", "sr": "Da, izračunaj", "es": "Sí, calcular"}
AMOUNT_NO = {"de": "Nein, korrigieren", "fr": "Non, corriger", "it": "No, correggi", "en": "No, correct",
             "pt": "Não, corrigir", "sq": "Jo, korrigjo", "sr": "Ne, ispravi", "es": "No, corregir"}
AMOUNT_FIX = {
    "de": "Korrigieren Sie den Betrag oben im Feld und tippen Sie dann auf «Fragen».",
    "fr": "Corrigez le montant dans le champ ci-dessus, puis appuyez sur «Fragen».",
    "it": "Corregga l'importo nel campo qui sopra e poi tocchi «Fragen».",
    "en": "Correct the amount in the field above, then tap «Fragen».",
    "pt": "Corrija o valor no campo acima e depois toque em «Fragen».",
    "sq": "Korrigjoni shumën në fushën më lart, pastaj prekni «Fragen».",
    "sr": "Ispravite iznos u polju iznad, zatim dodirnite «Fragen».",
    "es": "Corrija el importe en el campo de arriba y luego toque «Fragen».",
}
LABEL_UPLOAD = "Oder Audiodatei hochladen (wav, mp3, m4a)"
HEARD_NOTE = "Erkannt mit {model} in {seconds} s"
HEARD_DIGITS = "Zahlwörter in Ziffern umgewandelt"
HEARD_TERMS = "Fachwörter vereinheitlicht ({terms})"
VIEW_ASK = "Fragen"
VIEW_EVAL = "Evaluation"
LOADING = "Apertus antwortet"
ERROR_LABEL = "Fehler"
ERROR_TEXT = "Die Antwort konnte nicht erstellt werden."
ERROR_HINT = "Bitte prüfen Sie die Verbindung und stellen Sie die Frage noch einmal."
SOURCES = "Quellen"
NO_SOURCES = "Keine Quelle für diese Antwort."
# Jury simulation 05.12.: on French answers the source block still said "Quellen". pt/sq not checked by
# native speakers.
SOURCES_BY_LANGUAGE = {"de": SOURCES, "fr": "Sources", "it": "Fonti", "en": "Sources", "pt": "Fontes", "sq": "Burimet", "sr": "Izvori", "es": "Fuentes"}
NO_SOURCES_BY_LANGUAGE = {
    "de": NO_SOURCES, "fr": "Pas de source pour cette réponse.", "it": "Nessuna fonte per questa risposta.",
    "en": "No source for this answer.", "pt": "Sem fonte para esta resposta.", "sq": "Asnjë burim për këtë përgjigje.",
    "sr": "Nema izvora za ovaj odgovor.",
    "es": "Sin fuente para esta respuesta.",
}
ABSTAIN_TAG = "Keine Quelle"
ABSTAIN_TEXT = "Dazu finde ich in den hinterlegten Dokumenten keine Quelle."
ABSTAIN_HINT = (
    "Pythia beantwortet Fragen zu Franchise, Selbstbehalt und Spitalbeitrag in der Grundversicherung. "
    "Formulieren Sie die Frage etwas anders oder probieren Sie eines dieser Beispiele."
)
SEARCHED = "Durchsucht"
MOCK_TAG = "Mock"
LIVE_TAG = "Apertus"
CODE_TAG = "Rechner"  # answer computed and worded in code, no model wording
TOOL_TAG = "Apertus liest die Beträge · Rechner rechnet"  # Apertus tool call, wording from the calculator
VERIFIED = "Zitate geprüft"
REVIEW_LABEL = "Nicht bestätigt"
REVIEW_TEXT = "Mindestens ein Zitat steht so nicht in den Quellen. Bitte prüfen Sie die Antwort."
HELP_TITLE = "Hilfe erhalten"
# As on css.ch and in the myCSS app (read 05.12.2026); a tap starts the call on a phone.
HELP_LINES = (
    ("Contact Center (Mo–Fr, 8 bis 18 Uhr)", "0844 277 277", "tel:+41844277277"),
    ("24h medizinische Beratung", "+41 58 277 77 77", "tel:+41582777777"),
    ("Notruf", "144", "tel:144"),
)
# Button and card texts per language (de/fr/it/en); numbers stay as above. Others fall back to German.
HELP_TEXT = {
    "de": ("Benötigen Sie Hilfe?", "Hilfe erhalten",
           ("Contact Center (Mo–Fr, 8 bis 18 Uhr)", "24h medizinische Beratung", "Notruf")),
    "fr": ("Besoin d'aide ?", "Obtenir de l'aide",
           ("Contact Center (lu–ve, 8 à 18 h)", "Conseil médical 24h/24", "Urgences")),
    "it": ("Ha bisogno di aiuto?", "Ottenere aiuto",
           ("Contact Center (lu–ve, 8–18)", "Consulenza medica 24 ore su 24", "Emergenza")),
    "en": ("Need help?", "Get help",
           ("Contact Center (Mon–Fri, 8 am to 6 pm)", "24h medical advice", "Emergency")),
}
FOOTER = "Team Pythia · Hack Apertus Basel 2026 · Prototyp, kein offizielles Angebot der CSS"
EXAMPLES_LABEL = "Probieren Sie zum Beispiel"
TRANSLATE_LABEL = "Antwort übersetzen"
TRANSLATING = "Apertus übersetzt"
TRANSLATION_NOTE = "Übersetzung durch Apertus. Massgebend ist die Antwort oben mit den geprüften Quellen."
TRANSLATION_FAILED = "Die Übersetzung konnte nicht sicher erstellt werden (Beträge müssen gleich bleiben)."
AUDIO_TYPES = (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm")  # as speech.stt.AUDIO_SUFFIXES
LOGO = APP_DIR / "assets" / "hack-apertus-logo.svg"
LOGO_ALT = "Hack Apertus"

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
def logo_html() -> str:
    """Event logo top right of the header (see assets/README.md for source and terms); '' if missing."""
    if not LOGO.exists():
        return ""
    data = base64.b64encode(LOGO.read_bytes()).decode("ascii")
    return f'<img class="app-logo" src="data:image/svg+xml;base64,{data}" alt="{esc(LOGO_ALT)}">'


def header() -> None:
    st.html(
        '<header class="app-band app-band--header">'
        f"{logo_html()}"
        f'<p class="py-eyebrow">{esc(EYEBROW)}</p>'
        f'<h1 class="py-h1 app-wordmark">{esc(TITLE)}</h1>'
        f'<p class="app-lead">{esc(LEAD)}</p>'
        "</header>"
    )


def help_html(language: str = "de") -> str:
    """Card in the help popover (myCSS style): title, then one tappable tel: row per number."""
    _, title, labels = HELP_TEXT.get(language, HELP_TEXT["de"])
    rows = "".join(
        f'<a href="{esc(href)}"><span>{esc(label)}<br><strong>{esc(number)}</strong></span>'
        '<span class="app-help__arrow" aria-hidden="true">›</span></a>'
        for label, (_, number, href) in zip(labels, HELP_LINES)
    )
    return (f'<nav class="app-help" aria-label="{esc(title)}" lang="{esc(language)}">'
            f'<p class="app-help__title">{esc(title)}</p>{rows}</nav>')


def help_button(language: str, key: str) -> None:
    """Same «Benötigen Sie Hilfe?» button everywhere (Tim, 05.12.); the numbers open in a popover."""
    label = HELP_TEXT.get(language, HELP_TEXT["de"])[0]
    with st.container(key=key):
        with st.popover(label, icon=":material/call:"):
            st.html(help_html(language))


def footer() -> None:
    with st.container(key="footer_help"):
        help_button("de", "help_footer")
    st.html(f'<footer class="app-band app-band--footer"><p>{esc(FOOTER)}</p></footer>')


def loading_html(text: str = LOADING) -> str:
    return (
        '<div class="py-card app-loading" role="status">'
        f"<p>{esc(text)}</p>"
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


# Readable names for the source list (Jack's phone test 04.12.: "calc, explanation" and
# "Franchise, Franchise" said nothing to a caller). Unknown documents keep their index title.
# The cap for children is CHF 350 (jury simulation 05.12.: a child case was computed with 350, but the line said 700).
CALC_SOURCE = ("Berechnung", "Rechner: Franchise, dann 10 % Selbstbehalt, höchstens CHF 700 pro Jahr (Kinder CHF 350)")
CALC_SOURCE_BY_LANGUAGE = {
    "de": CALC_SOURCE,
    "fr": ("Calcul", "Calculateur : franchise, puis 10 % de quote-part, au maximum CHF 700 par an (enfants CHF 350)"),
    "it": ("Calcolo", "Calcolatore: franchigia, poi 10 % di aliquota, al massimo CHF 700 all'anno (bambini CHF 350)"),
    "en": ("Calculation", "Calculator: deductible, then 10 % share, at most CHF 700 a year (children CHF 350)"),
    "pt": ("Cálculo", "Calculadora: franquia, depois 10 % de participação, no máximo CHF 700 por ano (crianças CHF 350)"),
    "sq": ("Llogaritja", "Kalkulatori: franshiza, pastaj 10 % pjesëmarrje, maksimumi CHF 700 në vit (fëmijët CHF 350)"),
    "sr": ("Izračun", "Kalkulator: franšiza, zatim 10 % participacije, najviše CHF 700 godišnje (djeca CHF 350)"),
    "es": ("Cálculo", "Calculadora: franquicia, luego 10 % de copago, como máximo CHF 700 al año (niños CHF 350)"),
}
DOCUMENT_NAMES = {
    "kvg_kostenbeteiligung_de.md": "Kostenbeteiligung nach KVG",
    "kvg_participation_fr.md": "Participation aux coûts (LAMal)",
}


def source_label(citation: dict[str, Any], language: str = "de") -> tuple[str, str]:
    """(document, location) as shown to the caller."""
    source = str(citation.get("source", ""))
    if source.startswith("calc"):
        return CALC_SOURCE_BY_LANGUAGE.get(language, CALC_SOURCE)
    name = DOCUMENT_NAMES.get(source.split("#", 1)[0]) or store.document_title(source)
    location = str(citation.get("location") or "")
    return name, "" if location == name else location


def sources_html(citations: list[dict[str, Any]], language: str = "de") -> str:
    """Source block under every answer, also when there are no sources:
    document, location and the verbatim quote the verifier checked (each source once).

    Outside German the calculator's quote (a German formula) is not shown: the calculation steps
    above already show it in the caller's language (jury simulation 05.12.). Verification is unchanged."""
    unique = list({(c.get("source"), c.get("quote")): c for c in citations}.values())
    if language != "de":
        unique = [dict(c, quote="") if str(c.get("source", "")).startswith("calc") else c for c in unique]
    if unique:
        items = "".join(
            f"<li><strong>{esc(name)}</strong>"
            + (f", {esc(location)}" if location else "")
            + (f'<br><q class="app-quote">{esc(c["quote"])}</q>' if c.get("quote") else "")
            + "</li>"
            for c in unique
            for name, location in [source_label(c, language)]
        )
        body = f"<ul>{items}</ul>"
    else:
        body = f"<p>{esc(NO_SOURCES_BY_LANGUAGE.get(language, NO_SOURCES))}</p>"
    title = SOURCES_BY_LANGUAGE.get(language, SOURCES)
    return f'<aside class="py-sources" aria-label="{esc(title)}"><h2>{esc(title)}</h2>{body}</aside>'


def searched_titles() -> list[str]:
    """Documents the search covered; [] if they cannot be listed (never crash the page)."""
    try:
        return store.document_titles()
    except Exception:  # noqa: BLE001 - a broken index must not hide the answer
        log.exception("Could not list documents")
        return []


def abstained_html(titles: list[str]) -> str:
    """Fixed text for `abstained` instead of the model's own wording: says
    clearly that the documents hold no source and which documents were searched."""
    if titles:
        items = "".join(f"<li>{esc(t)}</li>" for t in titles)
        searched = (
            f'<aside class="py-sources" aria-label="{esc(SEARCHED)}">'
            f"<h2>{esc(SEARCHED)}</h2><ul>{items}</ul></aside>"
        )
    else:
        searched = sources_html([])
    return (
        f'<p class="app-answer__text">{esc(ABSTAIN_TEXT)}</p>'
        f"<p>{esc(ABSTAIN_HINT)}</p>"
        f"{searched}"
    )


def answer_html(result: dict[str, Any]) -> str:
    """answered / needs_review / abstained (docs/schnittstellen.md, section 2).
    Only `answered` is shown as confirmed; `needs_review` carries a warning."""
    meta = result.get("meta", {})
    seconds = f"{meta.get('latency_ms', 0) / 1000:.1f} s"
    if meta.get("backend") == "mock":
        tag = MOCK_TAG
    elif meta.get("answer_source") == "apertus_tool":
        tag = f"{TOOL_TAG} · {seconds}"
    elif meta.get("answer_source") == "code":
        tag = f"{CODE_TAG} · {seconds}"  # be honest: Apertus did not write this answer
    else:
        tag = f"{LIVE_TAG} · {seconds}"
    if result["status"] == "answered":
        tag += f" · {VERIFIED}"
    elif result["status"] == "abstained" and result.get("intent") == "off_topic":
        # Outside the topic: a friendly card, not "no source found" (nothing was searched).
        return extras.off_topic_html(result.get("language", "de"))
    elif result["status"] == "abstained":
        tag += f" · {ABSTAIN_TAG}"
        return (
            '<article class="py-card app-answer">'
            f'<span class="py-tag">{esc(tag)}</span>'
            f"{abstained_html(searched_titles())}"
            "</article>"
        )
    tag_class = "py-tag py-tag--ok" if result["status"] == "answered" else "py-tag"
    review = ""
    if result["status"] == "needs_review":
        review = (
            '<div class="app-review" role="note">'
            f'<div class="app-review__head">{ERROR_ICON}<strong>{esc(REVIEW_LABEL)}</strong></div>'
            f"<p>{esc(REVIEW_TEXT)}</p>"
            "</div>"
        )
    return (
        '<article class="py-card app-answer">'
        f'<span class="{tag_class}">{esc(tag)}</span>'
        f"{review}"
        f'<p class="app-answer__text">{links.linkify(str(result["answer"]))}</p>'
        f'<p class="app-ai-notice">{esc(handover.AI_NOTICE.get(result.get("language"), handover.AI_NOTICE["de"]))}</p>'
        f"{calculation_html(result)}"
        f"{sources_html(result.get('citations', []), str(result.get('language') or 'de'))}"
        "</article>"
    )


def calculation_html(result: dict[str, Any]) -> str:
    """Cost bar and calculation steps for a confirmed calculator answer, else ''."""
    calc = extras.calculation(result)
    if calc is None:
        return ""
    language = result.get("language", "de")
    return f'<div class="app-calc">{extras.cost_bar_html(calc, language)}{extras.steps_html(calc, language)}</div>'


def _warm_up() -> None:
    if store.backend() == "vector":
        store.search("warm-up", 1)


@st.cache_resource
def warm_up_backend() -> threading.Thread:
    """Load the embedding model (~10-30 s) once per server in the background,
    so the page renders at once and the first question is fast."""
    thread = threading.Thread(target=_warm_up, name="warm-up", daemon=True)
    thread.start()
    return thread


# --- State ---------------------------------------------------------------------
def _clear() -> None:
    st.session_state["question"] = ""
    # A recorder's value cannot be set from code; a new key gives an empty recorder.
    st.session_state["recorder_round"] = st.session_state.get("recorder_round", 0) + 1
    st.session_state.pop("audio_digest", None)
    st.session_state["result"] = None
    st.session_state["error"] = False
    st.session_state["translate"] = None
    st.session_state["amount_check"] = None
    st.session_state["amount_fix"] = False
    st.session_state["amount_lang"] = "de"
    st.session_state["heard"] = None


def amount_language(transcript: dict[str, Any]) -> str:
    """Language for the read-back and its buttons: the one speech recognition reported, else from the text."""
    language = transcript.get("language")
    return language if language in AMOUNT_YES else intents.language(transcript.get("text", ""))


def _amount_yes() -> None:
    """The heard amounts are right: ask the question as it stands in the field."""
    st.session_state["pending"] = st.session_state.get("question", "")
    st.session_state["amount_check"] = None


def _amount_no() -> None:
    st.session_state["amount_check"] = None
    st.session_state["amount_fix"] = True


def amount_check_row(question: str, language: str = "de") -> None:
    """Read-back of a spoken amount with Ja/Nein; nothing is computed before "Ja"."""
    language = language if language in AMOUNT_YES else "de"
    with st.container(border=True, key="amount_check"):
        st.html(f'<p class="app-amount__text" role="status" lang="{esc(language)}">{esc(question)}</p>')
        with st.container(horizontal=True, key="amount_row"):
            st.button(AMOUNT_YES[language], type="primary", key="amount_yes", on_click=_amount_yes)
            st.button(AMOUNT_NO[language], type="secondary", key="amount_no", on_click=_amount_no)


def model_label(heard: dict[str, Any]) -> str:
    """Short name of the speech model that was used (STT_MODEL_DE for German, else STT_MODEL)."""
    name = str(heard.get("model", "")).lower()
    if "flix" in name:
        return "Flix (Schweizerdeutsch)"
    if "gcoli" in name or "swiss-german" in name:
        return "gcoli (Schweizerdeutsch)"
    return f"Whisper ({heard.get('language', '?')})"


def heard_html(heard: dict[str, Any]) -> str:
    parts = [HEARD_NOTE.format(model=model_label(heard), seconds=f"{heard.get('latency_ms', 0) / 1000:.1f}")]
    raw = heard.get("text_raw")
    if raw and numbers.words_to_digits(raw) != raw:
        parts.append(HEARD_DIGITS)
    if heard.get("terms_fixed"):
        parts.append(HEARD_TERMS.format(terms=", ".join(dict.fromkeys(heard["terms_fixed"]))))
    return f'<p class="app-heard">{esc(" · ".join(parts))}</p>'


def _use_example(question: str) -> None:
    """Example button: put the question into the field and ask it on this rerun."""
    st.session_state["question"] = question
    st.session_state["pending"] = question
    st.session_state["amount_check"] = None  # typed example, nothing heard
    st.session_state["amount_fix"] = False
    st.session_state["heard"] = None


def examples_row(language: str = "de") -> None:
    """Example questions as small pill buttons; a click asks the question."""
    with st.container(key="examples"):
        st.html(f'<p class="app-examples__label">{esc(EXAMPLES_LABEL)}</p>')
        for i, question in enumerate(extras.examples(language)):
            st.button(question, key=f"example_{i}", type="tertiary", on_click=_use_example, args=(question,))


def translation_row(result: dict[str, Any]) -> None:
    """Translate the answer into another language with Apertus (cached per run and language)."""
    original = result.get("language", "de")
    options = [code for code in extras.LANGUAGES if code != original]
    with st.container(key="translate_row"):
        target = st.pills(TRANSLATE_LABEL, options, key="translate",
                          format_func=lambda code: extras.LANGUAGES[code])
        if not target:
            return
        cache = st.session_state.setdefault("translations", {})
        cache_key = (result.get("meta", {}).get("run_id"), target)
        if cache_key not in cache:
            spot = st.empty()
            spot.html(loading_html(TRANSLATING))
            cache[cache_key] = extras.translate(result["answer"], target)
            spot.empty()
        translated = cache[cache_key]
        if translated is None:
            st.html(f'<p class="app-translation__note">{esc(TRANSLATION_FAILED)}</p>')
        else:
            st.html(
                f'<div class="app-translation" lang="{esc(target)}">'
                f'<p class="app-translation__text">{esc(translated)}</p>'
                f'<p class="app-translation__note">{esc(TRANSLATION_NOTE)}</p></div>'
            )


def followup_box(history: list[dict[str, Any]]) -> None:
    """Summary to take along (download, own mail, own WhatsApp) and advice by a person.
    Shown only after the caller's consent; Pythia sends and stores nothing (app/followup.py)."""
    language = followup.language_of(history)
    t = followup.text(language)
    with st.container(key="followup"):
        # Open by default: closed, the box was easy to miss under the answer (Tim, 05.12. live test).
        with st.expander(t["box"], expanded=True):
            agreed = st.checkbox(t["consent"], key="followup_consent")
            st.html(f'<p class="app-translation__note" lang="{esc(language)}">{esc(t["privacy"])}</p>')
            if agreed:
                with st.container(horizontal=True, key="followup_row"):
                    st.download_button(t["download"], followup.summary(history, language, source_label),
                                       file_name="pythia-zusammenfassung.txt", mime="text/plain",
                                       key="followup_download")
                    st.link_button(t["mail"], followup.mail_link(history, language, source_label))
                    st.link_button(t["whatsapp"], followup.whatsapp_link(history, language, source_label))
                    st.download_button(t["pdf"], followup.html_page(history, language, source_label),
                                       file_name="pythia-zusammenfassung.html", mime="text/html",
                                       key="followup_pdf")
            st.html(
                f'<div class="app-followup__advice" lang="{esc(language)}"><p><strong>{esc(t["advice_title"])}</strong></p>'
                f'<p>{esc(t["advice_text"])}</p></div>'
            )
            with st.container(horizontal=True, key="followup_advice"):
                help_button(language, "help_followup")
                st.link_button(t["agency"], followup.AGENCIES)
            if agreed:  # the request carries the summary: only after consent, like mail/WhatsApp
                st.html(f'<p lang="{esc(language)}"><strong>{esc(t["appt_title"])}</strong></p>')
                with st.container(horizontal=True, key="followup_appt"):
                    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
                    day = st.date_input(t["appt_day"], value=tomorrow, min_value=tomorrow, key="followup_day",
                                        format="DD.MM.YYYY")
                    slot = st.radio(t["appt_slot"], ["am", "pm"], format_func=lambda k: t[k], key="followup_slot")
                    channel = st.radio(t["appt_channel"], ["callback", "visit"], format_func=lambda k: t[k],
                                       key="followup_channel")
                when = day.strftime("%d.%m.%Y")
                st.caption(t["appt_text"])
                st.code(followup.appointment_text(history, when, slot, channel, language, source_label), language=None,
                        wrap_lines=True)
                with st.container(horizontal=True, key="followup_appt_send"):
                    st.link_button(t["appt_form"], followup.CONTACT_FORM)
                    st.link_button(t["appt_mail"], followup.appointment_mail(history, when, slot, channel, language,
                                                                              source_label))
                st.html(f'<p class="app-translation__note" lang="{esc(language)}">{esc(t["appt_note"])}</p>')


def _answer(question: str, slot: Any) -> None:
    """Run the pipeline and keep the result (or the error flag) in the session."""
    slot.html(loading_html())
    st.session_state["translate"] = None
    try:
        result = pipeline.run(question)
    except Exception:  # noqa: BLE001 - run() returns errors, but never crash the page
        log.exception("Pipeline crashed")
        result = None
    if result is None or result["status"] == "error":
        if result is not None:
            log.warning("Pipeline error (run %s): %s", result["meta"].get("run_id"), result["answer"])
        st.session_state["result"] = None
        st.session_state["error"] = True
    else:
        st.session_state["result"] = result
        st.session_state["error"] = False
        # Kept only in this browser session, for the summary the caller can take along (app/followup.py).
        followup.add(st.session_state.setdefault("history", []), question, result)


def _transcribe(data: bytes, name: str, slot: Any) -> dict[str, Any] | None:
    """Audio bytes -> speech.stt result (text with digits, model, latency). Notice and None on failure."""
    from speech import stt  # heavy import, only when audio is used

    slot.html(loading_html(STT_LOADING))
    suffix = Path(name or "audio.wav").suffix or ".wav"
    try:
        heard = stt.transcribe_bytes(data, suffix)
    except Exception:  # noqa: BLE001 - a broken recording must not crash the page
        log.exception("Transcription failed")
        st.warning(STT_ERROR)
        slot.empty()
        return None
    log.info("STT %s ms, language %s", heard["latency_ms"], heard["language"])
    if not heard["text"].strip():
        st.warning(STT_EMPTY)
        slot.empty()
        return None
    return heard


def main() -> None:
    st.set_page_config(page_title="Pythia", layout="centered", initial_sidebar_state="collapsed")
    load_styles()
    warm_up_backend()

    st.session_state.setdefault("result", None)
    st.session_state.setdefault("error", False)

    header()

    # Two views: the bot and the measured numbers (?view=evaluation links straight to the second).
    start = VIEW_EVAL if st.query_params.get("view") == "evaluation" else VIEW_ASK
    view = st.segmented_control("Ansicht", [VIEW_ASK, VIEW_EVAL], default=start, key="view",
                                label_visibility="collapsed")
    if view == VIEW_EVAL:
        st.html(evaluation.page_html())
        footer()
        return

    # A finished transcription is put into the question field on the rerun after it, because
    # a widget's value can only be set before the widget is drawn. The user sees and can
    # correct exactly what was understood (Standard German for Swiss German, else fr/it).
    transcript = st.session_state.pop("transcript", None)
    if transcript:
        text = transcript["text"].strip()
        st.session_state["question"] = text
        st.session_state["heard"] = transcript
        st.session_state["amount_fix"] = False
        # A heard franc amount is read back once before anything is computed: speech
        # recognition can mishear a number. Without an amount the question is asked at once.
        st.session_state["amount_lang"] = amount_language(transcript)
        st.session_state["amount_check"] = dialog.amount_question(text, st.session_state["amount_lang"])
        if not st.session_state["amount_check"]:
            st.session_state["pending"] = text

    # Not an st.form: a recorder inside a form would only report on submit, and speech
    # is the main input, so the microphone sits in the card next to the buttons.
    with st.container(border=True, key="ask_form"):
        # Status and «Erkannt mit …» above the field, so a phone shows them without scrolling (Tim, 05.12.).
        stt_slot = st.empty()
        if st.session_state.get("heard"):
            st.html(heard_html(st.session_state["heard"]))
        question = st.text_area(LABEL_QUESTION, key="question", height=120, placeholder=PLACEHOLDER)
        with st.container(horizontal=True, key="ask_row"):
            asked = st.button(BTN_ASK, type="primary", key="ask")
            st.button(BTN_CLEAR, type="secondary", key="clear", on_click=_clear)
            recorded = st.audio_input(LABEL_RECORD, key=f"recorded_{st.session_state.get('recorder_round', 0)}",
                                      label_visibility="collapsed")
        # The jury also tests with audio files (CSS workshop, 04.12.).
        uploaded = st.file_uploader(LABEL_UPLOAD, type=[s.lstrip(".") for s in AUDIO_TYPES],
                                    key=f"uploaded_{st.session_state.get('recorder_round', 0)}")

    amount_check = st.session_state.get("amount_check")
    amount_lang = st.session_state.get("amount_lang", "de")
    if asked:
        st.session_state["amount_check"], st.session_state["amount_fix"] = None, False
    elif amount_check:
        amount_check_row(amount_check, amount_lang)
    elif st.session_state.get("amount_fix"):
        fix = AMOUNT_FIX.get(amount_lang, AMOUNT_FIX["de"])
        st.html(f'<p class="app-amount__fix" role="status" lang="{esc(amount_lang)}">{esc(fix)}</p>')

    slot = st.empty()

    if asked and question.strip():
        _answer(question.strip(), slot)

    pending = st.session_state.pop("pending", None)
    if pending:
        _answer(pending, slot)

    audio = recorded or uploaded
    if audio is not None:
        data = audio.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        # Widgets keep their value across reruns: transcribe each recording only once.
        if digest != st.session_state.get("audio_digest"):
            st.session_state["audio_digest"] = digest
            heard = _transcribe(data, audio.name, stt_slot)
            if heard:
                st.session_state["transcript"] = heard
                st.rerun()  # draw the field with the transcript, then answer it (see above)

    # Preview a state without typing: ?state=loading | error | answer | review | abstained | offtopic
    preview = st.query_params.get("state")
    if preview == "loading":
        slot.html(loading_html())
    elif preview == "error" or st.session_state["error"]:
        slot.html(error_html())
    elif preview in ("answer", "review", "abstained"):
        slot.html(answer_html(mock.sample(preview)))
    elif preview == "offtopic":
        slot.html(answer_html(pipeline.run("spielt barcelona morgen?")))
    elif st.session_state["result"] is not None:
        slot.html(answer_html(st.session_state["result"]))
    else:
        slot.empty()

    result = st.session_state["result"] if not preview else None
    if preview in ("abstained", "offtopic") or result is None or result["status"] == "abstained":
        examples_row(result.get("language", "de") if result else "de")
    elif result["status"] in ("answered", "needs_review"):
        translation_row(result)
    if not preview and st.session_state.get("history"):
        followup_box(st.session_state["history"])

    footer()


main()
