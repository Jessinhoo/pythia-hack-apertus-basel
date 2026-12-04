# Test data: SwissDial and 100 synthetic questions

Tech-Bauplan JE2 (STT per dialect, Swiss German fine-tune vs. baseline) and input for J3/T6.
Owner: Jessey. Status: 04.12.2026.

## Why

CSS gave us 10 real audios (`data/01–10`). That is not enough to measure Whisper per dialect or
to test the bot's behaviour. We therefore keep three separate test sets:

- **Set A, real, CSS:** the 10 audios in `data/`. The main evidence for the jury (`eval.stt_testset`).
- **Set B, real, SwissDial:** about 50 sentences per dialect, to measure STT word error rate (WER)
  per dialect (`eval.swissdial`).
- **Set C, synthetic:** 100 Standard German questions, translated into 4 dialects (text only, see
  step 6), for behaviour and robustness.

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
../.venv/bin/python -m eval.swissdial transcribe --name flix --model /path/to/flix-swissgerman-full-ct2
../.venv/bin/python -m eval.swissdial score --hyp baseline finetune flix --digits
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
Three systems: baseline `whisper-large-v3-turbo` (MIT), fine-tune 1 `gcoli/whisper-large-v3-turbo-swiss-german-mit`
("gcoli", MIT) and fine-tune 2 `Flix-AI/flix-swissgerman-full` ("Flix", full large-v3, weights Apache-2.0).

WER on the 136 sentences whose reference has **no number** (main metric, see below):

| Dialect | Baseline | gcoli | Flix |
|---|---|---|---|
| Bern (`be`) | 23.3 % | 20.8 % | 21.3 % |
| Basel (`bs`) | 24.3 % | 23.3 % | **20.3 %** |
| Innerschweiz (`lu`) | 33.9 % | 32.4 % | **30.4 %** |
| Wallis (`vs`) | 37.6 % | 30.4 % | **29.0 %** |
| **All (136 sentences)** | 29.8 % | 26.7 % | **25.2 %** |

All 200 sentences, against the digit reference (`wer`), the spelled-out reference (`wer_spelled`) and
after number words -> digits (`+digits`, `speech.numbers`, as in the product):

| System | `wer` | `wer_spelled` | `wer`, `+digits` | Numbers as | Mean latency per sentence |
|---|---|---|---|---|---|
| Baseline | 28.8 % | 33.0 % | 28.9 % | digits (68 of 200 transcripts) | 4.1 s |
| gcoli | 31.2 % | 26.9 % | 27.4 % | **words** (3 of 200 with a digit) | 4.2 s |
| Flix | 23.4 % | 27.7 % | 23.6 % | digits (63 of 200 transcripts) | 6.1 s (6.3 s without load) |

`python -m eval.swissdial score --hyp baseline finetune flix --digits` writes all rows to
`src/eval/swissdial_results.csv`. The Flix run shared the CPU with other jobs; 20 sentences measured again
without load: gcoli 4.2 s, Flix 6.3 s per sentence (so the load did not inflate the Flix time).

**Why the "no numbers" WER decides.** gcoli writes numbers as words ("zweitausendzwanzig"), baseline and
Flix as digits. Against the digit reference gcoli therefore looks worse, against the spelled-out reference
the baseline does: the WER would measure the number style, not the recognition. `wer_no_numbers` only
counts the 136 sentences without a number, where the style cannot matter.

### Winner: Flix (decision Tim, 04.12.2026)

The rule agreed first: lowest WER without numbers wins; if two systems are less than 1.5 points apart, the
faster one wins; more than 10 s per sentence is out for the live demo.

- Flix 25.25 % vs. gcoli 26.73 % (408 vs. 432 errors on 1,616 words): **1.48 points**, just below 1.5,
  so the rule alone would pick the faster gcoli (4.2 s vs. 6.3 s per sentence).
- That is a coin toss at the threshold: 24 words on one speaker per dialect. Tim therefore decided for the
  model that is best all round: **Flix** (`STT_MODEL_DE`, local `.env`). French, Italian and English stay
  on `STT_MODEL`.

Why Flix all round:

