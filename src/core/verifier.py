"""Code-side check of a model answer: Apertus proposes, code has the last word.

Rules (kept deliberately simple and explainable):

- An `answered` result needs at least one citation.
- Every citation must point to a chunk that a tool actually returned in this run.
- Every quote must appear verbatim in that chunk (whitespace and case normalised;
  edge punctuation and "…" cuts are tolerated, each fragment must still match).
- Every CHF amount in an `answered` text must appear in one of the cited chunks
  or in the user's question (no invented numbers; amounts come from sources,
  the calculator or the user).

Any failure downgrades the result to `needs_review`; the answer is kept so a
human can look at it, but it is never presented as verified.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from core.schemas import Answer


def _normalise(text: str) -> str:
    text = text.replace("­", "")  # soft hyphen from PDF extraction
    text = re.sub(r"[‘’‚‹›]", "'", text)
    text = re.sub(r"[“”„«»]", '"', text)
    return re.sub(r"\s+", " ", text).strip().lower()


# "1'200", "1’200", the French "1 000" (space, no-break or narrow no-break space) and the
# English "1,200" (comma + exactly three digits; a decimal comma has at most two).
_EN_THOUSANDS = r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?"
_AMOUNT_NUM = r"(" + _EN_THOUSANDS + r"|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?|\d[\d'’]*(?:[.,]\d{1,2})?)"
_AMOUNT = re.compile(
    r"(?:CHF|Fr\.)\s*" + _AMOUNT_NUM + r"|" + _AMOUNT_NUM + r"\s*(?:CHF|Franken|francs|franchi|Fr\.)",
    re.I,
)
_NUMBER = re.compile(_EN_THOUSANDS + r"|\d[\d'’]*(?:[.,]\d{1,2})?")


def _num(text: str) -> float:
    if re.fullmatch(_EN_THOUSANDS, text):
        return float(text.replace(",", ""))
    for sep in ("'", "’", " ", "\u00a0", "\u202f"):
        text = text.replace(sep, "")
    return float(text.replace(",", "."))


def amounts(text: str) -> set[float]:
    """CHF amounts mentioned in `text` (e.g. "CHF 1'200", "370 Franken")."""
    return {_num(a or b) for a, b in _AMOUNT.findall(text)}


def numbers(text: str) -> set[float]:
    # Plain numbers plus CHF amounts, so "1 000 francs" counts as 1000 (and 1, 0).
    return {_num(n) for n in _NUMBER.findall(text)} | amounts(text)


@dataclass
class Verification:
    passed: bool
    checked: int = 0
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"passed": self.passed, "checked": self.checked, "failures": self.failures}


# Models shorten a sentence and close it with their own full stop, or mark a cut
# with an ellipsis. Edge punctuation is ignored and every fragment between
# ellipses must still appear verbatim, in order.
_ELLIPSIS = re.compile(r"\s*(?:\.{3}|…|\[\.\.\.\]|\[…\])\s*")
_EDGE = ".,;:!? \"'()"


def _quoted(quote: str, chunk: str) -> bool:
    fragments = [f.strip(_EDGE) for f in _ELLIPSIS.split(quote)]
    fragments = [f for f in fragments if f]
    if not fragments:
        return False
    position = 0
    for fragment in fragments:
        found = chunk.find(fragment, position)
        if found < 0:
            return False
        position = found + len(fragment)
    return True


# Statements that an exception applies ("die Franchise gilt nicht für Notfälle", Jack's live test
# 04.12.). Such a sentence changes what the caller pays; it must stand in a cited source, else the
# answer is not shown as checked. The keyword itself has to appear in the cited text.
# A year the model adds on its own (holdout H12: "das Jahr 2024" for a question without a year).
_YEAR = re.compile(r"(?<![\d'’.,])(?:19[89]\d|20[0-3]\d)(?![\d'’]|[.,]\d)")

_EXCEPTION = re.compile(
    r"gilt nicht|gelten nicht|entfällt|entfallen|keinen? franchise|ohne franchise|keinen? selbstbehalt|keine kostenbeteiligung|ohne selbstbehalt|"
    r"kostenlos|gratis|vollständig übernommen|übernimmt (?:die )?(?:gesamten|ganzen|vollen|alle) kosten|ausgenommen|"
    r"ne s'applique pas|sans franchise|sans quote-part|gratuit|entièrement pris en charge|"
    r"non si applica|senza franchigia|gratuit[oa]|interamente coperto|"
    r"does not apply|no deductible|free of charge|fully covered",
    re.I,
)


def _unsupported_exceptions(answer_text: str, cited: str) -> list[str]:
    cited_low = cited.lower()
    return sorted({m.group(0).lower() for m in _EXCEPTION.finditer(answer_text) if m.group(0).lower() not in cited_low})


_SENTENCE = re.compile(r"(?<=[.!?:])\s+|\n+")
_MIN_PIECE = 25  # shorter pieces could be stitched into a statement the source does not make


def _repair_piece(piece: str, chunk: str, sentences: list[str]) -> str | None:
    """`piece` if verbatim in `chunk`; else the one source sentence whose words contain all of the
    piece's words in order (nothing added, at most 40 % left out); else None."""
    if _quoted(_normalise(piece), _normalise(chunk)):
        return piece
    words = _normalise(piece).split()
    for sentence in sentences:
        source = _normalise(sentence).strip(_EDGE).split()
        it = iter(source)
        if all(w.strip(_EDGE) in (s.strip(_EDGE) for s in it) for w in words) and len(words) >= 0.6 * len(source):
            return sentence.strip(_EDGE)
    return None


