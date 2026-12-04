"""Standard output of the pipeline (see docs/schnittstellen.md, section 2).

Plain dataclasses with explicit validation, so there is no extra dependency.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

STATUSES = ("answered", "abstained", "clarify", "needs_review", "refused", "handover", "error")
MODEL_STATUSES = ("answered", "abstained", "clarify")  # what the model itself may return


class SchemaError(ValueError):
    """Raised when model output does not match the standard output schema."""


@dataclass
class Citation:
    source: str  # chunk id returned by a tool, e.g. "sample_de.md#2"
    quote: str  # verbatim text from that chunk
    location: str = ""  # human-readable position, e.g. heading or page


@dataclass
class Answer:
    status: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    language: str = "de"
    intent: str = "answer"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _require_str(data: dict[str, Any], key: str, default: str | None = None) -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        raise SchemaError(f"field '{key}' must be a string")
    return value


def answer_from_dict(data: Any) -> Answer:
    """Validate a parsed JSON object and turn it into an Answer."""
    if not isinstance(data, dict):
        raise SchemaError("output must be a JSON object")

    status = _require_str(data, "status")
    if status not in MODEL_STATUSES:
        raise SchemaError(f"field 'status' must be one of {MODEL_STATUSES}")

    raw_citations = data.get("citations", [])
    if not isinstance(raw_citations, list):
        raise SchemaError("field 'citations' must be a list")

    citations = []
    for index, item in enumerate(raw_citations):
        if not isinstance(item, dict):
            raise SchemaError(f"citation {index} must be an object")
        citations.append(
            Citation(
                source=_require_str(item, "source"),
                quote=_require_str(item, "quote"),
                location=_require_str(item, "location", ""),
            )
        )

    return Answer(
        status=status,
        answer=_require_str(data, "answer"),
        citations=citations,
        language=_require_str(data, "language", "de"),
    )
