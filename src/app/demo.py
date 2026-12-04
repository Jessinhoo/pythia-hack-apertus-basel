"""Command-line demo of the pipeline.

    python -m app.demo                      # default question
    python -m app.demo "Wie hoch ist der Selbstbehalt?"
    python -m app.demo --chat               # multi-turn dialog (core.dialog), empty line ends
    python -m app.demo ../data/01_basel_frage01.wav   # audio: Whisper first


Runs without any key: if no endpoint is configured, the mock backend answers.
"""

from __future__ import annotations

import json
import sys

from core import dialog, model, pipeline

AUDIO_SUFFIXES = (".wav", ".mp3", ".m4a", ".ogg", ".flac")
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
        print("[info] Mock backend (no endpoint in .env). Set LLM_MODE=remote or local to use Apertus.")

    if argv[:1] == ["--chat"]:
        return chat()

    question = " ".join(argv) or DEFAULT_QUESTION
    if len(argv) == 1 and argv[0].lower().endswith(AUDIO_SUFFIXES):
        from speech import stt

        heard = stt.transcribe(argv[0])
        print(f"Heard ({heard['language']}, {heard['latency_ms']} ms, {heard['model']}): {heard['text']}")
        question = heard["text"]
    print(f"\nQuestion: {question}\n")
    result = pipeline.run(question)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] != "error" else 2


def chat() -> int:
    """Interactive multi-turn mode: one session, slots shown after every turn."""
    session_id = None
    print("\nChat mode (core.dialog). Empty line or 'exit' ends.\n")
    while True:
        try:
            text = input("Sie: ").strip()
        except EOFError:
            break
        if not text or text.lower() in ("exit", "quit"):
            break
        result = dialog.turn(session_id, text)
        session_id = result["session_id"]
        print(f"Bot: {result['answer']}")
        filled = {k: v for k, v in result["slots"].items() if v is not None}
        flag = " | waiting for confirmation" if result["needs_confirmation"] else ""
        print(f"     [{result['status']} | intent {result['intent']} | slots {filled}{flag}]\n")
    if session_id:
        dialog.reset(session_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
