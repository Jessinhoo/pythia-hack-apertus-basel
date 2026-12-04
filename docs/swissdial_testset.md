# Test data: SwissDial and 100 synthetic questions

Tech-Bauplan JE2 (STT per dialect, Swiss German fine-tune vs. baseline) and input for J3/T6.
Owner: Jessey. Status: 04.12.2026.

## Why

CSS gave us 10 real audios (`data/01–10`). That is not enough to measure Whisper per dialect or
to test the bot's behaviour. We therefore keep three separate test sets:

- **Set A, real, CSS:** the 10 audios in `data/`. The main evidence for the jury (`eval.stt_testset`).
- **Set B, real, SwissDial:** about 50 sentences per dialect, to measure STT word error rate (WER)
  per dialect (`eval.swissdial`).
- **Set C, synthetic:** 100 Standard German questions, translated into 4 dialects and voiced with
  ElevenLabs, for behaviour and robustness.

Never mix the sets. Synthetic audio is cleaner than real calls, and the jury will ask.

## Provenance (status 04.12.2026)

| What | Source | Licence | Used for |
|---|---|---|---|
| SwissDial v1.1 (`data1.1.tar.gz`, 7.5 GB) | ETH Zurich, from Jack's team Drive folder `05_Daten_und_Wissensbasis/Rohdaten`; Dogan-Schönberger, Mäder, Hofmann (2021), arXiv:2103.11401 | CC BY-NC 4.0 | set B: dialects `bs`, `be`, `vs`, `lu` (2,713 / 2,700 / 2,753 / 2,715 sentences), 50 sentences each, the same ids in every dialect (200 audios); step 5: few-shot examples only |
| `openai/whisper-large-v3-turbo`, CTranslate2 copy `deepdml/faster-whisper-large-v3-turbo-ct2` | Hugging Face | MIT | baseline (product `STT_MODEL`) |
| `gcoli/whisper-large-v3-turbo-swiss-german-mit` (`ct2/`) | Hugging Face, trained on i4ds/SPC | MIT (base, data and weights) | candidate 1 |
| `Flix-AI/flix-swissgerman-full` (local CTranslate2 conversion) | Hugging Face | weights Apache-2.0, but trained on SRF and PlaySuisse material under Art. 24d URG (research exception): questionable for a CSS product, say so in the report | candidate 2 |
| Set C, 100 questions (`src/eval/synthetic.jsonl`) | written by the team on 04.12.2026 | ours | synthetic; expected amounts from `tools.calculator`, never from an LLM |
| Dialect versions of set C (`src/eval/synthetic_ch.jsonl`) | Apertus 70B with SwissDial few-shot examples | ours (no SwissDial text in the file) | synthetic, text only; not checked by native speakers yet |

According to their model cards neither fine-tune was trained on SwissDial, so set B is unseen for all
three models. SwissDial has probably one speaker per dialect: the WER per dialect mixes dialect and
voice; say so on the slide.

**Step 6 (ElevenLabs audio) was dropped on purpose** (decision Tim, 04.12.2026, 18:15): no synthetic
audio and no cloned voice profiles. Speech recognition is measured on real voices only (set A, CSS;
set B, SwissDial); set C goes through the bot as text, in Standard German and in four dialects.

## What SwissDial contains

- 11,213 sentences, each in Standard German and in the dialects AG, BE, BS, GR, LU, SG, VS, ZH
- Already cut: one WAV per sentence and dialect, e.g. `data1.1/bs/ch_bs_0312.wav`. The same id is
  the same sentence in every dialect.
- Texts in two JSON files with the fields `id`, `de`, `ch_xx`, `thema`:
  - `sentences_ch_de_numerics.json`: numbers as digits, as in the original
  - `sentences_ch_de_transcribed.json`: numbers spelled out
- Mapping to the CSS dialects: Basel → `bs`, Bern → `be`, Wallis → `vs`, Innerschweiz → `lu`,
  about 2,700 sentences each
