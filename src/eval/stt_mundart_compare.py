"""Compare what the app's audio upload heard with the scripted Swiss German text (J3 audio set 1).

    python -m eval.stt_mundart_compare eval/stt_mundart_upload_transcripts.jsonl
    python -m eval.stt_mundart_compare eval/stt_mundart_upload_transcripts_flix.jsonl eval/stt_mundart_upload_flix.csv

Input: one JSON line per file, {"file", "transcript", "seconds"}: the text the Streamlit app put
into the field "Was möchten Sie wissen?" after uploading the MP3 (src/eval/audio_mundart/).
Reference: eval/elevenlabs_mundart_testset.csv (text_mundart = what ElevenLabs spoke,
text_hochdeutsch = meaning in Standard German, amounts as digits).

Whisper writes Swiss German as Standard German, so the word error rate against the dialect
text is high by design. What matters for the bot: are the amounts and key words right?
Writes eval/stt_mundart_upload.csv or the path given second (one row per case: both texts, transcript, WER, amounts,
word differences); the reading of the errors is in eval/stt_mundart_upload.md.
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
from pathlib import Path

EVAL = Path(__file__).parent
REFERENCE = EVAL / "elevenlabs_mundart_testset.csv"
OUT_CSV = EVAL / "stt_mundart_upload.csv"

_TOKEN = re.compile(r"[\wäöüéèàç]+(?:-[\wäöüéèàç]+)*", re.I)
_AMOUNT = re.compile(r"\d+")


def plain_numbers(text: str) -> str:
    """6'000, 6’000 and 6.000 -> 6000 (thousands separators, not decimals)."""
    return re.sub(r"(?<=\d)['’.](?=\d{3}\b)", "", text)


def tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(plain_numbers(text))]


def wer(reference: list[str], hypothesis: list[str]) -> float:
    """Word error rate: (substitutions + deletions + insertions) / words in the reference."""
    previous = list(range(len(hypothesis) + 1))
    for i, ref in enumerate(reference, 1):
        current = [i] + [0] * len(hypothesis)
        for j, hyp in enumerate(hypothesis, 1):
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ref != hyp))
        previous = current
    return previous[-1] / max(len(reference), 1)


def amounts(text: str) -> list[str]:
    return sorted(_AMOUNT.findall(plain_numbers(text)))


def differences(reference: str, hypothesis: str) -> str:
    """Word differences 'reference -> heard', for reading the errors case by case."""
    ref, hyp = tokens(reference), tokens(hypothesis)
    parts = []
    for op, a, b, c, d in difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        left, right = " ".join(ref[a:b]) or "–", " ".join(hyp[c:d]) or "–"
        parts.append(f"{left} → {right}")
    return "; ".join(parts)


def main(argv: list[str]) -> int:
    runs = {json.loads(line)["file"]: json.loads(line) for line in Path(argv[0]).read_text(encoding="utf-8").splitlines() if line.strip()}
    rows = []
    for ref in csv.DictReader(REFERENCE.open(encoding="utf-8")):
        run = runs.get(ref["audio_datei"], {"transcript": "", "seconds": None})
        heard = run["transcript"]
        expected, got = amounts(ref["text_hochdeutsch"]), amounts(heard)
        rows.append({
            "id": ref["id"], "dialekt": ref["dialekt"], "typ": ref["typ"], "audio_datei": ref["audio_datei"],
            "soll_mundart": ref["text_mundart"], "soll_hochdeutsch": ref["text_hochdeutsch"], "transkript": heard,
            "wer_mundart": round(wer(tokens(ref["text_mundart"]), tokens(heard)), 3),
            "wer_hochdeutsch": round(wer(tokens(ref["text_hochdeutsch"]), tokens(heard)), 3),
            "zahlen_soll": " ".join(expected), "zahlen_erkannt": " ".join(got),
            "zahlen_ok": "ja" if expected == got else "nein",
            "unterschiede_mundart": differences(ref["text_mundart"], heard),
            "sekunden": run["seconds"],
        })
    out_csv = Path(argv[1]) if len(argv) > 1 else OUT_CSV
    with out_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{out_csv.name}: {len(rows)} rows, amounts right {sum(r['zahlen_ok'] == 'ja' for r in rows)}/{len(rows)}, "
          f"mean WER Mundart {sum(r['wer_mundart'] for r in rows) / len(rows):.2f}, "
          f"Hochdeutsch {sum(r['wer_hochdeutsch'] for r in rows) / len(rows):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
