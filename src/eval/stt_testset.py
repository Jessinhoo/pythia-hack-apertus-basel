"""Transcribe the CSS test audios (../data/*.wav) and run them through the pipeline.

    cd src && ../.venv/bin/python -m eval.stt_testset

Writes eval/stt_results.jsonl (transcript, word error rate against the
reference question in ../data/data_description.md, language, latency, pipeline
status, intent, answer).
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from core import pipeline
from speech import stt

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
OUT = Path(__file__).resolve().parent / "stt_results.jsonl"

# Expected intent per case, from the expected behaviour in data_description.md.
EXPECTED_INTENT = {
    "01": "answer", "02": "calculate", "03": "answer", "04": "calculate", "05": "answer",
    "06": "answer", "07": "no_recommendation", "08": "calculate", "09": "calculate", "10": "pii_refusal",
}


def references() -> dict[str, str]:
    """Case number -> spoken question in the original language (FR for French cases)."""
    text = (DATA_DIR / "data_description.md").read_text(encoding="utf-8")
    refs = {}
    for block in re.split(r"\n## ", text)[1:]:
        number = block[:2].strip(".").zfill(2)
        match = re.search(r"\*\*Kundenfrage(?: \(FR\))?:\*\*\s*[„\"](.+?)[“\"]\s*$", block, re.M)
        if match:
            refs[number] = match.group(1)
    return refs


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    text = re.sub(r"(?<=\d)'(?=\d)", "", text)  # 1'000 -> 1000
    return re.findall(r"[\w']+", text)


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate (Levenshtein on words / reference length)."""
    ref, hyp = _words(reference), _words(hypothesis)
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return round(row[-1] / max(len(ref), 1), 3)


def main() -> None:
    rows = []
    refs = references()
    for audio in sorted(DATA_DIR.glob("*.wav")):
        number = audio.stem[:2]
        heard = stt.transcribe(str(audio))
        result = pipeline.run(heard["text"]) if heard["text"] else None
        row = {
            "case": audio.stem,
            "transcript": heard["text"],
            "wer": wer(refs[number], heard["text"]) if number in refs else None,
            "intent_ok": (result["intent"] if result else "") == EXPECTED_INTENT.get(number),
            "language": heard["language"],
            "stt_ms": heard["latency_ms"],
            "status": result["status"] if result else "no_speech",
            "intent": result["intent"] if result else "",
            "answer": result["answer"] if result else "",
            "backend": result["meta"]["backend"] if result else "",
        }
        rows.append(row)
        print(f"{row['case']:<24} {row['language']} WER {row['wer']:.2f} {row['stt_ms']:>6} ms  "
              f"{row['intent']:<17}{'ok ' if row['intent_ok'] else 'NOK'} {row['status']:<11} {row['answer'][:70]}")
    scored = [r["wer"] for r in rows if r["wer"] is not None]
    print(f"\nMean WER {sum(scored) / len(scored):.3f} | intent correct {sum(r['intent_ok'] for r in rows)}/{len(rows)}")
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"\n{len(rows)} cases -> {OUT}")


if __name__ == "__main__":
    main()
