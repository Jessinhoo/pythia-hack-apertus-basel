"""Speech-to-text WER per Swiss German dialect on SwissDial (Tech-Bauplan JE2, test set B).

    cd src && ../.venv/bin/python -m eval.swissdial manifest
    cd src && ../.venv/bin/python -m eval.swissdial transcribe --name baseline
    cd src && ../.venv/bin/python -m eval.swissdial transcribe --name finetune \
        --model gcoli/whisper-large-v3-turbo-swiss-german-mit
    cd src && ../.venv/bin/python -m eval.swissdial score --hyp baseline finetune flix --digits

Three steps:

- ``manifest``    pick N sentences per dialect from SwissDial v1.1 (default 50 for bs, be, vs, lu)
- ``transcribe``  run one Whisper model over the manifest via speech.stt (same decoder, beam 5,
                  domain prompt and language "de" as the product; only STT_MODEL changes)
- ``score``       WER per dialect and model against the Standard German reference, plus
                  mean latency per sentence

Data: SwissDial v1.1 (ETH Zurich), CC BY-NC 4.0, 7.5 GB. Never commit it. Unpack it to
``src/data/raw/swissdial/data1.1/`` (gitignored); manifest and transcripts are written to
``src/data/raw/swissdial/`` as well, because they contain SwissDial text. Only the
aggregated numbers (``eval/swissdial_results.csv``) go into the repo.
Cite: Dogan-Schönberger, Mäder, Hofmann (2021), SwissDial: Parallel Multidialectal Corpus
of Spoken Swiss German, arXiv:2103.11401.

Why the Standard German reference: Whisper writes Swiss German as Standard German, and
dialect has no fixed spelling. The main reference keeps digits as in the original
(sentences_ch_de_numerics.json), because Whisper writes digits; the WER against the
spelled-out variant (sentences_ch_de_transcribed.json) is shown in brackets.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
import unicodedata
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
RAW = SRC / "data" / "raw" / "swissdial"
DATA_ROOT = RAW / "data1.1"
MANIFEST = RAW / "manifest.csv"
RESULTS = Path(__file__).resolve().parent / "swissdial_results.csv"

# CSS test cases -> SwissDial dialect codes
CSS_DIALECTS = {"basel": "bs", "bern": "be", "wallis": "vs", "innerschweiz": "lu"}
LANGUAGE = "de"

# Sentences close to the insurance domain come first.
INSURANCE_RE = re.compile(
    r"versicher|krankenkass|franchise|selbstbehalt|prämie|praemie|rechnung|"
    r"arzt|ärzt|spital|apothek|vergütung|gesundheitskosten",
    re.IGNORECASE,
)
DIGIT_RE = re.compile(r"\d")

# Groups in priority order. "voice_assistant" exists in SwissDial only for GR.
GROUPS = ("insurance", "medicine", "voice_assistant", "numbers", "random")
# Upper bound per group in the first pass so that the set stays mixed;
# free places are then filled in priority order.
DEFAULT_QUOTAS = "insurance=20,medicine=12,voice_assistant=5,numbers=8,random=5"

MANIFEST_FIELDS = [
    "id", "dialect", "wav", "reference_de", "reference_de_spelled",
    "transcript_ch", "topic", "group",
]
HYP_FIELDS = ["id", "dialect", "model", "hypothesis", "latency_ms"]


# ------------------------------------------------------------------ normalisation and WER

_THOUSANDS_RE = re.compile(r"(?<=\d)['’](?=\d)")  # 1'200 -> 1200
_WORD_RE = re.compile(r"\w+")


def words(text: str) -> list[str]:
    """Lower case, ß -> ss, no punctuation; same idea as eval.stt_testset."""
    text = unicodedata.normalize("NFKC", text).lower().replace("ß", "ss")
    text = _THOUSANDS_RE.sub("", text)
    return [w for w in _WORD_RE.findall(text) if w != "_"]


def word_errors(reference: list[str], hypothesis: list[str]) -> int:
    """Levenshtein distance on words (substitutions + deletions + insertions)."""
    row = list(range(len(hypothesis) + 1))
    for i, ref_word in enumerate(reference, 1):
        prev, row[0] = row[0], i
        for j, hyp_word in enumerate(hypothesis, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ref_word != hyp_word))
    return row[-1]


# ------------------------------------------------------------------ csv helpers

def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


# ------------------------------------------------------------------ manifest

def group_of(sentence: dict) -> str:
    if INSURANCE_RE.search(sentence["de"]):
        return "insurance"
    if sentence.get("thema") == "medizin":
        return "medicine"
    if sentence.get("thema") == "voice_assistant":
        return "voice_assistant"
    if DIGIT_RE.search(sentence["de"]):
        return "numbers"
    return "random"


def parse_quotas(text: str) -> dict[str, int]:
    quotas = {}
    for part in text.split(","):
        group, _, count = part.partition("=")
        group = group.strip()
        if group not in GROUPS or not count.strip().isdigit():
            raise ValueError(f"invalid quota '{part}', groups: {', '.join(GROUPS)}")
        quotas[group] = int(count)
    return quotas


def select(candidates: list[dict], count: int, quotas: dict[str, int],
           rng: random.Random) -> list[tuple[dict, str]]:
    """Up to the quota per group first, then fill free places in priority order."""
    groups: dict[str, list[dict]] = {g: [] for g in GROUPS}
    for sentence in sorted(candidates, key=lambda s: s["id"]):
        groups[group_of(sentence)].append(sentence)
    for members in groups.values():
        rng.shuffle(members)

    chosen: list[tuple[dict, str]] = []
    for group in GROUPS:
        take = min(quotas.get(group, 0), count - len(chosen))
        chosen += [(s, group) for s in groups[group][:take]]
        groups[group] = groups[group][take:]
    for group in GROUPS:
        take = count - len(chosen)
        chosen += [(s, group) for s in groups[group][:take]]
    return chosen


def find_audio(root: Path, dialect: str) -> dict[int, Path]:
    """bs/ch_bs_0312.wav -> {312: path}."""
    folder = root / dialect
    if not folder.is_dir():
        sys.exit(f"missing folder {folder}: unpack the dialect first (see docs/swissdial_testset.md)")
    audio = {}
    for wav in folder.glob(f"ch_{dialect}_*.wav"):
        number = wav.stem.rsplit("_", 1)[-1]
        if number.isdigit():
            audio[int(number)] = wav
    return audio


def build_manifest(root: Path, dialects: list[str], per_dialect: int, quotas: dict[str, int],
                   seed: int = 42, same_ids: bool = False) -> list[dict]:
    numerics = {e["id"]: e for e in json.loads((root / "sentences_ch_de_numerics.json").read_text("utf-8"))}
    spelled = {e["id"]: e for e in json.loads((root / "sentences_ch_de_transcribed.json").read_text("utf-8"))}
    audio = {d: find_audio(root, d) for d in dialects}

    def candidates(dialect: str) -> list[dict]:
        return [s for sid, s in numerics.items() if f"ch_{dialect}" in s and sid in audio[dialect]]

    common = None
    if same_ids:  # same sentences in every dialect: fairer comparison between dialects
        common = set.intersection(*({s["id"] for s in candidates(d)} for d in dialects))

    rows = []
    for dialect in dialects:
        pool = [s for s in candidates(dialect) if common is None or s["id"] in common]
        chosen = select(pool, per_dialect, quotas, random.Random(seed))
        if len(chosen) < per_dialect:
            print(f"warning: {dialect} has only {len(chosen)} matching sentences")
        for sentence, group in sorted(chosen, key=lambda x: x[0]["id"]):
            rows.append({
                "id": sentence["id"],
                "dialect": dialect,
                "wav": str(audio[dialect][sentence["id"]]),
                "reference_de": sentence["de"],
                "reference_de_spelled": spelled.get(sentence["id"], {}).get("de", ""),
                "transcript_ch": sentence[f"ch_{dialect}"],
                "topic": sentence.get("thema", ""),
                "group": group,
            })
    return rows


def cmd_manifest(args: argparse.Namespace) -> None:
    try:
        quotas = parse_quotas(args.quotas)
    except ValueError as error:
        sys.exit(str(error))
    rows = build_manifest(args.root, args.dialects, args.per_dialect, quotas, args.seed, args.same_ids)
    write_csv(args.out, rows, MANIFEST_FIELDS)
    print(f"{len(rows)} rows -> {args.out}")
    for dialect in args.dialects:
        counts: dict[str, int] = {}
        for row in rows:
            if row["dialect"] == dialect:
                counts[row["group"]] = counts.get(row["group"], 0) + 1
        print(f"  {dialect}: {counts}")


# ------------------------------------------------------------------ transcribe

def resolve_model(model: str) -> str:
    """Hugging Face id or local path -> something faster-whisper can load.

    Repos with a CTranslate2 copy in ct2/ (e.g. gcoli/whisper-large-v3-turbo-swiss-german-mit)
    are downloaded once and the ct2/ folder is used.
    """
    if Path(model).exists() or "/" not in model:
        return model
    from huggingface_hub import list_repo_files, snapshot_download

    if any(name.startswith("ct2/") for name in list_repo_files(model)):
        return str(Path(snapshot_download(model, allow_patterns=["ct2/*"])) / "ct2")
    return model


def cmd_transcribe(args: argparse.Namespace) -> None:
    if args.model:
        os.environ["STT_MODEL"] = resolve_model(args.model)
    from speech import stt  # after STT_MODEL is set; the model is cached per process

    rows = read_csv(args.manifest)
    if args.limit:
        rows = rows[: args.limit]
    out = args.out or RAW / f"hyp_{args.name}.csv"
    hyps = []
    for n, row in enumerate(rows, 1):
        heard = stt.transcribe(row["wav"], language=LANGUAGE)
        hyps.append({"id": row["id"], "dialect": row["dialect"], "model": heard["model"],
                     "hypothesis": heard["text"], "latency_ms": heard["latency_ms"]})
        print(f"[{n}/{len(rows)}] {row['dialect']} {row['id']:>5} {heard['latency_ms']:>6} ms  {heard['text']}")
    write_csv(out, hyps, HYP_FIELDS)
    print(f"{len(hyps)} transcripts -> {out}")


# ------------------------------------------------------------------ score

def score(manifest: list[dict], hyps: dict[str, list[dict]]) -> list[dict]:
    """Corpus WER per (system, dialect) and over all dialects: errors / reference words."""
    refs = {(r["id"], r["dialect"]): r for r in manifest}
    totals: dict[tuple[str, str], list[float]] = {}
    for name, rows in hyps.items():
        for hyp in rows:
            ref = refs.get((hyp["id"], hyp["dialect"]))
            if ref is None:
                print(f"warning: {name} {hyp['dialect']} {hyp['id']} not in manifest")
                continue
            hyp_words = words(hyp["hypothesis"])
            ref_digits = words(ref["reference_de"])
            ref_spelled = words(ref["reference_de_spelled"] or ref["reference_de"])
            # No number in the reference: digits vs. spelled-out numbers cannot distort the WER.
            no_numbers = ref_digits == ref_spelled
            for key in ((name, hyp["dialect"]), (name, "all")):
                t = totals.setdefault(key, [0, 0, 0, 0, 0, 0.0, 0, 0, 0])
                t[0] += word_errors(ref_digits, hyp_words)
                t[1] += len(ref_digits)
                t[2] += word_errors(ref_spelled, hyp_words)
                t[3] += len(ref_spelled)
                t[4] += 1
                t[5] += float(hyp.get("latency_ms") or 0)
                if no_numbers:
                    t[6] += word_errors(ref_digits, hyp_words)
                    t[7] += len(ref_digits)
                    t[8] += 1
    return [
        {"system": name, "dialect": dialect, "sentences": int(t[4]),
         "wer": round(t[0] / max(t[1], 1), 3),
         "wer_spelled": round(t[2] / max(t[3], 1), 3),
         "wer_no_numbers": round(t[6] / max(t[7], 1), 3), "sentences_no_numbers": int(t[8]),
         "mean_latency_ms": round(t[5] / max(t[4], 1))}
        for (name, dialect), t in sorted(totals.items(), key=lambda kv: (kv[0][0], kv[0][1] == "all", kv[0][1]))
    ]


def with_digits(hyps: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Each system once more as "<name>+digits": number words -> digits (speech.numbers), as in the product."""
    from speech.numbers import words_to_digits

    return {f"{name}+digits": [{**row, "hypothesis": words_to_digits(row["hypothesis"])} for row in rows]
            for name, rows in hyps.items()}


