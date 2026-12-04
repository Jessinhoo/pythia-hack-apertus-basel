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

## Step 4: 100 questions in Standard German (about 45 min)

Sources: the two synthetic statements in `data/`, the BAG website (https://www.bag.admin.ch/de/) and
priminfo.

Same format as `src/eval/holdout.jsonl` (`case, lang, kind, question, note`, for `compute` also
`amount` and `result`), saved as `src/eval/synthetic.jsonl` with case ids `S001` to `S100`.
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
- Output: `case, dialect, question_ch` next to the questions.

## Step 6: Generate audio (about 1 h)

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

- [ ] Step 1: four dialects and JSON unpacked, nothing of it in git
- [ ] Step 2: manifest with 4 × 50 sentences
- [ ] Step 3: WER per dialect for baseline and fine-tune in `swissdial_results.csv`
- [ ] Step 4: `synthetic.jsonl` with 100 questions, amounts from the calculator
- [ ] Step 5: dialect versions, sample checked
- [ ] Step 6: audio generated, 5 samples listened to
- [ ] Step 7: three sets evaluated separately
- [ ] Report: SwissDial cited, licence and synthetic data disclosed
