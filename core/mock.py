"""Deterministic offline stand-in for Apertus.

Behaves like a well-behaved model so the pipeline can run end-to-end without a
key or network (demo fallback, tests, CI):

1. No tool result yet  -> asks for `search_knowledge` with the user question
   (native `tool_calls` if tools were passed, else the JSON action protocol).
2. Tool result present -> answers in the standard JSON output, quoting the
   first sentence of the best hit verbatim. No hit -> abstains.

It only reads what is in `messages`, like a real model would.
"""

from __future__ import annotations

import json
import re
from typing import Any

_FR_HINTS = (" le ", " la ", " les ", " est ", " quel", " combien", " est-ce", " une ", " des ")


def _language(text: str) -> str:
    padded = f" {text.lower()} "
    return "fr" if sum(hint in padded for hint in _FR_HINTS) >= 2 else "de"


def _user_question(messages: list[dict[str, Any]]) -> str:
    for message in messages:
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


def _tool_results(messages: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Return hits from the latest search result, or None if there is none yet."""
    for message in reversed(messages):
        content = str(message.get("content") or "")
        if message.get("role") == "tool" or content.startswith("TOOL_RESULT"):
            payload = content.removeprefix("TOOL_RESULT").strip()
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                return []
            return list(data.get("result", {}).get("hits", []))
    return None


def _first_sentence(text: str) -> str:
    match = re.match(r"(.+?[.!?])(\s|$)", text.strip(), flags=re.S)
    return (match.group(1) if match else text.strip())[:300]


def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    question = _user_question(messages)
    hits = _tool_results(messages)

    if hits is None:
        arguments = {"query": question, "k": 3}
        if tools:
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_mock_1",
                        "type": "function",
                        "function": {"name": "search_knowledge", "arguments": json.dumps(arguments)},
                    }
                ],
            }
        action = {"action": "tool", "name": "search_knowledge", "arguments": arguments}
        return {"role": "assistant", "content": json.dumps(action)}

    language = _language(question)
    if not hits:
        final = {
            "action": "final",
            "status": "abstained",
            "answer": "Dazu finde ich keine Quelle." if language == "de" else "Je ne trouve aucune source.",
            "citations": [],
            "language": language,
        }
    else:
        best = hits[0]
        quote = _first_sentence(best["text"])
        prefix = "Laut" if language == "de" else "Selon"
        final = {
            "action": "final",
            "status": "answered",
            "answer": f"{prefix} {best.get('location') or best['id']}: {quote}",
            "citations": [{"source": best["id"], "quote": quote, "location": best.get("location", "")}],
            "language": language,
        }
    return {"role": "assistant", "content": f"```json\n{json.dumps(final, ensure_ascii=False)}\n```"}
