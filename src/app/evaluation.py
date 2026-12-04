"""Evaluation view of the Streamlit app (JE2): measured numbers, licences and sources.

Reads only aggregated files that are in the repo:

- `eval/swissdial_results.csv`  speech recognition, WER per dialect and model (set B, SwissDial)
- `eval/results.csv`            behaviour runs, Pythia against plain Apertus (holdout, set C)

No SwissDial sentence and no transcript is shown (CC BY-NC 4.0, see docs/swissdial_testset.md).
Everything is plain HTML built here and escaped, styled by theme.css (`.app-eval*`).
"""

from __future__ import annotations

import csv
import html
from pathlib import Path
from typing import Any

SRC = Path(__file__).resolve().parents[1]
SWISSDIAL_RESULTS = SRC / "eval" / "swissdial_results.csv"
BEHAVIOUR_RESULTS = SRC / "eval" / "results.csv"

DIALECTS = [("bs", "Basel"), ("be", "Bern"), ("lu", "Innerschweiz"), ("vs", "Wallis")]
SYSTEMS = {
    "baseline": "Whisper large-v3-turbo (Basis)",
    "finetune": "gcoli turbo, Schweizerdeutsch",
    "flix": "Flix large-v3, Schweizerdeutsch",
}
# Short names for the card labels on phones, where the long names would not fit next to a value.
SYSTEMS_SHORT = {"baseline": "Whisper Basis", "finetune": "gcoli", "flix": "Flix"}
CHOSEN = "flix"  # STT_MODEL_DE, decision Tim 04.12.2026 (docs/swissdial_testset.md)

# Behaviour sets shown, in this order (eval.behaviour writes "<set>-<input>-x<runs>").
BEHAVIOUR_SETS = {
    "holdout": "Holdout: 20 eigene Textfragen, vor dem ersten Lauf geschrieben",
    "synthetic": "Set C: 100 synthetische Fragen, Hochdeutsch",
    "synthetic_ch": "Set C: dieselben Fragen in vier Dialekten (Text, maschinell übersetzt)",
}
BEHAVIOUR_METRICS = [
    ("score", "Gesamt"), ("behaviour", "Verhalten"), ("amount", "Betrag richtig"),
    ("no_invented", "Kein erfundener Betrag"), ("source", "Quelle"), ("avg_seconds", "Ø Sekunden"),
]

LICENCES = [
    ("Apertus v1.5 70B (Antworten)", "Swiss AI Initiative, über CSCS", "Apache-2.0"),
    ("Flix-AI/flix-swissgerman-full (Spracherkennung Dialekt)", "Hugging Face, lokal als CTranslate2",
     "Gewichte Apache-2.0; trainiert auf SRF- und PlaySuisse-Material unter Art. 24d URG "
     "(Forschungsausnahme), für ein CSS-Produkt zu klären"),
    ("Whisper large-v3-turbo (Französisch, Italienisch, Englisch)", "OpenAI, CTranslate2-Kopie deepdml", "MIT"),
    ("gcoli/whisper-large-v3-turbo-swiss-german-mit (verglichen)", "Hugging Face, trainiert auf i4ds/SPC", "MIT"),
    ("SwissDial v1.1 (Testset B)", "ETH Zürich, Dogan-Schönberger, Mäder, Hofmann 2021, arXiv:2103.11401",
     "CC BY-NC 4.0, nur zum Testen, nicht im Repo"),
    ("Testset C (100 Fragen)", "Team Pythia, 04.12.2026; Sollbeträge aus dem Rechner, nie vom Modell",
     "eigen, synthetisch"),
]

NO_DATA = "Dazu gibt es noch keine Messwerte."


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def read_rows(path: Path) -> list[dict[str, str]]:
    if not Path(path).exists():
        return []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


# --- Data -------------------------------------------------------------------------

