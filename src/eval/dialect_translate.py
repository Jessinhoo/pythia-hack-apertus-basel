"""Translate test set C into four Swiss German dialects (docs/swissdial_testset.md, step 5).

    cd src && ../.venv/bin/python -m eval.dialect_translate --limit 3      # smoke test
    cd src && ../.venv/bin/python -m eval.dialect_translate                # 100 x 4 -> eval/synthetic_ch.jsonl

For each question and dialect, the 5 most similar SwissDial sentence pairs (bge-m3 on the
Standard German side, only sentences that exist in the target dialect) go to Apertus 70B
(core.model.chat) as style examples. Numbers are spelled out in dialect, as a caller says them.

SwissDial (CC BY-NC 4.0) is only used as in-context examples at build time; its text is not
written to the output. Output: eval/synthetic_ch.jsonl with case, dialect, question_ch,
examples (SwissDial ids). The translations are synthetic and must be spot-checked by a
native speaker (10 per dialect, column ``checked``) before the audio is generated.
"""

from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from core import model
from eval.swissdial import CSS_DIALECTS, DATA_ROOT, RAW

EVAL_DIR = Path(__file__).resolve().parent
QUESTIONS = EVAL_DIR / "synthetic.jsonl"
OUT = EVAL_DIR / "synthetic_ch.jsonl"
EMB_CACHE = RAW / "de_bge-m3.npy"  # embeddings of SwissDial Standard German sentences (gitignored)
K = 12

DIALECT_NAMES = {"bs": "Baseldeutsch", "be": "Berndeutsch", "vs": "Walliserdeutsch", "lu": "Luzerndeutsch (Innerschweiz)"}

# Short reminders of typical features, so that the four versions do not collapse into one
# generic Swiss German. Only a nudge: the SwissDial examples carry the actual spelling.
DIALECT_HINTS = {
    "bs": "Artikel «dr», «isch», «gsi», «nid», «mir hän», «-li» als Verkleinerung.",
    "be": "l wird oft zu u («viu», «Gäut»), Endungen auf «-ä», «isch», «nid», «mir hei», «gäng».",
    "vs": "Endungen auf «-u» und «-i», «ischt», «nit», «miär», «dischi», alte Formen wie «ds» und «t».",
    "lu": "«esch», «ond», «ned», «mer händ», Endungen auf «-e», «gsii».",
}

SYSTEM = (
    "Du übersetzt Kundenfragen an eine Krankenversicherung aus dem Hochdeutschen in einen Schweizer Dialekt. "
    "Schreib so, wie eine Person aus der Region am Telefon spricht, in der Schreibweise der Beispiele. "
    "Zahlen schreibst du aus, so wie man sie im Dialekt sagt. Fachbegriffe wie Franchise, Selbstbehalt, "
    "Prämie, Leistungsabrechnung und CSS bleiben gleich. Nichts hinzufügen, nichts weglassen, keine Erklärung: "
    "gib nur den übersetzten Satz zurück."
)


def load_pairs(root: Path = DATA_ROOT) -> list[dict[str, Any]]:
    """SwissDial sentences with numbers spelled out (sentences_ch_de_transcribed.json)."""
    return json.loads((root / "sentences_ch_de_transcribed.json").read_text("utf-8"))


def sentence_embeddings(pairs: list[dict[str, Any]]) -> np.ndarray:
    if EMB_CACHE.exists():
        emb = np.load(EMB_CACHE)
        if len(emb) == len(pairs):
            return emb
    emb = model.embed([p["de"] for p in pairs])
    EMB_CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.save(EMB_CACHE, emb)
    return emb


def nearest(query_emb: np.ndarray, emb: np.ndarray, pairs: list[dict[str, Any]], dialect: str,
            k: int = K) -> list[dict[str, Any]]:
    """Top k pairs by cosine similarity that exist in the target dialect."""
    mask = np.array([f"ch_{dialect}" in p for p in pairs])
    scores = np.where(mask, emb @ query_emb, -np.inf)
    return [pairs[i] for i in np.argsort(-scores)[:k]]


def messages(question: str, dialect: str, examples: list[dict[str, Any]]) -> list[dict[str, str]]:
    shots = "\n\n".join(f"Hochdeutsch: {e['de']}\n{DIALECT_NAMES[dialect]}: {e[f'ch_{dialect}']}" for e in examples)
    user = (f"Übersetze in {DIALECT_NAMES[dialect]} im Stil dieser Beispiele. Zahlen ausschreiben. "
            f"Typisch für {DIALECT_NAMES[dialect]}: {DIALECT_HINTS[dialect]}\n\n"
            f"{shots}\n\nHochdeutsch: {question}\n{DIALECT_NAMES[dialect]}:")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def clean(text: str, dialect: str) -> str:
    text = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    text = re.sub(rf"^{re.escape(DIALECT_NAMES[dialect])}:\s*", "", text)
    return text.strip().strip('"„“').strip()


def translate(question: str, dialect: str, examples: list[dict[str, Any]]) -> str:
    reply = model.chat(messages(question, dialect, examples), temperature=0, max_tokens=300)
    return clean(reply.get("content") or "", dialect)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dialects", nargs="+", default=list(CSS_DIALECTS.values()))
    parser.add_argument("--limit", type=int, default=0, help="only the first N questions")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    rows = [json.loads(line) for line in QUESTIONS.read_text("utf-8").splitlines() if line.strip()]
    if args.limit:
        rows = rows[: args.limit]
    pairs = load_pairs()
    emb = sentence_embeddings(pairs)
    q_emb = model.embed([r["question"] for r in rows], query=True)

    jobs = []
    for i, row in enumerate(rows):
        for dialect in args.dialects:
            jobs.append((row, dialect, nearest(q_emb[i], emb, pairs, dialect)))

    def run(job: tuple[dict[str, Any], str, list[dict[str, Any]]]) -> dict[str, Any]:
        row, dialect, examples = job
        text = translate(row["question"], dialect, examples)
        print(f"{row['case']} {dialect}: {text}", flush=True)
        return {"case": row["case"], "dialect": dialect, "question_de": row["question"], "question_ch": text,
                "examples": [e["id"] for e in examples], "model": model.model_name(), "checked": ""}

    with ThreadPoolExecutor(args.workers) as pool:
        out = list(pool.map(run, jobs))
    empty = [f"{o['case']}/{o['dialect']}" for o in out if not o["question_ch"]]
    args.out.write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in out), encoding="utf-8")
    print(f"{len(out)} translations -> {args.out}" + (f"; empty: {', '.join(empty)}" if empty else ""))
    return 1 if empty else 0


if __name__ == "__main__":
    raise SystemExit(main())