def snap_quotes(answer: Answer, sources: dict[str, str], threshold: float = 0.9) -> list[str]:
    """Replace a near-verbatim quote by the source sentence it paraphrases; return the snapped sources.

    Apertus sometimes changes one word when quoting the official texts (holdout 04.12.: "Die
    Beteiligung" for "Diese Beteiligung"). Only a quote that matches a run of 1 to 3 source
    sentences with a similarity of at least `threshold` is replaced, by the exact source text;
    everything else is left alone and fails `verify` as before. The answer text is never changed.
    """
    snapped = []
    for citation in answer.citations:
        chunk = sources.get(citation.source)
        if not chunk or not citation.quote or _quoted(_normalise(citation.quote), _normalise(chunk)):
            continue
        # H20 (05.12.): verbatim quote, but from another chunk retrieved in this run.
        elsewhere = [sid for sid, text in sources.items()
                     if sid != citation.source and text and _quoted(_normalise(citation.quote), _normalise(text))]
        if elsewhere:
            citation.source = elsewhere[0]
            snapped.append(citation.source)
            continue
        # H06 (05.12.): sentences that each stand verbatim in the chunk, in order, with words left
        # out in between. Mark the cut with an ellipsis instead of hiding it; pieces must be long.
        # A piece with words left out inside a sentence is replaced by the whole source sentence.
        sentences = [x.strip(" *#-") for x in _SENTENCE.split(chunk) if x.strip(" *#-")]
        pieces = [p.strip(_EDGE) for p in _SENTENCE.split(citation.quote) if p.strip(_EDGE)]
        if len(pieces) > 1 and all(len(p) >= _MIN_PIECE for p in pieces):
            repaired = [_repair_piece(p, chunk, sentences) for p in pieces]
            if all(repaired):
                joined = " … ".join(repaired)
                if _quoted(_normalise(joined), _normalise(chunk)):
                    citation.quote = joined
                    snapped.append(citation.source)
                    continue
        target = _normalise(citation.quote)
        best, best_ratio = None, 0.0
        for i in range(len(sentences)):
            for n in (1, 2, 3):
                candidate = " ".join(sentences[i:i + n])
                ratio = difflib.SequenceMatcher(None, target, _normalise(candidate)).ratio()
                if ratio > best_ratio:
                    best, best_ratio = candidate, ratio
        if best is not None and best_ratio >= threshold and _quoted(_normalise(best), _normalise(chunk)):
            citation.quote = best
            snapped.append(citation.source)
    return snapped


def verify(answer: Answer, sources: dict[str, str], question: str = "") -> Verification:
    """Check citations of `answer` against the chunks retrieved in this run.

    Amounts the user stated in `question` (e.g. "a bill of 200 francs") count as
    known: repeating them is not inventing a number.
    """
    failures: list[str] = []

    if answer.status == "answered" and not answer.citations:
        failures.append("answered without any citation")

    for citation in answer.citations:
        chunk = sources.get(citation.source)
        if chunk is None:
            failures.append(f"unknown source '{citation.source}' (not retrieved in this run)")
            continue
        quote = _normalise(citation.quote)
        if not quote:
            failures.append(f"empty quote for '{citation.source}'")
        elif not _quoted(quote, _normalise(chunk)):
            failures.append(f"quote not found verbatim in '{citation.source}'")

    if answer.status == "answered":
        cited = " ".join(sources.get(c.source, "") for c in answer.citations)
        for amount in sorted(amounts(answer.answer) - numbers(cited) - numbers(question)):
            failures.append(f"amount CHF {amount:g} not found in cited sources")
        money = {f"{a:g}" for a in amounts(answer.answer)}  # "Franchise CHF 2000" is an amount, not a year
        for year in sorted(set(_YEAR.findall(answer.answer)) - set(_YEAR.findall(cited + " " + question)) - money):
            failures.append(f"year {year} not found in question or cited sources")
        for claim in _unsupported_exceptions(answer.answer, cited):
            failures.append(f"exception '{claim}' not found in cited sources")

    return Verification(passed=not failures, checked=len(answer.citations), failures=failures)
