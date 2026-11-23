"""Mock backend for the demo frontend (HA09).

Returns synthetic data in the *proposed* standard-output shape from the
"Tech-Bauplan" tab (answer, sources[], steps[], confidence, runtime_s). The
interface is decided by Tim in docs/schnittstellen.md; until then this shape is
a placeholder and `sources[]` carries `document` and `location` (page or
section) as the branding guide asks.

No network call and no model call. The real pipeline replaces `ask()` and
talks to the model only via core/model.py.
"""

from __future__ import annotations

import time
from typing import Any

MOCK_DELAY_S = 1.2


def sample(question: str) -> dict[str, Any]:
    """Canned answer without delay (used for state previews)."""
    return {
        "answer": (
            f"Beispielantwort auf: «{question}»\n\n"
            "Das ist synthetischer Platzhaltertext, bis die Pipeline angebunden ist."
        ),
        "sources": [
            {"document": "Beispieldokument A (synthetisch)", "location": "Seite 3"},
            {"document": "Beispieldokument B (synthetisch)", "location": "Abschnitt 2.1"},
        ],
        "steps": ["Frage verstanden", "Quellen gesucht", "Antwort formuliert"],
        "confidence": None,
        "runtime_s": MOCK_DELAY_S,
    }


def ask(question: str) -> dict[str, Any]:
    """Return a canned answer for `question` after a short delay (synthetic data)."""
    time.sleep(MOCK_DELAY_S)
    return sample(question)
