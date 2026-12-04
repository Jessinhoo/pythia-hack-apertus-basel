"""Test set C (eval/synthetic.jsonl): complete, separate from the holdout, amounts from the calculator."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval import synthetic_questions as sq  # noqa: E402
from eval.behaviour import SYNTHETIC_FILE, holdout  # noqa: E402
from tools.calculator import cost_share  # noqa: E402


class SyntheticSetTest(unittest.TestCase):
    def test_builder_validates(self):
        self.assertEqual(sq.validate(sq.build()), [])

    def test_file_is_up_to_date(self):
        rows = [json.loads(line) for line in SYNTHETIC_FILE.read_text("utf-8").splitlines() if line.strip()]
        self.assertEqual(rows, json.loads(json.dumps(sq.build())), "run: python -m eval.synthetic_questions")

    def test_amounts_come_from_calculator(self):
        for row in sq.build():
            if row["kind"] != "compute":
                continue
            with self.subTest(case=row["case"]):
                result = cost_share(**row["inputs"])
                self.assertEqual(row["amount"], result["customer_total"])
                self.assertIn(result["insurer_total"], set(row["result"]) | {0})

    def test_loads_like_holdout(self):
        questions, specs = holdout(SYNTHETIC_FILE)
        self.assertEqual(len(questions), 100)
        self.assertEqual({s["kind"] for s in specs.values()}, {"explain", "compute", "clarify", "no_advice", "refuse"})
        self.assertTrue(all(isinstance(s.get("result", set()), set) for s in specs.values()))

    def test_dialect_cases_take_specs_and_inputs_of_the_german_case(self):
        import tempfile
        from unittest import mock

        from eval import behaviour

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ch.jsonl"
            path.write_text(json.dumps({"case": "S026", "dialect": "vs", "question_ch": "Warum zalu i alls?"}) + "\n",
                            encoding="utf-8")
            with mock.patch.object(behaviour, "SYNTHETIC_CH_FILE", path):
                questions, specs = behaviour.synthetic_ch()
        self.assertEqual(questions, {"S026-vs": "Warum zalu i alls?"})
        self.assertEqual(specs["S026-vs"]["amount"], 1200)
        self.assertTrue({1200.0, 2500.0} <= specs["S026-vs"]["result"])  # bill and Franchise allowed


if __name__ == "__main__":
    unittest.main()
