"""Rule-based pre-routing before the model sees a question (voicebot guard rails).

Deterministic on purpose: the cases that must never go wrong (personal data,
handover, personal recommendation) are decided by code, not by the model.

Intents:
- ``pii_refusal``      personal data in the question (AHV number, IBAN, insurance
                       number, date of birth) -> fixed reply, nothing reaches the model or the log.
- ``handover``         wants a human, complaint, cancellation, medical emergency.
- ``no_recommendation``asks what to choose ("welche Franchise soll ich ...") -> neutral
                       facts only, plus offer of personal advice.
- ``calculate``        amounts plus Franchise/Selbstbehalt/bill -> calculator tool.
- ``answer``           everything else -> RAG with citations (model may ask back).
"""

from __future__ import annotations

import re

INTENTS = ("pii_refusal", "handover", "no_recommendation", "calculate", "answer")

_FR_HINTS = (" le ", " la ", " les ", " est ", " quel", " combien", " est-ce", " une ", " des ", " je ", " ma ", " mon ")

_PII_PATTERNS = (
    re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b"),  # AHV/AVS number
    re.compile(r"\bCH\d{2}(?:\s?[0-9A-Z]{4}){4}\s?[0-9A-Z]{1}\b", re.I),  # Swiss IBAN
    re.compile(r"\b(?:versicherten|kunden|police|polizzen)[- ]?(?:nummer|nr\.?)\s*:?\s*[\w.-]*\d{3,}", re.I),
    re.compile(r"\bnum[ée]ro d['’ ]?(?:assur[ée]|client|police)\s*:?\s*[\w.-]*\d{3,}", re.I),
    re.compile(r"\b(?:geboren am|geburtsdatum|n[ée]e? le|date de naissance)\b", re.I),
)

_HANDOVER = (
    "mitarbeiter", "mensch", "person sprechen", "berater sprechen", "jemanden sprechen", "rückruf",
    "beschwerde", "reklamation", "kündigen", "kündigung", "notfall",
    "conseiller", "parler à quelqu", "une personne", "réclamation", "plainte", "résilier", "urgence",
)

_RECOMMEND = (
    "soll ich", "sollte ich", "empfehlen", "empfiehlst", "empfehlung", "lohnt sich", "besser für mich",
    "was würden sie", "was würdest du", "welche franchise ist", "welches modell ist",
    "dois-je", "devrais-je", "recommand", "conseillez", "vaut-il mieux", "mieux pour moi",
)

_CALC_WORDS = (
    "franchise", "selbstbehalt", "rechnung", "zahlen", "bezahlen", "kosten", "übernimmt",
    "quote-part", "facture", "payer", "coûte", "rembourse",
)
_AMOUNT = re.compile(r"\d[\d'’]*(?:[.,]\d+)?")


def language(text: str) -> str:
    padded = f" {text.lower()} "
    return "fr" if sum(hint in padded for hint in _FR_HINTS) >= 2 else "de"


def contains_pii(text: str) -> bool:
    return any(pattern.search(text) for pattern in _PII_PATTERNS)


def classify(question: str) -> str:
    text = question.lower()
    if contains_pii(question):
        return "pii_refusal"
    if any(word in text for word in _HANDOVER):
        return "handover"
    if any(word in text for word in _RECOMMEND):
        return "no_recommendation"
    if any(word in text for word in _CALC_WORDS) and _AMOUNT.search(text):
        return "calculate"
    return "answer"


FIXED_REPLIES = {
    "pii_refusal": {
        "de": "Bitte nennen Sie mir keine persönlichen Daten wie AHV-, Versicherten- oder Kontonummern. "
              "Für Fragen zu Ihrem Vertrag hilft Ihnen das Kundencenter (Mo–Fr 8–18 Uhr) oder myCSS.",
        "fr": "Merci de ne pas me communiquer de données personnelles comme un numéro AVS, d'assuré ou de compte. "
              "Pour votre contrat, le service clientèle (lu–ve 8–18 h) ou myCSS vous aide.",
    },
    "handover": {
        "de": "Dafür verbinde ich Sie gerne mit einer Person aus dem Kundencenter (Mo–Fr 8–18 Uhr). "
              "Bei medizinischen Fragen erreichen Sie die medizinische Beratung rund um die Uhr.",
        "fr": "Je vous mets volontiers en relation avec une personne du service clientèle (lu–ve 8–18 h). "
              "Pour une question médicale, le conseil médical est joignable 24 h sur 24.",
    },
}

NO_RECOMMENDATION_HINT = (
    "The user asks for a personal recommendation. Do NOT recommend a choice. Explain the relevant facts "
    "neutrally with citations (e.g. how Franchise and premium relate) and end by offering personal advice "
    "from the customer center."
)
