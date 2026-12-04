"""Domain words after speech recognition: put misheard insurance terms back.

The Swiss German fine-tune (Flix) gets the plain words right but sometimes mishears the
few terms every question is about. Live tests on 04.12. (Basel German, microphone):
"Franchise" came out as "Fondsscheisse" and "Fondskrise", "Versicherung" as "Sicherung".
The hotword prompt (speech.stt.PROMPTS) is already passed to Flix and did not prevent it.

    fix_terms("eine Fondskrise von 300")  ->  ("eine Franchise von 300", ["Franchise"])

Rules (deterministic, no model), German only:

- Known mishearings from tests, as whole words: "Fonds..." -> Franchise (the word "Fonds"
  has no meaning in a question about the Franchise), "Sicherung" without "Ver" -> Versicherung,
  "Tätversicherung"/"Dätversicherung" (Swiss "d'Versicherig") -> "die Versicherung".
- Near misses of a few long terms (Franchise, Selbstbehalt, Spitalbeitrag, Grundversicherung,
  Leistungsabrechnung, Krankenkasse): a word of similar length whose letters match at least
  80 % (difflib ratio) becomes the term, keeping a German inflection ending ("Selbstbehalts").
  Short or common words are never touched: "Franken" vs "Franchise" is 0.5.
- Correct words stay as they are; the caller keeps the raw model output in `text_raw`.
"""

from __future__ import annotations

import difflib
import re

FIXED = [
    (re.compile(r"\bFonds[a-zäöüA-ZÄÖÜ]*", re.IGNORECASE), "Franchise"),
    (re.compile(r"\b(?:die\s+)?[TD]ätversicherung\b", re.IGNORECASE), "die Versicherung"),
    (re.compile(r"\b(?<!-)Sicherung\b"), "Versicherung"),
]
TERMS = ("Franchise", "Selbstbehalt", "Spitalbeitrag", "Grundversicherung", "Leistungsabrechnung", "Krankenkasse")
ENDINGS = ("s", "n", "en", "e")
MIN_RATIO = 0.8
KEEP = {"franchi", "franchigia", "franchigie", "franchises"}  # Italian and French words (francs, Franchise)
WORD = re.compile(r"[A-Za-zÄÖÜäöüß]{6,}")


def _near_term(word: str) -> str | None:
    lower = word.lower()
    if lower in KEEP or any(lower == term.lower() + ending for term in TERMS for ending in ("", *ENDINGS)):
        return None
    for term in TERMS:
        for ending in ("", *ENDINGS):
            target = term.lower() + ending
            if abs(len(lower) - len(target)) <= 2 and difflib.SequenceMatcher(None, lower, target).ratio() >= MIN_RATIO:
                return term + ending
    return None


def fix_terms(text: str) -> tuple[str, list[str]]:
    """Return (text with misheard domain terms replaced, list of terms that were put in)."""
    fixed: list[str] = []

    def fixed_rule(replacement: str):
        def repl(match: re.Match[str]) -> str:
            fixed.append(replacement.split()[-1])
            return replacement
        return repl

    for pattern, replacement in FIXED:
        text = pattern.sub(fixed_rule(replacement), text)

    def near(match: re.Match[str]) -> str:
        word = match.group(0)
        term = _near_term(word)
        if term is None:
            return word
        fixed.append(term)
        return term

    return WORD.sub(near, text), fixed
