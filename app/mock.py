"""Synthetic results for previewing the answer states without a model (HA09).

    http://127.0.0.1:8501/?state=answer | review | abstained

Same shape as core.pipeline.run() (docs/schnittstellen.md, section 2). Real
answers, including the offline mock backend, come from core.pipeline.run().
"""

from __future__ import annotations

from typing import Any

_CITATION = {
    "source": "sample_de.md#2",
    "quote": "Bei Diebstahl ausserhalb der Wohnung beträgt der Selbstbehalt CHF 500.",
    "location": "Selbstbehalt",
}


def sample(state: str = "answer") -> dict[str, Any]:
    """Preview result for `state`: 'answer', 'review' or 'abstained'."""
    status = {"answer": "answered", "review": "needs_review", "abstained": "abstained"}[state]
    abstained = status == "abstained"
    return {
        "status": status,
        "answer": (
            "Dazu finde ich keine Quelle."
            if abstained
            else "Bei Diebstahl ausserhalb der Wohnung beträgt der Selbstbehalt CHF 500 (synthetisches Beispiel)."
        ),
        "citations": [] if abstained else [_CITATION],
        "language": "de",
        "verification": {"passed": status != "needs_review", "checked": 0 if abstained else 1, "failures": []},
        "meta": {"run_id": "preview", "backend": "mock", "model": "mock", "tool_mode": "native", "steps": [], "latency_ms": 0},
    }
