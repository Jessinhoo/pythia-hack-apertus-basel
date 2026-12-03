"""Extract a JSON object from model text.

Models wrap JSON in code fences or add a sentence around it. We take the first
balanced top-level object and parse it; anything else is a parse error that the
pipeline answers with one corrective retry.
"""

from __future__ import annotations

import json
from typing import Any


class JSONExtractError(ValueError):
    """Raised when no JSON object can be found or parsed."""


def extract_json(text: str | None) -> dict[str, Any]:
    if not text:
        raise JSONExtractError("empty reply")

    start = text.find("{")
    if start == -1:
        raise JSONExtractError("no JSON object in reply")

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    data = json.loads(text[start : index + 1])
                except json.JSONDecodeError as exc:
                    raise JSONExtractError(f"invalid JSON: {exc.msg}") from exc
                if not isinstance(data, dict):
                    raise JSONExtractError("JSON is not an object")
                return data

    raise JSONExtractError("unbalanced braces in reply")