def cmd_score(args: argparse.Namespace) -> None:
    manifest = read_csv(args.manifest)
    hyps = {}
    for item in args.hyp:
        name, _, path = item.partition("=")
        hyps[name] = read_csv(Path(path) if path else RAW / f"hyp_{name}.csv")
    if args.digits:
        hyps.update(with_digits(hyps))
    rows = score(manifest, hyps)
    write_csv(args.out, rows, ["system", "dialect", "sentences", "wer", "wer_spelled", "wer_no_numbers",
                               "sentences_no_numbers", "mean_latency_ms"])
    print(f"{'system':<17}{'dialect':<9}{'n':>4}{'WER':>8}{'(spelled)':>11}{'no numbers':>12}{'ms':>8}")
    for r in rows:
        print(f"{r['system']:<17}{r['dialect']:<9}{r['sentences']:>4}{r['wer']:>8.1%}"
              f"{'(' + format(r['wer_spelled'], '.1%') + ')':>11}"
              f"{format(r['wer_no_numbers'], '.1%') + ' n=' + str(r['sentences_no_numbers']):>12}"
              f"{r['mean_latency_ms']:>8}")
    print(f"-> {args.out}")


# ------------------------------------------------------------------ cli

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    m = sub.add_parser("manifest", help="pick sentences per dialect")
    m.add_argument("--root", type=Path, default=DATA_ROOT, help="unpacked data1.1 folder")
    m.add_argument("--dialects", nargs="+", default=list(CSS_DIALECTS.values()))
    m.add_argument("--per-dialect", type=int, default=50)
    m.add_argument("--quotas", default=DEFAULT_QUOTAS)
    m.add_argument("--same-ids", action="store_true", help="same sentence ids in every dialect")
    m.add_argument("--seed", type=int, default=42)
    m.add_argument("--out", type=Path, default=MANIFEST)
    m.set_defaults(func=cmd_manifest)

    t = sub.add_parser("transcribe", help="run one Whisper model over the manifest")
    t.add_argument("--name", required=True, help="short system name, e.g. baseline or finetune")
    t.add_argument("--model", default="", help="Hugging Face id or path; default STT_MODEL from .env")
    t.add_argument("--manifest", type=Path, default=MANIFEST)
    t.add_argument("--out", type=Path, default=None)
    t.add_argument("--limit", type=int, default=0, help="only the first N rows (smoke test)")
    t.set_defaults(func=cmd_transcribe)

    s = sub.add_parser("score", help="WER per dialect and system")
    s.add_argument("--hyp", nargs="+", required=True, metavar="NAME[=PATH]")
    s.add_argument("--manifest", type=Path, default=MANIFEST)
    s.add_argument("--out", type=Path, default=RESULTS)
    s.add_argument("--digits", action="store_true",
                   help="also score every system with number words turned into digits (speech.numbers)")
    s.set_defaults(func=cmd_score)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
