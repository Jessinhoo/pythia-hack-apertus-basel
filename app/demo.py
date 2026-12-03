"""Command-line demo of the pipeline.

    python -m app.demo                      # default question
    python -m app.demo "Wie hoch ist der Selbstbehalt?"

Runs without any key: if no endpoint is configured, the mock backend answers.
"""

from __future__ import annotations

import json
import sys

from core import model, pipeline

DEFAULT_QUESTION = "Wie hoch ist der Selbstbehalt bei Diebstahl ausserhalb der Wohnung?"


def main(argv: list[str]) -> int:
    print("=" * 60)
    print(" pythia-hack-apertus-basel - pipeline demo")
    print("=" * 60)
    try:
        backend = model.mode()
    except model.ModelConfigError as exc:
        print(f"[error] {exc}")
        return 1
    print(f"Backend: {backend} | tool mode: {pipeline.tool_mode()}")
    if backend == "mock":
        print("[info] Mock backend (no endpoint in .env). Set APERTUS_MODE=remote or local to use Apertus.")

    question = " ".join(argv) or DEFAULT_QUESTION
    print(f"\nQuestion: {question}\n")
    result = pipeline.run(question)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] != "error" else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
