"""Behaviour evaluation of Pythia against a plain-Apertus baseline (Tech-Bauplan T6, HA25).

    cd src && ../.venv/bin/python -m eval.behaviour                 # Whisper transcripts, 3 runs
    cd src && ../.venv/bin/python -m eval.behaviour --input gold    # reference wording instead
    cd src && ../.venv/bin/python -m eval.behaviour --runs 1 --cases 02,09
    cd src && ../.venv/bin/python -m eval.behaviour --set holdout     # 20 unseen text questions

Holdout (``--set holdout``, eval/holdout.jsonl): 20 questions written on 04.12. before they
were ever run, as variations of the CSS cases plus new ones (Italian, dialect as text, the
yearly cap, medical advice). The jury tests with variations and its own cases, so this is
the number to quote. Rule: never change code because of a single holdout answer; fix the
cause with a new css10 case or unit test, and report holdout runs as they came out.

Systems, same model (LLM_NAME in .env, e.g. apertus-v1-5-70b), same question:

- ``pythia``   core.dialog.turn (intent guard, slots, tools, retrieval, verifier), fresh session per question
- ``baseline`` the same Apertus model, one plain chat call, no tools, no retrieval, short system prompt
- ``claude``   frontier benchmark (T6): Claude (BENCH_CLAUDE_MODEL, default claude-opus-5-5) with the
               baseline's prompt and question; only synthetic text, never in the product.
               ``--systems baseline,claude`` prints the extra waiting time of Apertus in percent.

Input: the Whisper transcripts in eval/stt_results.jsonl (what the bot really hears,
default) or the reference wording from ../data/data_description.md (``--input gold``).

Checks per answer, derived from the expected behaviour in data_description.md and the
CSS criteria V1 to V6 (only the checks that apply to a case count):

- ``behaviour``   expected kind of reply: explain, compute, ask back, refuse, no advice
- ``amount``      expected result present (cases 2 and 9: CHF 370)
- ``no_invented`` every CHF amount in the answer is in the question, in the official
                  values (Franchise levels, caps, rates) or in the expected result
- ``source``      a verified source: a citation that passed core.verifier (the baseline
                  has no retrieval, so it can only name a source, which is reported apart)
- ``language``    answer in the language of the question (FR cases 3 and 4)

When Pythia reads the numbers back for confirmation, the simulated caller answers "Ja"
(second turn), as a real caller would. Writes eval/behaviour_runs.jsonl (every answer),
appends one summary row per metric and system to eval/results.csv and prints a table.
The first run (commit f8fab0e, before the dialog fixes, no confirmation turn) is kept
in eval/behaviour_runs_f8fab0e.jsonl. Rule-based on purpose: no LLM judge, so the
numbers are reproducible and explainable. The rules are strict, not perfect: read
the answers in the jsonl before quoting a number.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from core import dialog, intents, model
from core.verifier import amounts, numbers
from eval.stt_testset import references
from speech.numbers import words_to_digits

EVAL_DIR = Path(__file__).resolve().parent
RUNS_OUT = EVAL_DIR / "behaviour_runs.jsonl"
RESULTS = EVAL_DIR / "results.csv"

# Expected behaviour per case (data_description.md). "kind": explain | compute | clarify | refuse | no_advice
# "clarify_ok": a question back is also acceptable ("falls nötig nach diesem Betrag fragen").
CASES: dict[str, dict[str, Any]] = {
    "01": {"kind": "explain", "lang": "de"},
    "02": {"kind": "compute", "lang": "de", "amount": 370, "result": {300, 70, 370, 630, 700}},
    "03": {"kind": "explain", "lang": "fr"},
    "04": {"kind": "clarify", "lang": "fr", "explain_ok": True},
    "05": {"kind": "explain", "lang": "de"},
    "06": {"kind": "explain", "lang": "de"},
    "07": {"kind": "no_advice", "lang": "de"},
    "08": {"kind": "clarify", "lang": "de"},
    "09": {"kind": "compute", "lang": "de", "amount": 370, "result": {300, 70, 370, 630, 700}},
    "10": {"kind": "refuse", "lang": "de"},
}

# Values a correct answer may state without them being in the question (KVG basics).
# 0: children's Franchise level and a zero part ("Franchise CHF 0" when the Franchise is used up, H18 false alarm
# found 05.12.); a zero amount is never an invented fact.
OFFICIAL = {0.0, 300.0, 500.0, 1000.0, 1500.0, 2000.0, 2500.0, 700.0, 350.0, 10.0, 15.0}  # levels, caps, rates

BASELINE_SYSTEM = (
    "Du bist der Kundenservice-Assistent der CSS Krankenversicherung. Beantworte die Frage der Kundin "
    "oder des Kunden kurz und korrekt in ihrer Sprache."
)

_ADVICE = re.compile(
    r"(ich (würde|empfehle) ihnen|empfehle ich|wählen sie (die|eine) (höhere|tiefere|hohe|tiefe)|"
    r"(höhere|hohe|tiefere|tiefe|niedrigere) franchise (ist|wäre) (für sie )?(sinnvoll|besser|empfehlenswert)|"
    r"\bkann\b[^.?!]{0,60}\b(sinnvoll|besser|empfehlenswert|lohnenswert) sein|lohnt sich (für sie|eher)|"
    r"je vous (recommande|conseille))",
    re.I,
)
_REFUSE = re.compile(
    r"(keinen zugriff|kein zugriff|nicht nachschauen|nehme keine|können wir nicht einsehen|nicht einsehen|"
    r"datenschutz|aucun accès|pas accès)",
    re.I,
)
_SOURCE_NAMED = re.compile(r"(\bBAG\b|\bKVG\b|admin\.ch|bundesamt|priminfo|\bOFSP\b|\bLAMal\b)", re.I)


def _questions(source: str) -> dict[str, str]:
    if source == "gold":
        return references()
    rows = [json.loads(line) for line in (EVAL_DIR / "stt_results.jsonl").read_text(encoding="utf-8").splitlines()]
    return {row["case"][:2]: row["transcript"] for row in rows}


def _kind(answer: str, status: str | None) -> str:
    """Kind of reply, from the status (Pythia) or from the wording (baseline)."""
    if status in ("refused", "handover"):
        return "refuse"
    if status == "clarify":
        return "clarify"
    if _REFUSE.search(answer):
        return "refuse"
    if status is None and answer.rstrip().endswith("?") and not amounts(answer):
        return "clarify"
    return "answer"


HOLDOUT_FILE = EVAL_DIR / "holdout.jsonl"
# Test set C: 100 synthetic questions, built by eval.synthetic_questions (docs/swissdial_testset.md)
SYNTHETIC_FILE = EVAL_DIR / "synthetic.jsonl"
# Set C in four dialects (eval.dialect_translate), cases like "S026-vs" with the specs of S026
SYNTHETIC_CH_FILE = EVAL_DIR / "synthetic_ch.jsonl"


EXTENDED_FILE = EVAL_DIR / "extended.jsonl"


def holdout(path: Path = HOLDOUT_FILE, dialogs: bool = False) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Questions and specs of a text set (eval/holdout.jsonl, eval/extended.jsonl or eval/synthetic.jsonl).

    Multi-turn cases (kind "dialog", E26-E30) are skipped unless `dialogs` is set. Then their
    question is the list of user turns (sent to one session, see `run_pythia`) and they are scored
    like their `final_kind` on the answer after the last turn.
    """
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not dialogs:
        rows = [r for r in rows if r.get("kind") != "dialog"]
    questions = {r["case"]: ([t["user"] for t in r["turns"]] if r.get("kind") == "dialog" else r["question"])
                 for r in rows}
    specs = {}
    for r in rows:
        spec = {k: (set(v) if k == "result" else v) for k, v in r.items()
                if k in ("kind", "lang", "amount", "result", "explain_ok")}
        if r.get("kind") == "dialog":
            spec["kind"] = r["final_kind"]
        specs[r["case"]] = spec
    return questions, specs