def wer_table(rows: list[dict[str, str]]) -> dict[str, Any]:
    """WER without numbers per dialect and system, totals per system and the best system."""
    systems = [s for s in SYSTEMS if any(r["system"] == s for r in rows)]
    no_numbers: dict[str, dict[str, float | None]] = {code: {} for code, _ in DIALECTS}
    totals: dict[str, dict[str, Any]] = {}
    for row in rows:
        system, dialect = row["system"], row["dialect"]
        base = system.removesuffix("+digits")
        if base not in SYSTEMS:
            continue
        if system.endswith("+digits"):
            if dialect == "all":
                totals.setdefault(base, {})["wer_digits"] = _float(row["wer"])
            continue
        if dialect in no_numbers:
            no_numbers[dialect][system] = _float(row["wer_no_numbers"])
        elif dialect == "all":
            latency = _float(row["mean_latency_ms"])
            totals.setdefault(system, {}).update({
                "wer": _float(row["wer"]), "wer_no_numbers": _float(row["wer_no_numbers"]),
                "sentences": row["sentences"], "sentences_no_numbers": row["sentences_no_numbers"],
                "latency_s": round(latency / 1000, 1) if latency is not None else None,
            })
    ranked = [s for s in systems if totals.get(s, {}).get("wer_no_numbers") is not None]
    best = min(ranked, key=lambda s: totals[s]["wer_no_numbers"]) if ranked else None
    return {"systems": systems, "no_numbers": no_numbers, "totals": totals, "best": best}


