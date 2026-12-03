"""Question-answering pipeline: frontend -> retrieval -> Apertus -> answer with sources.

Returns the placeholder shape of `app/mock.py` (answer, sources[], steps[],
confidence, runtime_s) until docs/schnittstellen.md is decided.

With a knowledge index (python -m knowledge.ingest):
  - search() finds the relevant chunks;
  - no relevant chunk -> a fixed "no source" answer, the model is not asked,
    so it cannot make up an answer;
  - otherwise the model answers only from the numbered chunks and cites [n];
    the cited chunks become `sources` (renumbered 1..m in answer order).
Without an index the model answers directly and `sources` stays empty.

All model calls go through core/model.py.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from core import model
from knowledge import search as knowledge

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Du bist Pythia, ein hilfreicher Assistent auf Basis von Apertus. "
    "Antworte knapp und sachlich in der Sprache der Frage. "
    "Wenn du etwas nicht weisst, sag das offen."
)
SYSTEM_PROMPT_RAG = (
    "Du bist Pythia, ein Assistent auf Basis von Apertus. "
    "Beantworte die Frage ausschliesslich mit Informationen aus den nummerierten Quellen. "
    "Belege jede Aussage direkt dahinter mit der Nummer der Quelle in eckigen Klammern, z. B. [1] oder [2]. "
    "Wenn die Quellen die Frage nicht beantworten, sag das klar und erfinde nichts. "
    "Antworte knapp und in der Sprache der Frage, auch wenn die Quellen in einer anderen Sprache sind."
)
NO_SOURCE_ANSWER = (
    "Dazu habe ich in den hinterlegten Dokumenten keine Quelle gefunden. "
    "Ohne Quelle beantworte ich die Frage nicht."
)
MAX_TOKENS = 512
# Thinking off: otherwise reasoning can use up MAX_TOKENS and leave no answer,
# and tool calling does not work in thinking mode. Understood by mlx_lm.server
# and vLLM; the Apertus template only disables it reliably when set explicitly.
CHAT_TEMPLATE_KWARGS = {"enable_thinking": False}

# Apertus wraps reasoning in these markers; they are not removed by the server.
_THINKING = re.compile(r"<\|inner_prefix\|>.*?<\|inner_suffix\|>", re.DOTALL)
_CITATION = re.compile(r"\[(\d+)\]")


def warm_up() -> None:
    """Load the knowledge index and embedding model now (~30 s on first use),
    so the first question is not slow. Safe to call from a background thread."""
    if knowledge.is_ready():
        knowledge.search("warm-up", k=1)


def is_available() -> bool:
    """True if .env names a model endpoint (main or small model)."""
    return model.is_configured() or model.is_configured(small=True)


def _clean(text: str | None) -> str:
    return _THINKING.sub("", text or "").strip()


def _complete(system: str, user: str) -> str:
    # Prefer the main model; fall back to the small one (e.g. local 8B via MLX).
    message = model.chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        small=not model.is_configured(),
        temperature=0,
        max_tokens=MAX_TOKENS,
        chat_template_kwargs=CHAT_TEMPLATE_KWARGS,
    )
    answer = _clean(message.get("content"))
    if not answer:
        raise RuntimeError("Model returned an empty answer")
    return answer


def location(hit: dict[str, Any]) -> str:
    """Human-readable place in the document: page and/or section."""
    parts = []
    if hit.get("page"):
        parts.append(f"Seite {hit['page']}")
    if hit.get("section"):
        parts.append(f"Abschnitt «{hit['section']}»")
    return ", ".join(parts)


def _context(hits: list[dict[str, Any]]) -> str:
    blocks = []
    for n, hit in enumerate(hits, start=1):
        where = location(hit)
        head = f"[{n}] {hit['title']}" + (f" ({where})" if where else "")
        blocks.append(f"{head}\n{hit['text']}")
    return "\n\n".join(blocks)


def cite(answer: str, hits: list[dict[str, Any]]) -> tuple[str, list[dict[str, str]]]:
    """Map the model's [n] to a source list numbered 1..m in order of first use.

    Hits with the same document and location share one number. If the model
    cites nothing, all hits it was given are listed as sources.
    """
    sources: list[dict[str, str]] = []
    numbers: dict[tuple[str, str], int] = {}

    def number_for(hit: dict[str, Any]) -> int:
        key = (hit["title"], location(hit))
        if key not in numbers:
            sources.append({"document": key[0], "location": key[1]})
            numbers[key] = len(sources)
        return numbers[key]

    def replace(match: re.Match[str]) -> str:
        n = int(match.group(1))
        if 1 <= n <= len(hits):
            return f"[{number_for(hits[n - 1])}]"
        return ""  # citation of a source that does not exist

    answer = _CITATION.sub(replace, answer)
    answer = re.sub(r"(\[\d+\])(\1)+", r"\1", answer)  # [1][1] -> [1]
    answer = re.sub(r" +([.,;:])", r"\1", answer).strip()
    if not sources:
        for hit in hits:
            number_for(hit)
    return answer, sources


def ask(question: str) -> dict[str, Any]:
    """Answer `question`. Raises on connection or config errors."""
    start = time.perf_counter()

    if not knowledge.is_ready():
        log.warning("No knowledge index - answering without sources (python -m knowledge.ingest)")
        answer = _complete(SYSTEM_PROMPT, question)
        return _result(answer, [], ["Ohne Wissensbasis an Apertus gesendet", "Antwort erhalten"], start)

    hits = knowledge.search(question, k=knowledge.config.TOP_K)
    if not hits:
        return _result(NO_SOURCE_ANSWER, [], ["Quellen gesucht: kein passender Treffer"], start)

    answer = _complete(SYSTEM_PROMPT_RAG, f"Quellen:\n\n{_context(hits)}\n\nFrage: {question}")
    answer, sources = cite(answer, hits)
    steps = [f"Quellen gesucht: {len(hits)} Treffer", "Antwort aus den Quellen formuliert"]
    return _result(answer, sources, steps, start)


def _result(answer: str, sources: list[dict[str, str]], steps: list[str], start: float) -> dict[str, Any]:
    return {
        "answer": answer,
        "sources": sources,
        "steps": steps,
        "confidence": None,
        "runtime_s": round(time.perf_counter() - start, 2),
    }
