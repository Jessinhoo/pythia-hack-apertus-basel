"""Tools the model may call, see docs/schnittstellen.md, section 4.

Each tool is a Python function plus a JSON-Schema description. The registry
produces OpenAI-style tool specs (native tool calling) and a plain-text list
(JSON action protocol, for endpoints without tool calling). Execution never
raises: the result is always `{"ok": bool, "result" | "error": ...}` so the
model can react to errors.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from knowledge import store


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]

    def spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


def _search_knowledge(query: str, k: int = 3) -> dict[str, Any]:
    k = max(1, min(int(k), 8))
    return {"hits": store.search(str(query), k)}


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool(
            name="search_knowledge",
            description=(
                "Search the knowledge base. Returns chunks with 'id', 'text' and 'location'. "
                "Cite chunks by their 'id' and quote 'text' verbatim."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query in the user's language"},
                    "k": {"type": "integer", "description": "Number of chunks (1-8)", "default": 3},
                },
                "required": ["query"],
            },
            fn=_search_knowledge,
        ),
    )
}


def specs() -> list[dict[str, Any]]:
    return [tool.spec() for tool in TOOLS.values()]


def describe() -> str:
    """Tool list for the JSON action protocol (system prompt)."""
    return "\n".join(
        f"- {tool.name}: {tool.description} Arguments (JSON Schema): {json.dumps(tool.parameters)}"
        for tool in TOOLS.values()
    )


def execute(name: str, arguments: Any) -> dict[str, Any]:
    tool = TOOLS.get(name)
    if tool is None:
        return {"ok": False, "error": f"unknown tool '{name}', available: {sorted(TOOLS)}"}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError as exc:
            return {"ok": False, "error": f"arguments are not valid JSON: {exc.msg}"}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        return {"ok": True, "result": tool.fn(**arguments)}
    except TypeError as exc:
        return {"ok": False, "error": f"bad arguments for '{name}': {exc}"}
    except Exception as exc:  # noqa: BLE001 - tool errors go back to the model, not up the stack
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