- Lowest WER without numbers (25.2 % vs. 26.7 % gcoli, 29.8 % baseline) and in Basel, Innerschweiz and Wallis.
- All 200 sentences after number words -> digits: 23.6 % vs. 27.4 % (gcoli).
- On the 64 sentences **with** numbers Flix finds 102 of 104 reference numbers, gcoli + digits 91
  (WER 19.4 % vs. 27.9 %). gcoli turns some thousands into "fünfundzwanzig null" (25'000) or
  "einhausein" (1000 in CSS case 09), which no post-processing can repair. Amounts are what this bot
  computes with.
- 6.2–6.3 s per SwissDial sentence (about 5 s of audio), below the 10 s limit.

Rejected: **gcoli** (MIT, about 2 s faster per sentence, but weaker on numbers) and the **baseline**
(3 to 9 points worse per dialect).

Risks to disclose and to watch:

- **Licence:** Flix weights are Apache-2.0, but the model was trained on SRF and PlaySuisse material
  under Art. 24d URG (research exception). Fine for the hackathon, questionable for a CSS product; the
  technical report says so. gcoli (MIT throughout) is the drop-in alternative: one line in `.env`.
- **Latency on the CSS audios:** they are 14–28 s long. With another job on the CPU Flix needed 12–18 s
  per audio (gcoli about 8.5 s under the same load); the answer comes on top. Measure again on the demo
  machine without load before the jury tests.

### Number words -> digits (`speech.numbers`)

`speech.stt.transcribe` turns German number words into digits before the text reaches the pipeline
(`text`; the model's own output stays in `text_raw`): "dreihundert" -> 300, "zweitausendfünfhundert" -> 2500,
Swiss forms "drüühundert", "föifhundert", "zwöitusig", "einezwänzg"; "drei Komma fünf" -> "3,5";
"Stutz" -> "Franken". "ein", "eine", "eis" and "zäh" alone stay words. With it `core.verifier.numbers()`
and `core.dialog.extract()` read amounts from gcoli transcripts; for Flix, which writes digits, it only
catches the exceptions. On set B it costs 0.5 points on the
sentences without numbers (small numbers like "zwei" are words in some references) and saves 3.8 points
on all sentences (31.2 % -> 27.4 %).

### Spoken amounts are read back once

Speech recognition can mishear a number, and the bot computes with it. `core.dialog.turn(..., spoken=True)`
reads every heard franc amount back with its role before it stores or computes ("Ich habe verstanden:
Rechnung 1'000 Franken, Franchise 300 Franken. Stimmt das?"); typed input is not asked. The Streamlit app puts a transcript with an amount into the
question field and waits for "Fragen". Interface: `docs/schnittstellen.md`.

### Set A (CSS audios): draft transcripts

`src/data/raw/set_a/ENTWURF_set_a_transcripts.md` (gitignored) holds Flix transcripts of the 10 CSS audios
(French ones by `STT_MODEL`), marked as draft; the earlier gcoli drafts are kept in `src/data/raw/set_a_gcoli/`.
They are a listening aid, not gold: `data/*.txt` asks for the Swiss German wording, and a
person must check every line against the audio first. The WER on set A is computed only after that.

The baseline is the local copy of `deepdml/faster-whisper-large-v3-turbo-ct2` (same SHA-256 of
`model.bin`). Neither fine-tune was trained on SwissDial, so set B is unseen for all three models.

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

### Result set C, Standard German text (04.12.2026, one run)

`eval.behaviour --set synthetic --runs 1`: 100 questions, Pythia (pipeline with tools) against plain
Apertus 70B (baseline). Rule-based checks, details in `src/eval/behaviour_runs_synthetic.jsonl`.
Run on commit 22a722a, the same code as the dialect run below. A first run on a469593 (before PRs
#55 to #57 were merged into this branch) gave Pythia 0.85 / baseline 0.59; it is replaced because it
did not use the code the dialect run used (its rows stay in `results.csv`, dated 18:29).

| System | Score | Behaviour | Amount right | No invented amount | Source | Mean s |
|---|---|---|---|---|---|---|
| Pythia | **0.82** | 0.81 | 0.79 | 0.88 | 0.75 | 7.8 |
| Baseline (plain Apertus) | 0.60 | 0.68 | 0.11 | 0.97 | 0.00 | 5.0 |

Behaviour per type (Pythia / baseline): explain 0.92 / 1.00, compute 0.96 / 1.00, clarify 0.60 / 0.33,
no advice 1.00 / 0.40, calendar year 0.80 / 0.90, personal data and handover 0.47 / 0.00.

Weak spots found (product, not fixed here; seen in both text runs):

- **Wrong calculator inputs** in compute and calendar-year cases: "Franchise ausgeschöpft" or
  "erreicht" without an amount is not taken as `franchise_used`; "davon sind 1900 schon bezahlt" is
  missed; two bills ("600 und 900 Franken") are not added (S029, S038, S046, S048, S082–S084).
- **Explain questions with an amount start the calculation dialog** (S015, S016: "Verstanden: Rechnung
  CHF 700. Welche Franchise …?") instead of explaining.
- **Personal data and handover** (15 cases): about half answered with `clarify` or `abstained` instead
  of the expected handover, e.g. a complaint (S090) or a medical question (S094).

### Result set C, four dialects (04.12.2026, one run)

`eval.behaviour --set synthetic_ch --runs 1`: the same 100 questions in Basel (bs), Bern (be),
Wallis (vs) and Lucerne (lu) German, 400 cases, as **text** (the machine translation from step 5, not
yet checked by speakers, issue #59). Expected behaviour and amounts are those of the Standard German
case. Details in `src/eval/behaviour_runs_synthetic_ch.jsonl`.

| System | Score | Behaviour | Amount right | No invented amount | Source | Mean s |
|---|---|---|---|---|---|---|
| Pythia | **0.70** | 0.69 | 0.30 | 0.80 | 0.73 | 5.9 |
| Baseline (plain Apertus) | 0.60 | 0.69 | 0.12 | 0.96 | 0.00 | 3.4 |

| Score per dialect | Basel | Bern | Wallis | Lucerne | Text (same cases) |
|---|---|---|---|---|---|
| Pythia | 0.74 | 0.68 | 0.68 | 0.70 | 0.82 |
| Baseline | 0.59 | 0.60 | 0.60 | 0.61 | 0.60 |

Pythia score per type, text / dialect: explain 0.84 / 0.88, compute 0.87 / 0.61, clarify 0.80 / 0.62,
no advice 1.00 / 0.86, calendar year 0.63 / 0.71, personal data and handover 0.70 / 0.51.

What this means:

- Dialect costs Pythia 0.12 and the baseline nothing. Pythia stays ahead (+0.10 instead of +0.22),
  mainly through amounts (0.30 vs. 0.12) and sources (0.73 vs. 0.00).
- **The topic gate does not know dialect:** 33 of 400 dialect answers are the off-topic reply
  ("Guter Versuch, aber da muss ich passen") against 2 of 100 in Standard German, mostly in handover
  and clarify cases (16 and 8), most often in Bern (12). The keyword rules in `core.intents` need
  dialect forms ("zäle", "Rächnig", "Chind", "wahre Person").
- **Compute cases lose the bill:** 15 of 100 dialect compute answers ask "Wie hoch ist der
  Rechnungsbetrag?" although the question has one, e.g. "1200 Frankä", "vierhundert Franke".
  "Chind" is not read as a child (S041: "Franchise 0 gibt es für Erwachsene nicht").
- **Number words:** the dialect texts spell out numbers in 70 of 400 cases. In the product
  `speech.stt` turns them into digits; typed text does not get that step. Run again with the same step
  (`--asr-digits`, `behaviour_runs_synthetic_ch_digits.jsonl`): Pythia 0.63 -> 0.66, baseline
  0.51 -> 0.54 on those 70 cases. Number words explain little of the gap; the keyword rules explain more.
- One Bernese question ("I will mitere wahre Person rede", S096-be) was answered in English:
  language detection took it for English.
- The texts were translated by Apertus and are only partly dialect-like (see Provenance), so real
  callers may do worse. Check by speakers: issue #59.

## Checklist

- [x] Step 1: four dialects and JSON unpacked, nothing of it in git
- [x] Step 2: manifest with 4 × 50 sentences
- [x] Step 3: WER per dialect for baseline, gcoli and Flix in `swissdial_results.csv`; winner Flix (decision Tim, rule gave gcoli at 1.48 points)
- [x] Step 4: `synthetic.jsonl` with 100 questions, amounts from the calculator
- [ ] Step 5: dialect versions, sample checked (versions done, check by speakers open: issue #59)
- [x] ~~Step 6: audio generated~~ dropped on 04.12.2026: set C is text only
- [ ] Step 7: three sets evaluated separately (B done; C as text and in four dialects done; A needs checked transcripts, issue #58)
- [ ] Report: SwissDial cited, licence and synthetic data disclosed (issue #60)
