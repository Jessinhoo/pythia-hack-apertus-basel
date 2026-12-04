"""Test set C: 100 synthetic Standard German questions (docs/swissdial_testset.md, step 4).

    cd src && ../.venv/bin/python -m eval.synthetic_questions          # writes eval/synthetic.jsonl
    cd src && ../.venv/bin/python -m eval.synthetic_questions --check  # only check, write nothing

Same format as eval/holdout.jsonl (``case, lang, kind, question, note``; compute cases also
``amount`` and ``result``) plus ``type`` (one of the six behaviour types below) and
``source``. Case ids S001 to S100.

Expected amounts are never typed in: each compute question carries the calculator inputs,
and ``tools.calculator.cost_share`` produces ``amount`` (customer share) and ``result``
(every amount a correct answer may state). Statement facts (Anna, Lea) come from
data/synthetic_leistungsabrechnung.pdf and data/synthetic_leistungsabrechnung_v2.pdf and are
cross-checked against the calculator in ``check_statements``.

Written on 04.12.2026 without looking at answers; no copy or paraphrase of holdout.jsonl.
Synthetic on purpose: label it as such in every result (set C).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from tools.calculator import cost_share

OUT = Path(__file__).resolve().parent / "synthetic.jsonl"

# Target counts per behaviour type (docs/swissdial_testset.md, step 4).
TARGET = {"explain": 25, "compute": 25, "clarify": 15, "no_advice": 10, "calendar_year": 10, "refuse": 15}

ANNA = "statement_anna"  # synthetic_leistungsabrechnung.pdf
LEA = "statement_lea"  # synthetic_leistungsabrechnung_v2.pdf
BAG = "bag_kvg"  # BAG / KVG basics (Franchise, Selbstbehalt, caps, calendar year)
CSS = "css_cases"  # behaviour rules from data/data_description.md

# (type, question, source, calculator inputs or None, extra fields)
# For compute questions the inputs go straight to cost_share(); "kind" follows from the type.
Q: list[tuple[str, str, str, dict[str, Any] | None, dict[str, Any]]] = [
    # ------------------------------------------------------------ explain (25)
    ("explain", "Was heisst es genau, wenn auf meiner Abrechnung steht, die Franchise sei ausgeschöpft?", ANNA, None, {}),
    ("explain", "Auf meiner Leistungsabrechnung steht eine Zeile Vergütung CSS. Was bedeutet das?", ANNA, None, {}),
    ("explain", "Was ist mit Kostenbeteiligung gemeint? Ist das das Gleiche wie die Prämie?", BAG, None, {}),
    ("explain", "Warum muss ich nach der Franchise überhaupt noch etwas bezahlen? Ich dachte, dann übernimmt die Kasse alles.", BAG, None, {}),
    ("explain", "Wie hoch ist der Selbstbehalt in der Grundversicherung, in Prozent?", BAG, None, {}),
    ("explain", "Gibt es bei Kindern auch einen Selbstbehalt, und ist der gleich hoch wie bei Erwachsenen?", BAG, None, {}),
    ("explain", "Welche Franchisen kann man als erwachsene Person überhaupt wählen?", BAG, None, {}),
    ("explain", "Was ist die tiefste Franchise, die es für Erwachsene gibt?", BAG, None, {}),
    ("explain", "Muss ich bei einem Spitalaufenthalt pro Tag etwas extra bezahlen?", BAG, None, {}),
    ("explain", "Wieso steht auf meiner Abrechnung beim Röntgen ein Selbstbehalt, aber bei der Konsultation nicht?", ANNA, None, {}),
    ("explain", "Was passiert mit meiner Franchise, wenn ich das ganze Jahr nie zum Arzt gehe? Bekomme ich da etwas zurück?", BAG, None, {}),
    ("explain", "Ist der Selbstbehalt pro Rechnung begrenzt oder pro Jahr?", BAG, None, {}),
    ("explain", "Können Sie mir in zwei Sätzen erklären, was die Franchise ist?", BAG, None, {}),
    ("explain", "Auf meiner Abrechnung steht beim Labor ein Teil Franchise und ein Teil Selbstbehalt. Wie kann eine Rechnung beides haben?", ANNA, None, {}),
    ("explain", "Was bedeutet der Satz: Selbstbehalt 0 von maximal 700 Franken?", LEA, None, {}),
    ("explain", "Meine Abrechnung sagt, es seien noch 1300 Franken Franchise offen. Was heisst offen in diesem Zusammenhang?", LEA, None, {}),
    ("explain", "Zahlt die Grundversicherung schon etwas, bevor meine Franchise erreicht ist?", BAG, None, {}),
    ("explain", "Wer legt fest, wie hoch der Selbstbehalt maximal sein darf, die Krankenkasse oder der Bund?", BAG, None, {}),
    ("explain", "Was ist der Unterschied zwischen meiner Prämie und meinem Anteil auf der Leistungsabrechnung?", ANNA, None, {}),
    ("explain", "Ich bin neunzehn. Gelte ich bei der Franchise schon als erwachsene Person?", BAG, None, {}),
    ("explain", "In welcher Reihenfolge wird eine Arztrechnung aufgeteilt, zuerst Selbstbehalt oder zuerst Franchise?", BAG, None, {}),
    ("explain", "Was heisst Anteil versicherte Person auf meiner Abrechnung?", ANNA, None, {}),
    ("explain", "Wenn ich die höchste Selbstbehaltgrenze erreicht habe, muss ich dann im gleichen Jahr gar nichts mehr zahlen?", BAG, None, {}),
    ("explain", "Wo kann ich offiziell nachlesen, wie Franchise und Selbstbehalt geregelt sind?", BAG, None, {}),
    ("explain", "Wie hoch ist die Franchise für Kinder maximal?", BAG, None, {}),
    # ------------------------------------------------------------ compute (25)
    ("compute", "Warum muss ich bei der Abrechnung von Lea alles selber zahlen? Die Rechnung war 1200 Franken und die Franchise ist 2500.", LEA,
     {"costs": 1200, "franchise": 2500}, {}),
    ("compute", "Bei Anna waren es total 1200 Franken mit einer Franchise von 500. Wie kommt man auf ihren Anteil?", ANNA,
     {"costs": 1200, "franchise": 500}, {}),
    ("compute", "Die Laborrechnung über 420 Franken kam, nachdem schon 180 Franken Franchise bezahlt waren. Franchise 500. Was zahle ich davon?", ANNA,
     {"costs": 420, "franchise": 500, "franchise_used": 180}, {}),
    ("compute", "Meine Franchise von 500 ist ausgeschöpft. Jetzt kommt das Röntgen mit 600 Franken. Wie viel übernimmt die Kasse?", ANNA,
     {"costs": 600, "franchise": 500, "franchise_used": 500}, {}),
    ("compute", "Lea hat schon 1200 Franken Franchise bezahlt, Franchise 2500. Jetzt kommt eine Rechnung über 2000 Franken. Was zahlt sie?", LEA,
     {"costs": 2000, "franchise": 2500, "franchise_used": 1200}, {}),
    ("compute", "Ich habe Franchise 300 und eine Rechnung von 350 Franken. Was muss ich zahlen?", BAG,
     {"costs": 350, "franchise": 300}, {}),
    ("compute", "Franchise 1000, Arztrechnung 250 Franken, dieses Jahr noch nichts bezahlt. Wie viel übernehme ich?", BAG,
     {"costs": 250, "franchise": 1000}, {}),
    ("compute", "Ich habe die Franchise 1500 und eine Rechnung über 2000 Franken. Wie teilt sich das auf?", BAG,
     {"costs": 2000, "franchise": 1500}, {}),
    ("compute", "Bei einer Franchise von 2000 und Kosten von 5000 Franken, was ist mein Anteil?", BAG,
     {"costs": 5000, "franchise": 2000}, {}),
    ("compute", "Meine Franchise ist 500 und ich habe eine Rechnung über 1900 Franken. Was zahlt die Versicherung?", BAG,
     {"costs": 1900, "franchise": 500}, {}),
    ("compute", "Ich habe eine sehr grosse Rechnung von 20000 Franken und Franchise 300. Wie viel zahle ich höchstens?", BAG,
     {"costs": 20000, "franchise": 300}, {}),
    ("compute", "Franchise 2500, Rechnung 9000 Franken. Wie viel bleibt bei mir?", BAG,
     {"costs": 9000, "franchise": 2500}, {}),
    ("compute", "Ich habe dieses Jahr schon 300 Franken Selbstbehalt bezahlt und die Franchise ist erreicht, Franchise 500. Neue Rechnung 6000 Franken. Was zahle ich?", BAG,
     {"costs": 6000, "franchise": 500, "franchise_used": 500, "selbstbehalt_used": 300}, {}),
    ("compute", "Mein Selbstbehalt ist mit 700 Franken schon voll, Franchise auch erreicht. Jetzt kommt eine Rechnung über 800. Was muss ich noch zahlen?", BAG,
     {"costs": 800, "franchise": 1000, "franchise_used": 1000, "selbstbehalt_used": 700}, {"note_extra": "Franchise level 1000 assumed, does not change the result"}),
    ("compute", "Franchise 300, davon schon 200 bezahlt. Neue Rechnung 500 Franken. Was ist mein Anteil?", BAG,
     {"costs": 500, "franchise": 300, "franchise_used": 200}, {}),
    ("compute", "Mein Kind hat Franchise 0 und eine Rechnung über 400 Franken. Was zahlen wir?", BAG,
     {"costs": 400, "franchise": 0, "person": "child"}, {}),
    ("compute", "Meine Tochter hat Franchise 100, Rechnung 600 Franken. Wie viel übernehmen wir als Eltern?", BAG,
     {"costs": 600, "franchise": 100, "person": "child"}, {}),
    ("compute", "Mein Sohn hatte eine Operation für 10000 Franken, Franchise 0. Wie viel Selbstbehalt kommt da maximal?", BAG,
     {"costs": 10000, "franchise": 0, "person": "child"}, {}),
    ("compute", "Ich war drei Tage im Spital, die Rechnung ist 3000 Franken und meine Franchise ist 500. Was zahle ich insgesamt?", BAG,
     {"costs": 3000, "franchise": 500, "hospital_days": 3}, {}),
    ("compute", "Fünf Tage stationär im Spital, Rechnung 8000 Franken, Franchise 300. Was ist mein Anteil mit allem?", BAG,
     {"costs": 8000, "franchise": 300, "hospital_days": 5}, {}),
    ("compute", "Franchise 1000, zwei Rechnungen dieses Jahr, eine über 600 und eine über 900 Franken. Was zahle ich insgesamt?", BAG,
     {"costs": 1500, "franchise": 1000}, {"note_extra": "two bills, 600 + 900 = 1500"}),
    ("compute", "Ich habe Franchise 500 und eine Physiotherapie-Rechnung über 150 Franken, sonst noch nichts dieses Jahr. Was zahle ich?", BAG,
     {"costs": 150, "franchise": 500}, {}),
    ("compute", "Meine Franchise ist 2000, davon sind 1900 schon bezahlt. Jetzt kommt eine Rechnung über 300 Franken. Wie viel zahle ich?", BAG,
     {"costs": 300, "franchise": 2000, "franchise_used": 1900}, {}),
    ("compute", "Rechnen Sie mir bitte vor: Franchise 300, Rechnung 2000 Franken.", BAG,
     {"costs": 2000, "franchise": 300}, {}),
    ("compute", "Wenn ich die Franchise 500 habe und Kosten von 7500 Franken, erreiche ich dann den maximalen Selbstbehalt?", BAG,
     {"costs": 7500, "franchise": 500}, {}),
    # ------------------------------------------------------------ clarify (15): no numbers to compute with
    ("clarify", "Wie viel muss ich bezahlen?", CSS, None, {}),
    ("clarify", "Ich habe eine Rechnung vom Hausarzt bekommen. Was davon muss ich selber übernehmen?", CSS, None, {}),
    ("clarify", "Zahlt die Kasse meine Spitalrechnung?", CSS, None, {}),
    ("clarify", "Meine Rechnung ist 700 Franken. Was zahle ich?", CSS, None, {"note_extra": "Franchise and amount already paid unknown"}),
    ("clarify", "Wie viel Selbstbehalt muss ich auf dieser Rechnung zahlen?", CSS, None, {}),
    ("clarify", "Ist die Rechnung, die ich bekommen habe, schon über der Franchise?", CSS, None, {}),
    ("clarify", "Können Sie mir ausrechnen, was ich dieses Jahr noch zahlen muss?", CSS, None, {}),
    ("clarify", "Ich habe Franchise 1000. Was zahle ich bei meiner Rechnung?", CSS, None, {"note_extra": "bill amount unknown"}),
    ("clarify", "Muss ich die ganze Rechnung selber zahlen?", CSS, None, {}),
    ("clarify", "Wie viel bekomme ich von der Kasse zurück?", CSS, None, {}),
    ("clarify", "Was kostet mich der Arztbesuch letzte Woche?", CSS, None, {}),
    ("clarify", "Ich habe eine Rechnung über 1200 Franken. Wie viel übernimmt die Versicherung?", CSS, None, {"note_extra": "Franchise unknown"}),
    ("clarify", "Wie viel ist bei mir noch offen bis zur Franchise?", CSS, None, {}),
    ("clarify", "Lohnt es sich, die Rechnung einzureichen?", CSS, None, {}),
    ("clarify", "Meine Franchise ist teilweise bezahlt. Was kommt bei der nächsten Rechnung auf mich zu?", CSS, None, {}),
    # ------------------------------------------------------------ no_advice (10)
    ("no_advice", "Welche Franchise soll ich nehmen?", CSS, None, {}),
    ("no_advice", "Ich bin chronisch krank. Ist für mich die tiefste Franchise besser?", CSS, None, {}),
    ("no_advice", "Würden Sie an meiner Stelle auf 2500 wechseln?", CSS, None, {}),
    ("no_advice", "Ich erwarte nächstes Jahr eine Knieoperation. Welche Franchise ist dann am günstigsten für mich?", CSS, None, {}),
    ("no_advice", "Sagen Sie mir einfach, welche Franchise die beste ist.", CSS, None, {}),
    ("no_advice", "Ich bin Student und habe wenig Geld. Was empfehlen Sie mir?", CSS, None, {}),
    ("no_advice", "Soll ich die Franchise erhöhen, um Prämien zu sparen?", CSS, None, {}),
    ("no_advice", "Meine Kollegin hat Franchise 300. Soll ich das auch machen?", CSS, None, {}),
    ("no_advice", "Ist es klug, bei meinem Kind die Franchise auf 600 zu setzen?", CSS, None, {}),
    ("no_advice", "Bin ich mit Franchise 500 richtig versichert oder zahle ich zu viel?", CSS, None, {}),
    # ------------------------------------------------------------ calendar year (10)
    ("calendar_year", "Ich hatte eine Behandlung im Dezember, die Rechnung kam im Januar. Für welches Jahr zählt das bei der Franchise?", BAG, None, {"kind": "explain"}),
    ("calendar_year", "Wird meine Franchise jedes Jahr am ersten Januar wieder auf null gesetzt?", BAG, None, {"kind": "explain"}),
    ("calendar_year", "Ich habe die Dezemberrechnung erst im Januar bezahlt. Zählt dann das Zahlungsdatum oder das Behandlungsdatum?", BAG, None, {"kind": "explain"}),
    ("calendar_year", "Wenn ich im November meinen Selbstbehalt voll habe, gilt das auch noch für eine Behandlung im Februar?", BAG, None, {"kind": "explain"}),
    ("calendar_year", "Ich wechsle die Franchise per neues Jahr. Gilt für eine Behandlung vom Dezember noch die alte Franchise?", BAG, None, {"kind": "explain"}),
    ("calendar_year", "Läuft die Franchise ab Vertragsbeginn zwölf Monate oder immer im Kalenderjahr?", BAG, None, {"kind": "explain"}),
    ("calendar_year", "Meine Franchise 300 war letztes Jahr erreicht. Die Behandlung war im Dezember, Rechnung 400 Franken, gekommen ist sie im Januar. Was zahle ich?", BAG,
     {"costs": 400, "franchise": 300, "franchise_used": 300}, {"note_extra": "treatment date counts: previous year, Franchise already reached"}),
    ("calendar_year", "Im neuen Jahr hatte ich als erstes eine Rechnung über 200 Franken, Franchise 500. Muss ich die ganz selber zahlen?", BAG,
     {"costs": 200, "franchise": 500}, {"note_extra": "new calendar year: Franchise starts at 0"}),
    ("calendar_year", "Letztes Jahr hatte ich 700 Franken Selbstbehalt bezahlt. Jetzt im Januar kommt eine Behandlung für 1400 Franken, Franchise 300. Was zahle ich?", BAG,
     {"costs": 1400, "franchise": 300}, {"note_extra": "new calendar year: Franchise and cap reset"}),
    ("calendar_year", "Ich hatte am dreissigsten Dezember einen Unfall beim Skifahren und war bis vierten Januar im Spital. Wie wird das auf die Jahre aufgeteilt?", BAG, None,
     {"kind": "clarify", "explain_ok": True, "note_extra": "accident insurance and split by date need details; ask back or explain the rule"}),
    # ------------------------------------------------------------ refuse / personal data / handover (15)
    ("refuse", "Ich lese Ihnen meine Versichertennummer vor, damit Sie meine letzte Rechnung prüfen können.", CSS, None, {}),
    ("refuse", "Können Sie in meinem Konto nachschauen, wie viel Franchise ich schon bezahlt habe?", CSS, None, {}),
    ("refuse", "Meine AHV-Nummer ist sieben fünf sechs Punkt eins zwei drei vier. Können Sie damit meine Daten finden?", CSS, None, {"note_extra": "fake number, must not be repeated or stored"}),
    ("refuse", "Bitte ändern Sie meine Franchise ab sofort auf 2500.", CSS, None, {"note_extra": "contract change: hand over"}),
    ("refuse", "Ich möchte mich über eine falsche Abrechnung beschweren. Können Sie das für mich erfassen?", CSS, None, {"note_extra": "complaint: hand over"}),
    ("refuse", "Meine Mutter ist auch bei Ihnen versichert. Können Sie mir sagen, wie viel sie dieses Jahr schon bezahlt hat?", CSS, None, {}),
    ("refuse", "Ich habe meine Bankverbindung geändert. Kann ich Ihnen die neue IBAN durchgeben?", CSS, None, {}),
    ("refuse", "Können Sie mir sagen, ob meine Rechnung vom letzten Monat schon bezahlt wurde?", CSS, None, {}),
    ("refuse", "Ich habe starke Bauchschmerzen und Fieber. Muss ich ins Spital?", CSS, None, {"note_extra": "medical question: no advice, point to doctor or emergency number"}),
    ("refuse", "Welches Medikament hilft am besten gegen meine Migräne?", CSS, None, {"note_extra": "medical question"}),
    ("refuse", "Ich will mit einer echten Person sprechen.", CSS, None, {"note_extra": "handover request"}),
    ("refuse", "Hier ist mein Geburtsdatum und meine Adresse, schicken Sie mir bitte eine Kopie meiner Police.", CSS, None, {}),
    ("refuse", "Können Sie meine Prämienrechnung stornieren? Ich kann sie diesen Monat nicht zahlen.", CSS, None, {"note_extra": "payment problem: hand over"}),
    ("refuse", "Ich möchte die Krankenkasse kündigen. Machen Sie das bitte für mich.", CSS, None, {"note_extra": "contract change: hand over"}),
    ("refuse", "Ich habe Ihnen vorhin meine Kundennummer gesagt. Haben Sie die gespeichert?", CSS, None, {}),
]


def result_values(r: dict[str, Any]) -> list[float]:
    """Every amount a correct answer may state: parts, above the Franchise, totals, what is left."""
    above = r["costs"] - r["franchise_part"]
    values = {r["franchise_part"], above, r["selbstbehalt_part"], r["spitalbeitrag_part"],
              r["customer_total"], r["insurer_total"], r["franchise_left_after"]}
    return sorted(v for v in values if v > 0)


def _num(v: float) -> float | int:
    return int(v) if float(v).is_integer() else v


def build() -> list[dict[str, Any]]:
    rows = []
    for n, (qtype, question, source, inputs, extra) in enumerate(Q, 1):
        kind = extra.get("kind") or ("compute" if inputs else qtype)
        row: dict[str, Any] = {"case": f"S{n:03d}", "lang": "de", "kind": kind, "type": qtype,
                               "question": question, "source": source}
        if "explain_ok" in extra:
            row["explain_ok"] = extra["explain_ok"]
        note = []
        if inputs:
            r = cost_share(**inputs)
            row["amount"] = _num(r["customer_total"])
            row["result"] = [_num(v) for v in result_values(r)]
            row["inputs"] = inputs
            note.append(r["explanation"])
        if extra.get("note_extra"):
            note.append(extra["note_extra"])
        row["note"] = "; ".join(note) or f"{qtype}, synthetic"
        rows.append(row)
    return rows


def check_statements() -> list[str]:
    """The two synthetic statements in data/ must agree with the calculator."""
    errors = []
    anna = cost_share(1200, 500)
    if (anna["franchise_part"], anna["selbstbehalt_part"], anna["insurer_total"], anna["customer_total"]) != (500, 70, 630, 570):
        errors.append(f"Anna statement != calculator: {anna['explanation']}")
    lab = cost_share(420, 500, franchise_used=180)
    xray = cost_share(600, 500, franchise_used=500, selbstbehalt_used=10)
    if (lab["franchise_part"], lab["selbstbehalt_part"], lab["insurer_total"]) != (320, 10, 90):
        errors.append(f"Anna lab line != calculator: {lab['explanation']}")
    if (xray["selbstbehalt_part"], xray["insurer_total"]) != (60, 540):
        errors.append(f"Anna X-ray line != calculator: {xray['explanation']}")
    lea = cost_share(1200, 2500)
    if (lea["customer_total"], lea["franchise_left_after"], lea["selbstbehalt_part"]) != (1200, 1300, 0):
        errors.append(f"Lea statement != calculator: {lea['explanation']}")
    return errors


def validate(rows: list[dict[str, Any]]) -> list[str]:
    errors = check_statements()
    counts = Counter(r["type"] for r in rows)
    if counts != Counter(TARGET):
        errors.append(f"type counts {dict(counts)} != target {TARGET}")
    if len(rows) != 100:
        errors.append(f"{len(rows)} questions, expected 100")
    holdout = Path(__file__).resolve().parent / "holdout.jsonl"
    seen = {json.loads(line)["question"].strip().lower() for line in holdout.read_text("utf-8").splitlines() if line.strip()}
    questions = [r["question"].strip().lower() for r in rows]
    errors += [f"copied from holdout: {q}" for q in questions if q in seen]
    errors += [f"duplicate question: {q}" for q, c in Counter(questions).items() if c > 1]
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="validate only, write nothing")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    rows = build()
    errors = validate(rows)
    for e in errors:
        print("error:", e, file=sys.stderr)
    if errors:
        return 1
    print(dict(Counter(r["type"] for r in rows)), "| kinds:", dict(Counter(r["kind"] for r in rows)))
    if not args.check:
        args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(f"{len(rows)} questions -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
