"""Mock backend for the chat widget (JE3): every UI state without a model or Whisper.

`respond(request)` takes the widget request (docs/schnittstellen.md, section 6)
and returns the standard output (section 2) plus the dialog fields (section 1)
and the widget fields proposed in section 6 (`transcript`, `calc`, `handover`,
`bill`). JE4 replaces this module with `core.dialog.turn` + `speech.stt`.

What is real and what is mocked:
- Real, no model: routing (`core.intents`), number extraction and texts of the
  calculation dialog (`core.dialog`), the calculator (`tools.calculator`).
- Mocked: speech-to-text (fixed transcripts of the CSS test cases), reading an
  uploaded bill (values of the two synthetic CSS bills, chosen by file name),
  explanations (fixed quotes that stand verbatim in src/data/docs), and the
  handover contacts (placeholders, marked "Mock").

Sessions live in memory only, like `core.dialog`. Nothing is logged.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from collections import OrderedDict
from typing import Any

from core import dialog, intents
from tools.calculator import ADULT_FRANCHISES, CHILD_FRANCHISES, SELBSTBEHALT_CAP, cost_share

MAX_SESSIONS = 500
LANGUAGES = ("de", "fr", "it")

# --- Fixed content ------------------------------------------------------------------
# Quotes must stand verbatim in src/data/docs (checked by src/tests/test_widget.py).
QUOTES = {
    "de": {
        "franchise": ("kvg_kostenbeteiligung_de.md#1", "Franchise",
                      "Erst wenn die Franchise erreicht ist, beteiligt sich die Grundversicherung an den Kosten."),
        "selbstbehalt": ("kvg_kostenbeteiligung_de.md#2", "Selbstbehalt",
                         "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der "
                         "weiteren Kosten."),
        "choice": ("kvg_kostenbeteiligung_de.md#1", "Franchise",
                   "Wer eine höhere Franchise wählt, bezahlt eine tiefere Prämie, trägt aber im Krankheitsfall mehr "
                   "Kosten selbst."),
    },
    "fr": {
        "franchise": ("kvg_participation_fr.md#1", "Franchise",
                      "L'assurance de base ne participe aux coûts qu'une fois la franchise atteinte."),
        "selbstbehalt": ("kvg_participation_fr.md#2", "Quote-part",
                         "Après la franchise, les personnes assurées paient une quote-part de 10 pour cent des "
                         "frais suivants."),
        "choice": ("kvg_participation_fr.md#1", "Franchise",
                   "Une franchise plus élevée donne une prime plus basse, mais la personne assurée paie davantage "
                   "de frais elle-même en cas de maladie."),
    },
}

TEXTS = {
    "de": {
        "explain": "Zuerst bezahlen Sie Ihre Rechnungen selbst, bis die Franchise erreicht ist. Danach bezahlen Sie "
                   "10 % Selbstbehalt auf die weiteren Kosten, den Rest übernimmt die Versicherung.",
        "no_recommendation": "Eine persönliche Empfehlung gebe ich nicht. Wichtig für die Wahl: Eine höhere "
                             "Franchise senkt die Prämie, Sie tragen im Krankheitsfall aber mehr selbst. Für eine "
                             "persönliche Beratung verbinde ich Sie gerne mit dem Kundenservice.",
        "abstained": "Dazu finde ich in den hinterlegten Dokumenten keine Quelle.",
        "bill": "Ich habe Ihre Abrechnung gelesen: {title}. Rechnung CHF {costs}, Franchise CHF {franchise}. ",
        "audio_empty": "Ich habe nichts verstanden. Bitte halten Sie die Sprechtaste gedrückt und sprechen Sie.",
        "bad_file": "Diese Datei kann ich nicht lesen. Bitte laden Sie die Abrechnung als PDF hoch.",
    },
    "fr": {
        "explain": "Vous payez d'abord vos factures vous-même jusqu'à ce que la franchise soit atteinte. Ensuite, "
                   "vous payez une quote-part de 10 % des frais suivants, l'assurance prend en charge le reste.",
        "no_recommendation": "Je ne donne pas de recommandation personnelle. Important pour le choix : une "
                             "franchise plus élevée baisse la prime, mais vous payez davantage en cas de maladie. "
                             "Pour un conseil personnel, je vous mets volontiers en relation avec le service clientèle.",
        "abstained": "Je ne trouve pas de source à ce sujet dans les documents disponibles.",
        "bill": "J'ai lu votre décompte : {title}. Facture CHF {costs}, franchise CHF {franchise}. ",
        "audio_empty": "Je n'ai rien compris. Maintenez la touche enfoncée et parlez.",
        "bad_file": "Je ne peux pas lire ce fichier. Veuillez télécharger le décompte en PDF.",
    },
}
TEXTS["it"] = TEXTS["de"]  # the mock has no Italian knowledge texts; dialog texts come from core.dialog

# Mock speech-to-text: the n-th recording of a session returns the n-th transcript
# (CSS test cases 2 and 1, wording from data/data_description.md).
TRANSCRIPTS = (
    ("de", "Nehmen wir an, meine Franchise beträgt 300 Franken und ich bekomme eine Arztrechnung über "
           "1000 Franken. Wie viel müsste ich selber bezahlen?"),
    ("de", "Können Sie mir bitte einfach erklären, was der Unterschied zwischen Franchise und Selbstbehalt ist?"),
)

# Values of the two synthetic CSS bills (data/synthetic_leistungsabrechnung*.pdf, Apache-2.0).
# Header (name, address, numbers) is left out on purpose: the widget never shows personal data.
BILLS = {
    "v1": {
        "title": "Leistungsabrechnung Grundversicherung (ambulant), Beispiel Anna",
        "date": "15.11.2026",
        "franchise": 500.0,
        "positions": [
            {"label": "Konsultation", "amount": 180.0},
            {"label": "Laboruntersuchung", "amount": 420.0},
            {"label": "Röntgenaufnahme", "amount": 600.0},
        ],
    },
    "v2": {
        "title": "Leistungsabrechnung Grundversicherung (ambulant), Beispiel Lea",
        "date": "15.11.2026",
        "franchise": 2500.0,
        "positions": [
            {"label": "Konsultation", "amount": 180.0},
            {"label": "Laboruntersuchung", "amount": 420.0},
            {"label": "Röntgenaufnahme", "amount": 600.0},
        ],
    },
}

# Handover channels. Contacts are placeholders until JE4 takes them from core/handover.py.
CHANNELS = {
    "service": {"de": ("Kundenservice", "Persönliche Beratung zu Franchise, Vertrag und Prämie"),
                "fr": ("Service clientèle", "Conseil personnel sur la franchise, le contrat et la prime"),
                "contact": "Telefon 0800 000 000 (Mock)", "hours": "Mo–Fr 8–18 Uhr (Mock)"},
    "medical": {"de": ("Medizinische Beratung 24/7", "Für medizinische Fragen, rund um die Uhr"),
                "fr": ("Conseil médical 24/7", "Pour les questions médicales, 24 h sur 24"),
                "contact": "Telefon 0800 000 001 (Mock) · Notfall 144", "hours": "24/7"},
}
_MEDICAL = re.compile(r"(notfall|schmerz|medizin|symptom|urgence|douleur|médical|urgenza|dolore)", re.I)
_YES = re.compile(r"^\W*(ja|genau|stimmt|richtig|korrekt|passt|oui|exact|exactement|d['’]accord|sì|si|esatto)\b", re.I)
_NO = re.compile(r"^\W*(nein|stimmt nicht|falsch|non|faux|no|sbagliato)\b", re.I)
_TOPIC = re.compile(r"(franchise|selbstbehalt|quote-part|franchigia|aliquota)", re.I)


# --- Sessions ---------------------------------------------------------------------
class _Session:
    def __init__(self, session_id: str) -> None:
        self.id = session_id
        self.slots: dict[str, Any] = {}
        self.awaiting_confirmation = False
        self.recordings = 0
        self.language = "de"


_SESSIONS: OrderedDict[str, _Session] = OrderedDict()
_LOCK = threading.Lock()


def _session(session_id: str | None) -> _Session:
    with _LOCK:
        if session_id and session_id in _SESSIONS:
            _SESSIONS.move_to_end(session_id)
            return _SESSIONS[session_id]
        session = _Session(uuid.uuid4().hex)
        _SESSIONS[session.id] = session
        while len(_SESSIONS) > MAX_SESSIONS:
            _SESSIONS.popitem(last=False)
        return session


def reset(session_id: str) -> None:
    with _LOCK:
        _SESSIONS.pop(session_id, None)


# --- Entry point ------------------------------------------------------------------
def respond(request: dict[str, Any]) -> dict[str, Any]:
    """One widget turn. `request` has `session_id` and exactly one of
    `text`, `audio` ({"b64", "mime"}) or `file` ({"b64", "name", "mime"})."""
    started = time.perf_counter()
    session = _session(request.get("session_id"))
    hint = request.get("language_hint")
    if hint in LANGUAGES:
        session.language = hint

    transcript = None
    if request.get("file") is not None:
        out = _bill(session, request["file"])
    else:
        text = (request.get("text") or "").strip()
        if request.get("audio") is not None:
            if not request["audio"].get("b64"):
                return _finish(session, _out(session, "clarify", "answer", TEXTS[session.language]["audio_empty"]),
                               started, None)
            language, text = TRANSCRIPTS[session.recordings % len(TRANSCRIPTS)]
            session.recordings += 1
            transcript = {"text": text, "language": language, "model": "mock"}
        out = _text_turn(session, text)
    return _finish(session, out, started, transcript)


def _text_turn(session: _Session, text: str) -> dict[str, Any]:
    language = intents.language(text) if len(text.split()) > 2 else session.language
    session.language = language
    lang = language if language in QUOTES else "de"
    intent = intents.classify(text)

    if intent == "pii_refusal":  # nothing from this turn is kept
        return _out(session, "refused", intent, intents.FIXED_REPLIES[intent][language])
    if intent == "handover":
        channel = "medical" if _MEDICAL.search(text) else "service"
        return _handover(session, channel, intents.FIXED_REPLIES[intent][language])
    if intent == "no_recommendation":
        out = _out(session, "answered", intent, TEXTS[lang]["no_recommendation"], [QUOTES[lang]["choice"]])
        out["handover"] = _handover_card(session, "service", lang, offered=True)
        return out

    if session.awaiting_confirmation:
        if _YES.match(text):
            return _calculate(session)
        found, loose = dialog.extract(text)
        if found or loose:
            _apply_correction(session, found, loose)
            return _ask_or_confirm(session)
        if _NO.match(text):
            out = _out(session, "clarify", "calculate", dialog.TEXT[session.language]["which"])
            out["needs_confirmation"] = True
            return out
    found, loose = dialog.extract(text)
    if intent == "calculate" or dialog.is_cost_question(text) or found or (loose and _missing(session)):
        for slot in ("costs", "franchise", "franchise_used", "selbstbehalt_used", "hospital_days", "person"):
            if slot in found:
                session.slots[slot] = found[slot]
        if loose and not found and _missing(session):
            session.slots[_missing(session)] = loose[0]
        return _ask_or_confirm(session)

    if _TOPIC.search(text):
        quotes = [QUOTES[lang]["franchise"], QUOTES[lang]["selbstbehalt"]]
        return _out(session, "answered", "answer", TEXTS[lang]["explain"], quotes)
    return _out(session, "abstained", "answer", TEXTS[lang]["abstained"])


# --- Calculation dialog -----------------------------------------------------------
def _missing(session: _Session) -> str | None:
    return next((slot for slot in dialog.REQUIRED if slot not in session.slots), None)


def _apply_correction(session: _Session, found: dict[str, Any], loose: list[float]) -> None:
    session.slots.update({k: v for k, v in found.items() if k in ("costs", "franchise")})
    if loose and not found:  # "nein, 300": an allowed Franchise corrects the Franchise, else the bill
        allowed = CHILD_FRANCHISES if session.slots.get("person") == "child" else ADULT_FRANCHISES
        session.slots["franchise" if loose[0] in allowed else "costs"] = loose[0]


def _ask_or_confirm(session: _Session) -> dict[str, Any]:
    texts = dialog.TEXT[session.language]
    missing = _missing(session)
    if missing:
        session.awaiting_confirmation = False
        return _out(session, "clarify", "calculate", texts["ask_" + missing])
    person = session.slots.get("person", "adult")
    allowed = ADULT_FRANCHISES if person == "adult" else CHILD_FRANCHISES
    if session.slots["franchise"] not in allowed:
        value = session.slots.pop("franchise")
        session.awaiting_confirmation = False
        message = texts["bad_franchise"].format(
            v=_fmt(value), who=texts[person], allowed=", ".join(_fmt(a) for a in allowed))
        return _out(session, "clarify", "calculate", message)
    facts = [texts["facts_franchise"].format(v=_fmt(session.slots["franchise"])),
             texts["facts_costs"].format(v=_fmt(session.slots["costs"]))]
    used = session.slots.get("franchise_used", 0)
    facts.append(texts["facts_used"].format(v=_fmt(used)) if used else texts["facts_used_none"])
    session.awaiting_confirmation = True
    out = _out(session, "clarify", "calculate", texts["confirm"].format(facts=", ".join(facts)))
    out["needs_confirmation"] = True
    return out


def _calculate(session: _Session, prefix: str = "") -> dict[str, Any]:
    session.awaiting_confirmation = False
    slots = session.slots
    calc = cost_share(slots["costs"], slots["franchise"], slots.get("franchise_used", 0),
                      slots.get("selbstbehalt_used", 0), slots.get("person", "adult"), slots.get("hospital_days", 0))
    calc["franchise"] = slots["franchise"]
    calc["franchise_used_before"] = float(slots.get("franchise_used", 0))
    calc["selbstbehalt_cap"] = SELBSTBEHALT_CAP[slots.get("person", "adult")]
    calc["selbstbehalt_used_before"] = float(slots.get("selbstbehalt_used", 0))
    texts = dialog.TEXT[session.language]
    answer = prefix + texts["result"].format(
        customer=_fmt(calc["customer_total"]), insurer=_fmt(calc["insurer_total"]),
        franchise_part=_fmt(calc["franchise_part"]), selbstbehalt_part=_fmt(calc["selbstbehalt_part"]),
        explanation=calc["explanation"], hospital_fr="", hospital_it="")
    citation = ("calc#mock", "Rechner", calc["explanation"])
    out = _out(session, "answered", "calculate", answer, [citation])
    out["calc"] = calc
    return out


# --- Bill upload ------------------------------------------------------------------
def _bill(session: _Session, file: dict[str, Any]) -> dict[str, Any]:
    texts = TEXTS[session.language]
    name = str(file.get("name") or "").lower()
    if not file.get("b64") or not (name.endswith(".pdf") or file.get("mime") == "application/pdf"):
        return _out(session, "clarify", "calculate", texts["bad_file"])
    sample = BILLS["v2" if "v2" in name else "v1"]
    costs = sum(p["amount"] for p in sample["positions"])
    session.slots.update({"costs": costs, "franchise": sample["franchise"]})
    prefix = texts["bill"].format(title=sample["title"], costs=_fmt(costs), franchise=_fmt(sample["franchise"]))
    out = _calculate(session, prefix)
    out["bill"] = {"title": sample["title"], "date": sample["date"], "positions": sample["positions"],
                   "total": costs, "franchise": sample["franchise"], "mock": True}
    return out


# --- Handover ---------------------------------------------------------------------
def _handover_card(session: _Session, channel: str, lang: str, *, offered: bool = False) -> dict[str, Any]:
    info = CHANNELS[channel]
    title, reason = info.get(lang, info["de"])
    labels = {"franchise": "Franchise", "costs": "Rechnung"}
    facts = [f"{labels[k]} CHF {_fmt(session.slots[k])}" for k in labels if k in session.slots]
    summary = "Anliegen: Frage zur Kostenbeteiligung" + (f" ({', '.join(facts)})" if facts else "")
    return {"channel": channel, "title": title, "reason": reason, "contact": info["contact"],
            "hours": info["hours"], "summary": summary, "offered": offered}


def _handover(session: _Session, channel: str, answer: str) -> dict[str, Any]:
    out = _out(session, "handover", "handover", answer)
    out["handover"] = _handover_card(session, channel, session.language if session.language in QUOTES else "de")
    return out


# --- Output -----------------------------------------------------------------------
def _fmt(value: float) -> str:
    return f"{float(value):,.2f}".replace(",", "'").removesuffix(".00")


def _out(session: _Session, status: str, intent: str, answer: str,
         quotes: list[tuple[str, str, str]] | None = None) -> dict[str, Any]:
    citations = [{"source": s, "location": loc, "quote": q} for s, loc, q in (quotes or [])]
    return {
        "status": status,
        "intent": intent,
        "answer": answer,
        "citations": citations,
        "language": session.language,
        "verification": {"passed": status != "needs_review", "checked": len(citations), "failures": []},
        "needs_confirmation": False,
        "calc": None,
        "handover": None,
        "bill": None,
    }


def _finish(session: _Session, out: dict[str, Any], started: float, transcript: dict[str, Any] | None) -> dict[str, Any]:
    out["session_id"] = session.id
    out["slots"] = {slot: session.slots.get(slot) for slot in dialog.SLOTS if slot != "language"}
    out["slots"]["language"] = session.language
    out["transcript"] = transcript
    out["meta"] = {"run_id": uuid.uuid4().hex[:12], "backend": "mock", "model": "mock", "tool_mode": "native",
                   "steps": [], "latency_ms": int((time.perf_counter() - started) * 1000)}
    return out