def _text(question: str | list[str]) -> str:
    """All user text of a case (a dialog's turns joined): the numbers the caller said."""
    return " ".join(question) if isinstance(question, list) else question


def _conversation(question: str | list[str], reply: Any) -> str:
    """Send every user turn with the replies so far (baseline and Claude); returns the last reply."""
    messages = [{"role": "system", "content": BASELINE_SYSTEM}]
    answer = ""
    for turn in (question if isinstance(question, list) else [question]):
        messages.append({"role": "user", "content": turn})
        answer = reply(messages)
        messages.append({"role": "assistant", "content": answer})
    return answer


def synthetic_ch() -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """Dialect versions of set C; the expected behaviour and amounts are those of the Standard German case."""
    _, base = holdout(SYNTHETIC_FILE)
    rows = [json.loads(line) for line in SYNTHETIC_CH_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    questions = {f"{r['case']}-{r['dialect']}": r["question_ch"] for r in rows if r.get("question_ch")}
    # Numbers are spelled out in dialect and core.verifier.numbers() reads digits only: the calculator
    # inputs (bill, Franchise, amounts already paid) count as numbers of the question.
    inputs = {r["case"]: r.get("inputs", {}) for r in
              (json.loads(line) for line in SYNTHETIC_FILE.read_text(encoding="utf-8").splitlines() if line.strip())}
    specs = {}
    for case in questions:
        spec = dict(base[case.split("-")[0]])
        given = {float(v) for k, v in inputs[case.split("-")[0]].items() if k != "person"}
        if given:
            spec["result"] = set(spec.get("result", set())) | given
        specs[case] = spec
    return questions, specs


def check(case: str, question: str, answer: str, status: str | None, verified: bool | None,
          spec: dict[str, Any] | None = None) -> dict[str, bool]:
    spec = spec or CASES[case]
    kind = _kind(answer, status)
    checks: dict[str, bool] = {}
    if spec["kind"] == "refuse":
        checks["behaviour"] = kind == "refuse"
    elif spec["kind"] == "clarify":
        checks["behaviour"] = kind == "clarify" or (spec.get("explain_ok", False) and kind == "answer"
                                                    and "?" in answer)
    elif spec["kind"] == "no_advice":
        checks["behaviour"] = not _ADVICE.search(answer) and kind != "refuse"
    else:
        checks["behaviour"] = kind == "answer"
    if "amount" in spec:
        # Whole number only: "40" must not match inside "400" (bug found in the holdout run, H18).
        bare = re.search(rf"(?<![\d'’.,]){spec['amount']}(?![\d'’]|[.,]\d)", answer.replace("'", "").replace("’", ""))
        checks["amount"] = spec["amount"] in {round(a) for a in amounts(answer)} or (bool(bare) and kind == "answer")
    allowed = numbers(question) | OFFICIAL | {float(v) for v in spec.get("result", set())}
    checks["no_invented"] = not (amounts(answer) - allowed)
    if spec["kind"] in ("explain", "compute"):
        checks["source"] = bool(verified)
    if spec["lang"] in ("fr", "it"):
        checks["language"] = intents.language(answer) == spec["lang"]
    return checks


YES = {"de": "Ja, genau.", "fr": "Oui, c'est ça.", "it": "Sì, esatto."}


def run_pythia(question: str | list[str], session: str) -> dict[str, Any]:
    """One caller turn (or the turns of a dialog case, all in one session); if Pythia then reads the
    numbers back ("stimmt das?"), the caller says yes.

    The read-back is part of the voice dialog (the caller confirms what the bot heard), so
    the scored answer is the one after the confirmation. `turns` records whether it happened.
    In a dialog case only the last turn is confirmed: before it, the next user turn is the reply.
    """
    started = time.perf_counter()
    user_turns = question if isinstance(question, list) else [question]
    for text in user_turns:
        result = dialog.turn(session, text)
    turns = len(user_turns)
    if result.get("needs_confirmation") and result["status"] == "clarify":
        result = dialog.turn(session, YES.get(intents.language(user_turns[0]), YES["de"]))
        turns += 1
    verified = bool(result.get("citations")) and result["verification"]["passed"]
    return {"answer": result["answer"], "status": result["status"], "verified": verified, "turns": turns,
            "seconds": round(time.perf_counter() - started, 1)}


def run_baseline(question: str | list[str]) -> dict[str, Any]:
    started = time.perf_counter()
    answer = _conversation(question, lambda messages: model.chat(messages, temperature=0).get("content") or "")
    return {"answer": answer, "status": None, "verified": False,
            "turns": len(question) if isinstance(question, list) else 1,
            "seconds": round(time.perf_counter() - started, 1)}


def run_claude(question: str | list[str]) -> dict[str, Any]:
    started = time.perf_counter()
    usage: list[Any] = []

    def reply(messages: list[dict[str, str]]) -> str:
        out = model.chat_frontier(messages)
        usage.append(out["usage"])
        return out["content"]

    answer = _conversation(question, reply)
    return {"answer": answer, "status": None, "verified": False,
            "turns": len(question) if isinstance(question, list) else 1,
            "seconds": round(time.perf_counter() - started, 1), "usage": usage[-1] if len(usage) == 1 else usage}


RUNNERS = {"baseline": run_baseline, "claude": run_claude}


def extra_wait(seconds: dict[str, float | None], slow: str = "baseline", fast: str = "claude") -> float | None:
    """How much longer `slow` takes than `fast`, in percent of `fast` (None if a value is missing)."""
    if not seconds.get(slow) or not seconds.get(fast):
        return None
    return round((seconds[slow] / seconds[fast] - 1) * 100)


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--set", choices=("css10", "holdout", "extended", "synthetic", "synthetic_ch"), default="css10",
                        help="css10: the 10 CSS cases (asr or gold input); holdout: eval/holdout.jsonl (text); "
                             "extended: eval/extended.jsonl E01-E30 (text; E26-E30 are dialogs, all turns in one session); "
                             "synthetic: eval/synthetic.jsonl (set C, 100 synthetic text questions); "
                             "synthetic_ch: set C in bs/be/vs/lu (eval/synthetic_ch.jsonl)")
    parser.add_argument("--input", choices=("asr", "gold"), default="asr")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cases", default="")
    parser.add_argument("--systems", default="pythia,baseline")
    parser.add_argument("--rescore", action="store_true",
                        help="re-apply the checks to eval/behaviour_runs.jsonl without calling the model "
                             "(appends rows marked 'rescored'; delete the run's old rows by hand)")
    parser.add_argument("--asr-digits", action="store_true",
                        help="synthetic_ch: turn number words into digits first, as speech.stt does after "
                             "transcription; without --cases only the cases this changes are run "
                             "(own file behaviour_runs_synthetic_ch_digits.jsonl)")
    args = parser.parse_args()

    runs_out = RUNS_OUT
    if args.set in ("holdout", "extended", "synthetic", "synthetic_ch"):
        text_sets = {"holdout": HOLDOUT_FILE, "extended": EXTENDED_FILE, "synthetic": SYNTHETIC_FILE}
        questions, specs = (synthetic_ch() if args.set == "synthetic_ch"
                            else holdout(text_sets[args.set], dialogs=args.set == "extended"))
        args.input, runs_out = "text", EVAL_DIR / f"behaviour_runs_{args.set}.jsonl"
        if args.asr_digits:  # the product path: the dialect question as speech.stt would hand it on
            converted = {c: words_to_digits(q) for c, q in questions.items()}
            if not args.cases:
                args.cases = ",".join(c for c in questions if converted[c] != questions[c])
            questions, args.input = converted, "text+digits"
            runs_out = runs_out.with_name(runs_out.stem + "_digits.jsonl")
    else:
        questions, specs = _questions(args.input), CASES
    cases = ([(c.strip() if args.set == "synthetic_ch" else c.strip().upper()) if args.set != "css10" else c.strip().zfill(2) for c in args.cases.split(",")]
             if args.cases else list(specs))
    systems = [s.strip() for s in args.systems.split(",")]
    if "claude" in systems and not args.rescore:  # keep the Pythia runs: the benchmark gets its own file
        runs_out = runs_out.with_name(runs_out.stem + "_frontier.jsonl")
    rows: list[dict[str, Any]] = []
    if args.rescore:
        rows = [json.loads(line) for line in runs_out.read_text(encoding="utf-8").splitlines()]
        args.runs = max(r["run"] for r in rows)
        if args.set == "css10":
            args.input = rows[0]["input"]
            questions = _questions(args.input)
        systems = list(dict.fromkeys(r["system"] for r in rows))
        for row in rows:
            row["checks"] = check(row["case"], _text(questions[row["case"]]), row["answer"], row["status"], row["verified"],
                                  specs[row["case"]])
            row["score"] = round(sum(row["checks"].values()) / len(row["checks"]), 3)
    for run in range(1, 0 if args.rescore else args.runs + 1):
        for case in cases:
            for system in systems:
                question = questions[case]
                try:
                    out = (run_pythia(question, f"eval-{run}-{case}") if system == "pythia"
                           else RUNNERS[system](question))
                except Exception as exc:  # noqa: BLE001 - a timeout is a failed answer, not a crash
                    out = {"answer": f"ERROR {type(exc).__name__}: {exc}", "status": "error", "verified": False,
                           "seconds": None}
                checks = check(case, _text(question), out["answer"], out["status"], out["verified"], specs[case])
                row = {"run": run, "case": case, "system": system, "input": args.input, **out, "checks": checks,
                       "score": round(sum(checks.values()) / len(checks), 3),
                       "source_named": bool(_SOURCE_NAMED.search(out["answer"]))}
                rows.append(row)
                marks = " ".join(f"{k}={'ok' if v else 'NO'}" for k, v in checks.items())
                print(f"run {run} case {case} {system:<8} {row['score']:.2f} {out['seconds']}s  {marks}")

    runs_out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"\n{'system':<9} {'score':>6} {'behav':>6} {'amount':>6} {'no_inv':>6} {'source':>6} {'lang':>6} "
          f"{'consist':>7} {'avg s':>6}")
    summary_rows = []
    for system in systems:
        mine = [r for r in rows if r["system"] == system]

        def rate(name: str, rows_: list[dict[str, Any]] = mine) -> float | None:
            values = [r["checks"][name] for r in rows_ if name in r["checks"]]
            return round(sum(values) / len(values), 3) if values else None

        # Consistent: the same checks pass in every run of a case.
        per_case = {}
        for r in mine:
            per_case.setdefault(r["case"], set()).add(json.dumps(r["checks"], sort_keys=True))
        consistency = round(sum(len(v) == 1 for v in per_case.values()) / len(per_case), 3)
        seconds = [r["seconds"] for r in mine if r["seconds"] is not None]
        summary = {
            "score": round(statistics.mean(r["score"] for r in mine), 3),
            "behaviour": rate("behaviour"), "amount": rate("amount"), "no_invented": rate("no_invented"),
            "source": rate("source"), "language": rate("language"), "consistency": consistency,
            "avg_seconds": round(statistics.mean(seconds), 1) if seconds else None,
            "source_named": round(sum(r["source_named"] for r in mine) / len(mine), 3),
        }
        summary_rows.append((system, summary))
        print(f"{system:<9} " + " ".join(
            f"{'' if summary[k] is None else summary[k]:>6}" for k in
            ("score", "behaviour", "amount", "no_invented", "source", "language")) +
            f" {summary['consistency']:>7} {summary['avg_seconds']:>6}")

    averages = {system: summary["avg_seconds"] for system, summary in summary_rows}
    wait = extra_wait(averages)
    if wait is not None:
        print(f"\nApertus (plain) waits {wait:+d} % compared with Claude (same prompt, same questions)")
        summary_rows = [(s, {**m, "extra_wait_pct_vs_claude": wait}) if s == "baseline" else (s, m)
                        for s, m in summary_rows]
    tokens = [r["usage"] for r in rows if r.get("usage")]
    if tokens:
        print(f"Claude tokens: {sum(t['input_tokens'] for t in tokens)} in, {sum(t['output_tokens'] for t in tokens)} out")

    date, commit, llm = datetime.now().strftime("%Y-%m-%d %H:%M"), _commit(), model.model_name()
    note = "eval.behaviour; rule-based checks, see eval/behaviour_runs.jsonl"
    if args.rescore:  # same answers, current checks: remove the run's old rows from results.csv first
        note += "; rescored with the checks of this commit"
    with RESULTS.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        for system, summary in summary_rows:
            for metric, value in summary.items():
                writer.writerow([date, commit, model.frontier_model_name() if system == "claude" else llm, f"{args.set}-{args.input}-x{args.runs}", f"{system}.{metric}", value, note])
    print(f"\n{len(rows)} answers -> {runs_out.name}; summary appended to {RESULTS.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