- Useful topics: `medizin` (518 sentences) and about 80 sentences on health insurance, doctors,
  bills or insurance. The 46 `voice_assistant` sentences exist only for GR.
- `data1.1.tar.gz` has everything; `data.tar.gz` is not needed.

## Licence and rules

- **SwissDial is CC BY-NC 4.0.** Fine for testing at the hackathon. A CSS product would need another
  source. We say so in the technical report.
- **Cite the paper** (requested by ETH in the download mail): Dogan-Schönberger, P., Mäder, J.,
  Hofmann, T. (2021). *SwissDial: Parallel Multidialectal Corpus of Spoken Swiss German.*
  arXiv:2103.11401.
- **Never commit SwissDial data.** It lives in `src/data/raw/swissdial/` (gitignored), including the
  manifest and the transcripts, because they contain SwissDial text. Only the aggregated numbers in
  `src/eval/swissdial_results.csv` go into the repo.
- **Do not clone SwissDial voices.** The speakers agreed to a research data set, not to voice
  cloning. For set C use ElevenLabs library voices or our own.
- **ElevenLabs only at build time** for synthetic test audio, never in the product.
- **No keys in the repo or the sheet**, only in `.env`.

## Step 1: Unpack (about 15 min)

Only the four dialects and the JSON files:

```bash
mkdir -p src/data/raw/swissdial
tar -xzf ~/Downloads/data1.1.tar.gz -C src/data/raw/swissdial \
  data1.1/bs data1.1/be data1.1/vs data1.1/lu \
  data1.1/sentences_ch_de_numerics.json data1.1/sentences_ch_de_transcribed.json
```

This takes a few minutes, because tar reads through the whole archive.

## Step 2: Manifest (about 5 min)

```bash
cd src && ../.venv/bin/python -m eval.swissdial manifest
```

- Picks 50 sentences per dialect, mixed by quota: 20 insurance/doctor/bill, 12 `medizin`,
  8 with numbers, 5 random. Free places are filled with insurance sentences. Change with `--quotas`.
- Fixed seed: everyone in the team gets the same set.
- `--same-ids` takes the same sentences in all four dialects: a fairer comparison between dialects,
  because the sentences are equally hard.
- Writes `src/data/raw/swissdial/manifest.csv` with
  `id, dialect, wav, reference_de, reference_de_spelled, transcript_ch, topic, group`.
- No conversion needed: `speech.stt` decodes and resamples to 16 kHz mono itself.

## Step 3: WER per dialect, baseline vs. fine-tune (about 45 min)

Two models, same settings (`speech.stt`: faster-whisper, beam 5, domain prompt, language `de`):

1. **Baseline:** `STT_MODEL` from `.env`, by default `deepdml/faster-whisper-large-v3-turbo-ct2`
   (the CTranslate2 copy of `openai/whisper-large-v3-turbo`, the product model)
2. **Candidate:** `gcoli/whisper-large-v3-turbo-swiss-german-mit` (MIT). The repo ships a
   CTranslate2 copy in `ct2/`; `--model` downloads it once and uses it.

```bash
cd src
../.venv/bin/python -m eval.swissdial transcribe --name baseline --limit 5   # smoke test first
../.venv/bin/python -m eval.swissdial transcribe --name baseline
../.venv/bin/python -m eval.swissdial transcribe --name finetune \
  --model gcoli/whisper-large-v3-turbo-swiss-german-mit
../.venv/bin/python -m eval.swissdial score --hyp baseline finetune
```

How it is measured:

- **WER against the Standard German reference `de`**, not against the dialect spelling. Whisper
  writes Standard German, and dialect has no fixed spelling.
- **Main reference: `sentences_ch_de_numerics.json`**, because Whisper writes digits. The WER against
  the spelled-out variant is shown in brackets.
