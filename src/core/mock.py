"""Deterministic offline stand-in for Apertus.

Behaves like a well-behaved model so the pipeline can run end-to-end without a
key or network (demo fallback, tests, CI):

1. No tool result yet -> amounts + Franchise in the question: calls
   `calculate_cost_share`; amounts but no Franchise: asks back (`clarify`);
   otherwise calls `search_knowledge` with the question.
2. Tool result present -> answers in the standard JSON output, quoting the
   calculator explanation or the first sentence of the best hit verbatim.
   No hit -> abstains.

It only reads what is in `messages`, like a real model would. It proves the
plumbing, not answer quality.
"""

from __future__ import annotations

import json
import re
from typing import Any

from core.intents import classify as _classify, language as _language

_AMOUNT = re.compile(r"\d[\d'’]*(?:[.,]\d+)?")
_FRANCHISE = re.compile(r"franchise\D{0,25}?(\d[\d'’]*)", re.I)


def _user_question(messages: list[dict[str, Any]]) -> str:
    for message in messages:
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


def _latest_result(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the latest tool result payload, or None if there is none yet."""
    for message in reversed(messages):
        content = str(message.get("content") or "")
        if message.get("role") == "tool" or content.startswith("TOOL_RESULT"):
            try:
                data = json.loads(content.removeprefix("TOOL_RESULT").strip())
            except json.JSONDecodeError:
                return {}
            return data.get("result", {}) if data.get("ok") else {}
    return None


def _first_sentence(text: str) -> str:
    match = re.match(r"(.+?[.!?])(\s|$)", text.strip(), flags=re.S)
    return (match.group(1) if match else text.strip())[:300]


def _to_number(text: str) -> float:
    return float(text.replace("'", "").replace("’", "").replace(",", "."))


def _calc_arguments(question: str) -> dict[str, Any] | None:
    """Extract costs and Franchise; None if the Franchise is missing."""
    franchise_match = _FRANCHISE.search(question)
    if not franchise_match:
        return None
    franchise = _to_number(franchise_match.group(1))
    others = [_to_number(a) for a in _AMOUNT.findall(question) if _to_number(a) != franchise]
    if not others:
        return None
    return {"costs": max(others), "franchise": franchise}


def _tool_call(name: str, arguments: dict[str, Any], tools: list[dict[str, Any]] | None) -> dict[str, Any]:
    if tools:
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "call_mock_1", "type": "function",
                            "function": {"name": name, "arguments": json.dumps(arguments)}}],
        }
    return {"role": "assistant", "content": json.dumps({"action": "tool", "name": name, "arguments": arguments})}


def _final(status: str, answer: str, citations: list[dict[str, str]], language: str) -> dict[str, Any]:
    final = {"action": "final", "status": status, "answer": answer, "citations": citations, "language": language}
    return {"role": "assistant", "content": f"```json\n{json.dumps(final, ensure_ascii=False)}\n```"}


def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    question = _user_question(messages)
    language = _language(question)
    result = _latest_result(messages)
    wants_calc = _classify(question) == "calculate"

    if result is None:
        if wants_calc:
            arguments = _calc_arguments(question)
            if arguments is None:
                ask = ("Welche Franchise haben Sie gewählt?" if language == "de"
                       else "Quelle franchise avez-vous choisie ?")
                return _final("clarify", ask, [], language)
            return _tool_call("calculate_cost_share", arguments, tools)
        return _tool_call("search_knowledge", {"query": question, "k": 3}, tools)

    if wants_calc and not result:  # calculator refused the inputs (e.g. invalid Franchise)
        ask = ("Ich habe die Franchise nicht sicher verstanden. Welche Franchise haben Sie?" if language == "de"
               else "Je n'ai pas bien compris la franchise. Quelle franchise avez-vous ?")
        return _final("clarify", ask, [], language)

    if "explanation" in result:
        quote = result["explanation"]
        return _final("answered", quote, [{"source": result["id"], "quote": quote, "location": "Rechner"}], language)

    hits = result.get("hits", [])
    if not hits:
        none = "Dazu finde ich keine Quelle." if language == "de" else "Je ne trouve aucune source."
        return _final("abstained", none, [], language)

    best = hits[0]
    quote = _first_sentence(best["text"])
    prefix = "Laut" if language == "de" else "Selon"
    citation = {"source": best["id"], "quote": quote, "location": best.get("location", "")}
    return _final("answered", f"{prefix} {best.get('location') or best['id']}: {quote}", [citation], language)
