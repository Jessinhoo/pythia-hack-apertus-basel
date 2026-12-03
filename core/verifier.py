"""Code-side check of a model answer: Apertus proposes, code has the last word.

Rules (kept deliberately simple and explainable):

- An `answered` result needs at least one citation.
- Every citation must point to a chunk that a tool actually returned in this run.
- Every quote must appear verbatim in that chunk (whitespace and case normalised).

Any failure downgrades the result to `needs_review`; the answer is kept so a
human can look at it, but it is never presented as verified.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.schemas import Answer


def _normalise(text: str) -> str:
    text = text.replace("­", "")  # soft hyphen from PDF extraction
    text = re.sub(r"[‘’‚‹›]", "'", text)
    text = re.sub(r"[“”„«»]", '"', text)
    return re.sub(r"\s+", " ", text).strip().lower()


@dataclass
class Verification:
    passed: bool
    checked: int = 0
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"passed": self.passed, "checked": self.checked, "failures": self.failures}


def verify(answer: Answer, sources: dict[str, str]) -> Verification:
    """Check citations of `answer` against the chunks retrieved in this run."""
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
        elif quote not in _normalise(chunk):
            failures.append(f"quote not found verbatim in '{citation.source}'")

    return Verification(passed=not failures, checked=len(answer.citations), failures=failures)