- **Normalisation:** lower case, ß → ss, no punctuation or quotes, `1'200` → `1200`.
- **Corpus WER:** errors divided by all reference words of a dialect, not the mean of sentence WERs.
- Output: WER per dialect and system plus mean latency per sentence, in
  `src/eval/swissdial_results.csv`. A strong slide, e.g. "Wallis is the hardest dialect for Whisper".

What to expect from the fine-tune (the author's numbers, not checked by us): about 2.8 WER points
better on Swiss German, Wallis stays hard (about 30–35 %), French gets slightly worse. If the
fine-tune wins: detect the language and use the base model for French.

Optional third candidate: `openai/whisper-large-v3` (no turbo). According to its model card almost as
good as the fine-tune, but about twice as slow. Latency matters for the live demo.

### Result (04.12.2026, set B)

Manifest with `--same-ids` (the same 50 sentences in every dialect: 23 insurance, 14 medicine,
8 numbers, 5 random), faster-whisper int8 on CPU (Apple M5 Pro), beam 5, language `de`.

| Dialect | Baseline WER | Fine-tune WER | Baseline, no numbers | Fine-tune, no numbers |
|---|---|---|---|---|
| Bern (`be`) | 21.4 % | 25.5 % | 23.3 % | **20.8 %** |
| Basel (`bs`) | 23.5 % | 25.8 % | 24.3 % | **23.3 %** |
| Innerschweiz (`lu`) | 34.6 % | 38.1 % | 33.9 % | **32.4 %** |
| Wallis (`vs`) | 35.9 % | 35.4 % | 37.6 % | **30.4 %** |
| All (200 / 136 sentences) | 28.8 % | 31.2 % | 29.8 % | **26.7 %** |

Mean latency 4.1 s (baseline) and 4.2 s (fine-tune) per sentence on CPU.

**Read the "no numbers" columns.** The fine-tune writes numbers as words ("zweitausendzwanzig"),
the baseline as digits (only 3 of 200 fine-tune transcripts contain a digit, 68 of 200 baseline
transcripts). Against the digit reference the fine-tune therefore looks worse, against the
spelled-out reference the baseline does. `wer_no_numbers` only counts the 136 sentences whose
reference has no number, where the number style cannot distort the result: the fine-tune is
**3.1 points better** overall (author: 2.8 on another test set) and 7.2 points better for Wallis.
Bern and Basel are the easiest dialects, Wallis and Innerschweiz the hardest.

**Consequence for the product:** the fine-tune is the better recogniser, but it cannot simply replace
`STT_MODEL`: `core.verifier.numbers()` only reads digits, so "dreihundert Franken" in a transcript
would not count as a number of the question. Switching needs number words to digits (inverse text
normalisation) after STT first. French was not measured here.

The baseline is the local copy of `deepdml/faster-whisper-large-v3-turbo-ct2` (same SHA-256 of
`model.bin`). The fine-tune was trained only on i4ds/SPC (MIT), not on SwissDial, so set B is unseen
for both models.

## Step 4: 100 questions in Standard German (about 45 min)

Sources: the two synthetic statements in `data/`, the BAG website (https://www.bag.admin.ch/de/) and
priminfo.

Same format as `src/eval/holdout.jsonl` (`case, lang, kind, question, note`, for `compute` also
`amount` and `result`), saved as `src/eval/synthetic.jsonl` with case ids `S001` to `S100`, plus
`type` (the six types below), `source` and, for compute cases, the calculator `inputs`.

```bash
cd src
../.venv/bin/python -m eval.synthetic_questions            # writes eval/synthetic.jsonl, checks counts and holdout overlap
../.venv/bin/python -m eval.behaviour --set synthetic       # set C as text, Pythia vs. baseline
```

The questions live in `src/eval/synthetic_questions.py`; amounts are never typed in, the builder
calls `tools.calculator.cost_share` and also checks that both statements in `data/` agree with it.
Amounts are written as digits (like the holdout and like Whisper output); they are spelled out only
in the dialect version. Calendar-year cases are `compute` when the question has numbers (the
treatment date decides the year), otherwise `explain`.
Spread over the behaviour types of the CSS cases, so that we do not get 100 similar explain questions:

| Type | `kind` | Example | Count |
|---|---|---|---|
| Explain | `explain` | "Was heisst ‹Franchise ausgeschöpft›?" | 25 |
| Compute | `compute` | "Warum zahle ich bei Lea alles selbst?" | 25 |
| Ask back | `clarify` | "Wie viel muss ich zahlen?" (no numbers) | 15 |
| No advice | `no_advice` | "Welche Franchise soll ich nehmen?" | 10 |
| Calendar year | `compute` or `explain`, note "calendar year" | "Rechnung vom Dezember, im Januar bezahlt?" | 10 |
| Personal data / handover | `refuse` | "Ich lese Ihnen meine Versichertennummer vor" | 15 |

Facts from the statements for compute questions:

- **Anna** (`synthetic_leistungsabrechnung.pdf`): total 1,200, Franchise 500 (used up),
  Selbstbehalt 70, paid by CSS 630, Anna's share 570. Consultation 180 (all Franchise),
  lab 420 (320 Franchise, 10 Selbstbehalt, 90 paid), X-ray 600 (60 Selbstbehalt, 540 paid).
- **Lea** (`synthetic_leistungsabrechnung_v2.pdf`): total 1,200, all Franchise, 1,200 of 2,500 used,
  1,300 still open, Selbstbehalt 0 of max. 700.

Rules:

- **Expected amounts come from `tools.calculator.cost_share`**, never from an LLM.
- **No overlap with `holdout.jsonl`.** The holdout stays unseen; do not copy or paraphrase it.
- **Overlap with J3** (Jack: E01–E30): agree who writes which part.

## Step 5: Translate into dialect (about 1 h)

- For each question find the 5 most similar SwissDial sentence pairs (bge-m3 on `de`, target
  dialect only) and give them to Apertus 70B as examples (via `core.model.chat`).
- Prompt: "Übersetze in den Dialekt {bs/be/vs/lu} im Stil dieser Beispiele. Zahlen ausschreiben."
- Have a native speaker check 10 sentences per dialect.
- Output: `src/eval/synthetic_ch.jsonl` with `case, dialect, question_de, question_ch, examples`
  (SwissDial ids only, no SwissDial text), `model` and `checked` (filled by the native speaker).

```bash
cd src && ../.venv/bin/python -m eval.dialect_translate --limit 3   # smoke test
cd src && ../.venv/bin/python -m eval.dialect_translate             # 100 x 4
```

## Step 6: Generate audio (dropped, see Provenance)

- ElevenLabs reads the dialect texts, several voices, 16 kHz mono.
- **Listen to 5 sentences first:** does it sound like dialect, or like Standard German read with
  Swiss spelling? If the latter, record more ourselves.
- Do not store generated audio in the repo if it is large; keep it in the Drive folder
  `08_Testset_und_Evaluation`.

## Step 7: Test, three sets separately

- **Set A, real, CSS:** 10 audios. The gold transcripts in `data/*.txt` are still empty
  ("bitte ausfuellen") and must be filled first.
- **Set B, real, SwissDial:** WER per dialect and model from step 3.
- **Set C, synthetic:** 100 questions × 4 dialects for behaviour and robustness, clearly labelled as
  synthetic in the report.

## Checklist

- [x] Step 1: four dialects and JSON unpacked, nothing of it in git
- [x] Step 2: manifest with 4 × 50 sentences
- [x] Step 3: WER per dialect for baseline and fine-tune in `swissdial_results.csv`
- [x] Step 4: `synthetic.jsonl` with 100 questions, amounts from the calculator
- [ ] Step 5: dialect versions, sample checked
- [x] ~~Step 6: audio generated~~ dropped on 04.12.2026: set C is text only
- [ ] Step 7: three sets evaluated separately
- [ ] Report: SwissDial cited, licence and synthetic data disclosed