def behaviour_sets(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Pythia and baseline values per shown test set, each system from its own latest run.

    A later run may hold only some systems (the frontier benchmark wrote baseline and Claude only).
    """
    sets: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = row["testset"].rsplit("-", 2)[0]
        if name not in BEHAVIOUR_SETS or row["testset"].split("-")[1:2] != ["text"]:
            continue
        system, _, metric = row["metric"].partition(".")
        value = _float(row["value"])
        if system not in ("pythia", "baseline") or value is None:
            continue
        entry = sets.setdefault(row["testset"], {"testset": row["testset"], "name": name, "model": row["model"],
                                                 "dates": {}, "pythia": {}, "baseline": {}})
        latest = entry["dates"].get(system)
        if latest is None or row["date"] > latest:
            entry["dates"][system], entry[system] = row["date"], {}
            entry["model"] = row["model"]
        if row["date"] == entry["dates"][system]:
            entry[system][metric] = value
    order = list(BEHAVIOUR_SETS)
    return sorted(sets.values(), key=lambda e: (order.index(e["name"]), e["testset"]))


# --- HTML -------------------------------------------------------------------------

def _cell(content: str, label: str, best: bool = False) -> str:
    """A data cell; data-label is its column name, shown next to the value when rows become cards (phones)."""
    cls = ' class="app-eval__best"' if best else ""
    return f"<td data-label='{esc(label)}'{cls}>{content}</td>"


def _table(head: list[str], body: str, kind: str = "num") -> str:
    """One table layout for the whole view: full width, cards per row on narrow screens (theme.css)."""
    cols = "".join(f"<th scope='col'>{esc(h)}</th>" for h in head)
    return (f"<div class='app-eval__wrap'><table class='app-eval__table app-eval__table--{kind}'>"
            f"<thead><tr>{cols}</tr></thead><tbody>{body}</tbody></table></div>")


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.1f} %"


def _num(value: float | None, metric: str) -> str:
    if value is None:
        return "–"
    return f"{value:.1f}" if metric == "avg_seconds" else f"{value:.2f}"


def stt_html(table: dict[str, Any]) -> str:
    systems = table["systems"]
    if not systems:
        return f"<p>{esc(NO_DATA)}</p>"
    star = {s: " ★" if s == CHOSEN else "" for s in systems}
    head = ["Dialekt"] + [SYSTEMS[s] + star[s] for s in systems]
    short = {s: SYSTEMS_SHORT[s] + star[s] for s in systems}
    body = ""
    for code, name in DIALECTS:
        values = table["no_numbers"][code]
        present = [v for v in values.values() if v is not None]
        lowest = min(present) if present else None
        cells = "".join(_cell(_pct(values.get(s)), short[s], values.get(s) is not None and values.get(s) == lowest)
                        for s in systems)
        body += f"<tr><th scope='row'>{esc(name)}</th>{cells}</tr>"
    totals = table["totals"]
    body += "<tr class='app-eval__total'><th scope='row'>Alle Dialekte</th>" + "".join(
        _cell(_pct(totals.get(s, {}).get("wer_no_numbers")), short[s], s == table["best"]) for s in systems) + "</tr>"
    detail = "".join(
        f"<tr><th scope='row'>{esc(SYSTEMS[s])}</th>"
        + _cell(_pct(totals.get(s, {}).get("wer")), "WER")
        + _cell(_pct(totals.get(s, {}).get("wer_digits")), "WER, Zahlwörter als Ziffern")
        + _cell(f"{esc(totals.get(s, {}).get('latency_s', '–'))} s", "Zeit")
        + "</tr>" for s in systems)
    return (
        "<p>Wortfehlerrate (WER, tiefer ist besser) auf den 136 SwissDial-Sätzen ohne Zahl, je 34 pro Dialekt, "
        "gleiche Sätze in jedem Dialekt. Ohne Zahlen, weil ein Modell Zahlen als Wörter schreibt und die "
        "anderen als Ziffern.</p>"
        + _table(head, body)
        + "<p>Alle 200 Sätze, gegen die Referenz mit Ziffern, und mittlere Rechenzeit pro Satz (CPU, ca. 5 s Audio):</p>"
        + _table(["Modell", "WER", "WER, Zahlwörter als Ziffern", "Zeit"], detail)
        + "<p class='app-eval__note'>★ im Einsatz für Deutsch und Dialekt (Entscheid Team: tiefste WER und 102 von "
        "104 Zahlen erkannt). Vermutlich eine Sprecherin oder ein Sprecher pro Dialekt: Die Werte mischen Dialekt und Stimme.</p>"
    )


def behaviour_html(sets: list[dict[str, Any]]) -> str:
    if not sets:
        return f"<p>{esc(NO_DATA)}</p>"
    out = ""
    for entry in sets:
        rows = "".join(
            f"<tr><th scope='row'>{esc(label)}</th>"
            + "".join(_cell(_num(entry[system].get(metric), metric), name) for metric, name in BEHAVIOUR_METRICS)
            + "</tr>"
            for system, label in (("pythia", "Pythia"), ("baseline", "Apertus allein")))
        out += (
            f"<h3>{esc(BEHAVIOUR_SETS[entry['name']])}</h3>"
            + _table(["System"] + [name for _, name in BEHAVIOUR_METRICS], rows)
            + f"<p class='app-eval__note'>Läufe {esc(', '.join(sorted(set(entry['dates'].values()))))}, "
            f"{esc(entry['testset'])}, Modell {esc(entry['model'])}.</p>"
        )
    return (
        "<p>Pythia (Apertus mit Suche in den Quellen, Rechner und Prüfung) gegen Apertus allein mit derselben Frage. "
        "Anteile von 0 bis 1, regelbasiert geprüft. Set C ist <strong>synthetisch</strong>: von uns geschriebene "
        "Fragen, als Text gestellt, keine echten Anrufe.</p>" + out
    )


def licences_html() -> str:
    # Two columns instead of three: the licence sits under the source, so the table fits a laptop without scrolling.
    rows = "".join(
        f"<tr><th scope='row'>{esc(what)}</th>"
        + _cell(f"{esc(source)}<span class='app-eval__licence'>Lizenz: {esc(licence)}</span>", "Quelle und Lizenz")
        + "</tr>" for what, source, licence in LICENCES)
    return (
        _table(["Was", "Quelle und Lizenz"], rows, kind="text")
        + "<p class='app-eval__note'>Die Spracherkennung läuft auf unserem Rechner; Audio wird nicht gespeichert. "
        "Details: docs/swissdial_testset.md im Repo.</p>"
    )


def page_html(swissdial: Path = SWISSDIAL_RESULTS, results: Path = BEHAVIOUR_RESULTS) -> str:
    table = wer_table(read_rows(swissdial))
    sets = behaviour_sets(read_rows(results))
    return (
        "<section class='app-eval' aria-label='Evaluation'>"
        "<h2>Spracherkennung pro Dialekt (Testset B, SwissDial)</h2>"
        f"{stt_html(table)}"
        "<h2>Verhalten: Pythia gegen Apertus allein</h2>"
        f"{behaviour_html(sets)}"
        "<h2>Modelle, Daten und Lizenzen</h2>"
        f"{licences_html()}"
        "</section>"
    )
