"""Tests for eval.swissdial (manifest selection and WER). Run: python -m unittest -v"""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from eval.swissdial import (
    build_manifest,
    group_of,
    parse_quotas,
    score,
    select,
    word_errors,
    words,
)


def sentence(sid: int, de: str, topic: str = "random", **dialects: str) -> dict:
    return {"id": sid, "de": de, "thema": topic, **{f"ch_{d}": text for d, text in dialects.items()}}


class NormalisationTest(unittest.TestCase):
    def test_case_punctuation_sharp_s_and_thousands(self):
        self.assertEqual(words("Die Franchise: 1'200 Fr. – «Grüße»!"),
                         ["die", "franchise", "1200", "fr", "grüsse"])

    def test_word_errors(self):
        self.assertEqual(word_errors(["a", "b", "c", "d"], ["a", "x", "c"]), 2)
        self.assertEqual(word_errors(["a", "b"], ["a", "b"]), 0)
        self.assertEqual(word_errors([], ["a"]), 1)


class SelectionTest(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(group_of(sentence(1, "Die Krankenkasse zahlt.")), "insurance")
        self.assertEqual(group_of(sentence(2, "Er hustet.", "medizin")), "medicine")
        self.assertEqual(group_of(sentence(3, "Es kostet 5 Franken.")), "numbers")
        self.assertEqual(group_of(sentence(4, "Es regnet.")), "random")

    def test_quotas_first_then_fill_by_priority(self):
        pool = ([sentence(i, "Arzt") for i in range(10)]
                + [sentence(100 + i, "Er hustet.", "medizin") for i in range(10)]
                + [sentence(200 + i, "Es regnet.") for i in range(10)])
        chosen = select(pool, 8, {"insurance": 2, "medicine": 2, "random": 2}, random.Random(1))
        groups = [g for _, g in chosen]
        self.assertEqual(len(chosen), 8)
        self.assertEqual(groups.count("medicine"), 2)
        self.assertEqual(groups.count("random"), 2)
        self.assertEqual(groups.count("insurance"), 4)  # 2 by quota + 2 free places

    def test_invalid_quota(self):
        with self.assertRaises(ValueError):
            parse_quotas("foo=3")


class ManifestTest(unittest.TestCase):
    def test_only_sentences_with_text_and_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = [
                sentence(1, "Die Krankenkasse zahlt 1'200 Franken.", bs="D Krankekasse zahlt."),
                sentence(2, "Es regnet.", bs="Es rägnet."),
                sentence(3, "Nur Text, keine Aufnahme.", bs="Nur Text."),
                sentence(4, "Kein Basler Text.", be="Kei Text."),
            ]
            for name in ("sentences_ch_de_numerics.json", "sentences_ch_de_transcribed.json"):
                (root / name).write_text(json.dumps(data), encoding="utf-8")
            (root / "bs").mkdir()
            for sid in (1, 2, 4):
                (root / "bs" / f"ch_bs_{sid:04d}.wav").touch()

            rows = build_manifest(root, ["bs"], 10, parse_quotas("insurance=5"))
        self.assertEqual([r["id"] for r in rows], [1, 2])
        self.assertEqual(rows[0]["group"], "insurance")
        self.assertTrue(rows[0]["wav"].endswith("ch_bs_0001.wav"))


class ScoreTest(unittest.TestCase):
    def test_corpus_wer_per_dialect_and_overall(self):
        manifest = [
            {"id": "1", "dialect": "bs", "reference_de": "a b c d", "reference_de_spelled": ""},
            {"id": "2", "dialect": "vs", "reference_de": "a b", "reference_de_spelled": ""},
        ]
        hyps = {"base": [
            {"id": "1", "dialect": "bs", "hypothesis": "A, b c d!", "latency_ms": "100"},
            {"id": "2", "dialect": "vs", "hypothesis": "x", "latency_ms": "300"},
        ]}
        rows = {(r["system"], r["dialect"]): r for r in score(manifest, hyps)}
        self.assertEqual(rows[("base", "bs")]["wer"], 0.0)
        self.assertEqual(rows[("base", "vs")]["wer"], 1.0)
        self.assertEqual(rows[("base", "all")]["wer"], round(2 / 6, 3))  # errors / all reference words
        self.assertEqual(rows[("base", "all")]["mean_latency_ms"], 200)

    def test_wer_without_numbers_ignores_number_style(self):
        # A model that spells numbers out must not lose on sentences that contain numbers.
        manifest = [
            {"id": "1", "dialect": "bs", "reference_de": "für 2020 geplant",
             "reference_de_spelled": "für zweitausendzwanzig geplant"},
            {"id": "2", "dialect": "bs", "reference_de": "a b", "reference_de_spelled": "a b"},
        ]
        hyps = {"spells": [
            {"id": "1", "dialect": "bs", "hypothesis": "für zweitausendzwanzig geplant", "latency_ms": "1"},
            {"id": "2", "dialect": "bs", "hypothesis": "a x", "latency_ms": "1"},
        ]}
        row = {(r["system"], r["dialect"]): r for r in score(manifest, hyps)}[("spells", "bs")]
        self.assertEqual(row["wer"], 0.4)  # number style counts against it here
        self.assertEqual(row["wer_no_numbers"], 0.5)  # only sentence 2
        self.assertEqual(row["sentences_no_numbers"], 1)

    def test_digits_variant_converts_number_words(self):
        from eval.swissdial import with_digits

        manifest = [{"id": "1", "dialect": "bs", "reference_de": "für 2020 geplant",
                     "reference_de_spelled": "für zweitausendzwanzig geplant"}]
        hyps = {"spells": [{"id": "1", "dialect": "bs", "hypothesis": "für zweitausendzwanzig geplant",
                            "latency_ms": "1"}]}
        hyps.update(with_digits(hyps))
        rows = {(r["system"], r["dialect"]): r for r in score(manifest, hyps)}
        self.assertEqual(rows[("spells", "bs")]["wer"], round(1 / 3, 3))
        self.assertEqual(rows[("spells+digits", "bs")]["wer"], 0.0)


if __name__ == "__main__":
    unittest.main()
