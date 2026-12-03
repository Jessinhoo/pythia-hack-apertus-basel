"""Minimal question-answering pipeline (frontend -> core -> model).

Returns the same placeholder shape as `app/mock.py` (answer, sources[], steps[],
confidence, runtime_s) until docs/schnittstellen.md is decided. There is no
retrieval yet, so `sources` is always empty and the frontend shows
"Keine Quelle für diese Antwort." instead of invented sources.

All model calls go through core/model.py.
"""

from __future__ import annotations

import re
import time
from typing import Any

from core import model

SYSTEM_PROMPT = (
    "Du bist Pythia, ein hilfreicher Assistent auf Basis von Apertus. "
    "Antworte knapp und sachlich in der Sprache der Frage. "
    "Wenn du etwas nicht weisst, sag das offen."
)
MAX_TOKENS = 512
# Thinking off: otherwise reasoning can use up MAX_TOKENS and leave no answer,
# and tool calling does not work in thinking mode. Understood by mlx_lm.server
# and vLLM; the Apertus template only disables it reliably when set explicitly.
CHAT_TEMPLATE_KWARGS = {"enable_thinking": False}

# Apertus wraps reasoning in these markers; they are not removed by the server.
_THINKING = re.compile(r"<\|inner_prefix\|>.*?<\|inner_suffix\|>", re.DOTALL)


def is_available() -> bool:
    """True if .env names a model endpoint (main or small model)."""
    return model.is_configured() or model.is_configured(small=True)


def _clean(text: str | None) -> str:
    return _THINKING.sub("", text or "").strip()


def ask(question: str) -> dict[str, Any]:
    """Answer `question` with Apertus. Raises on connection or config errors."""
    start = time.perf_counter()
    # Prefer the main model; fall back to the small one (e.g. local 8B via MLX).
    use_small = not model.is_configured()
    message = model.chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        small=use_small,
        temperature=0,
        max_tokens=MAX_TOKENS,
        chat_template_kwargs=CHAT_TEMPLATE_KWARGS,
    )
    answer = _clean(message.get("content"))
    if not answer:
        raise RuntimeError("Model returned an empty answer")
    return {
        "answer": answer,
        "sources": [],
        "steps": ["Frage an Apertus gesendet", "Antwort erhalten"],
        "confidence": None,
        "runtime_s": round(time.perf_counter() - start, 2),
    }
