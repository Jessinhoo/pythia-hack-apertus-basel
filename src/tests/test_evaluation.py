"""Tests for the evaluation view (app.evaluation): aggregates only, no SwissDial text. Run: python -m pytest -q"""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from app import evaluation


def _write(path: Path, header: list[str], rows: list[list]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


class EvaluationDataTest(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.dir = Path(self._dir.name)

    def tearDown(self):
        self._dir.cleanup()

    def test_wer_table_per_dialect_and_model(self):
        path = _write(self.dir / "s.csv", ["system", "dialect", "sentences", "wer", "wer_spelled", "wer_no_numbers",
                                           "sentences_no_numbers", "mean_latency_ms"], [
            ["baseline", "bs", 50, 0.235, 0.278, 0.243, 34, 4138],
            ["baseline", "all", 200, 0.288, 0.33, 0.298, 136, 4104],
            ["flix", "bs", 50, 0.182, 0.225, 0.203, 34, 6293],
            ["flix", "all", 200, 0.234, 0.277, 0.252, 136, 6133],
            ["flix+digits", "all", 200, 0.236, 0.283, 0.257, 136, 6133],
        ])
        table = evaluation.wer_table(evaluation.read_rows(path))
        self.assertEqual(table["systems"], ["baseline", "flix"])  # +digits rows are a column, not a system
        self.assertEqual(table["no_numbers"]["bs"]["flix"], 0.203)
        self.assertEqual(table["totals"]["flix"]["wer_digits"], 0.236)
        self.assertEqual(table["totals"]["baseline"]["latency_s"], 4.1)
        self.assertEqual(table["best"], "flix")

    def test_behaviour_latest_rows_per_set(self):
        header = ["date", "commit", "model", "testset", "metric", "value", "notes"]
        path = _write(self.dir / "r.csv", header, [
            ["2026-12-04 10:00", "a", "m", "synthetic-text-x1", "pythia.score", "0.5", ""],
            ["2026-12-04 18:29", "b", "m", "synthetic-text-x1", "pythia.score", "0.85", ""],
            ["2026-12-04 18:29", "b", "m", "synthetic-text-x1", "baseline.score", "0.589", ""],
            ["2026-12-04 18:29", "b", "m", "synthetic-text-x1", "pythia.language", "", ""],
            ["2026-12-04 18:29", "b", "m", "css10-asr-x3", "pythia.score", "0.9", ""],
        ])
        sets = evaluation.behaviour_sets(evaluation.read_rows(path))
        self.assertEqual([s["testset"] for s in sets], ["synthetic-text-x1"])
        self.assertEqual(sets[0]["pythia"]["score"], 0.85)
        self.assertEqual(sets[0]["baseline"]["score"], 0.589)
        self.assertNotIn("language", sets[0]["pythia"])  # empty values are skipped
        self.assertEqual(sets[0]["dates"]["pythia"], "2026-12-04 18:29")

    def test_each_system_keeps_its_own_latest_run(self):
        header = ["date", "commit", "model", "testset", "metric", "value", "notes"]
        path = _write(self.dir / "r.csv", header, [
            ["2026-12-04 12:00", "a", "m", "holdout-text-x3", "pythia.score", "0.938", ""],
            ["2026-12-04 12:00", "a", "m", "holdout-text-x3", "baseline.score", "0.602", ""],
            ["2026-12-04 16:12", "b", "m", "holdout-text-x3", "baseline.score", "0.61", ""],
        ])
        entry = evaluation.behaviour_sets(evaluation.read_rows(path))[0]
        self.assertEqual((entry["pythia"]["score"], entry["baseline"]["score"]), (0.938, 0.61))
        self.assertEqual(entry["dates"], {"pythia": "2026-12-04 12:00", "baseline": "2026-12-04 16:12"})

    def test_page_from_repo_files_shows_numbers_licences_and_no_corpus_text(self):
        page = evaluation.page_html()
        for text in ("Flix", "gcoli", "SwissDial", "CC BY-NC 4.0", "Art. 24d URG", "synthetisch", "Wallis"):
            self.assertIn(text, page)
        self.assertNotIn("<script", page)
        # Aggregates only: no sentence from the SwissDial manifest may appear.
        manifest = Path(evaluation.SRC) / "data" / "raw" / "swissdial" / "manifest.csv"
        if manifest.exists():
            with manifest.open(encoding="utf-8") as handle:
                for row in list(csv.DictReader(handle))[:50]:
                    self.assertNotIn(row["reference_de"], page)

    def test_every_table_uses_one_layout_with_labels_for_phone_cards(self):
        page = evaluation.page_html()
        tables = page.count("<table")
        self.assertGreaterEqual(tables, 3)
        self.assertEqual(page.count("<div class='app-eval__wrap'><table class='app-eval__table"), tables)
        self.assertNotIn("<td>", page)  # every data cell carries its column name (data-label)
        # Licence table: two columns, the licence sits under the source.
        licences = evaluation.licences_html()
        self.assertEqual(licences.count("<th scope='col'>"), 2)
        self.assertIn("<span class='app-eval__licence'>Lizenz: CC BY-NC 4.0", licences)

    def test_missing_files_give_a_note_not_a_crash(self):
        page = evaluation.page_html(swissdial=self.dir / "none.csv", results=self.dir / "none.csv")
        self.assertIn("noch keine Messwerte", page)


if __name__ == "__main__":
    unittest.main()
