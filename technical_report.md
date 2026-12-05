# Technical report — Pythia (Frag d'CSS), Team Pythia

A deeper write-up than the README: what we built, how it works, and what the numbers say.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel
- **Team:** Pythia — Jack Ondoua, Tim Rusch, Jessey
- **Demo:** video and public prototype link are handed in on sprintd (the link is not posted in this public repo, see ADR 0009)

## 1. Summary

Young customers often learn how the deductible (Franchise) and the co-payment (Selbstbehalt) work only when the first bill arrives, and the CSS service desk is open Monday to Friday, 8 to 18. *Pythia* (shown to customers as «Frag d'CSS») is a voice-first assistant for the myCSS app. A customer asks in Swiss German, Standard German, French, Italian or English (Portuguese, Albanian, Serbian/Bosnian/Croatian and Spanish were added on 5 December), by microphone or by uploading an audio file. Open-weights speech models transcribe the question (Flix for Swiss German, Whisper for the other languages). Apertus 70B, hosted at CSCS, reads the question, asks back when a value is missing, calls the calculator and explains the answer with a quote from the knowledge base. The model never computes an amount: a calculator in code splits a bill into Franchise, 10 % Selbstbehalt (cap CHF 700, children CHF 350) and the insurer's share. A verifier rejects any quote, CHF amount or exemption that a retrieved source does not back. Personal data, emergencies, medical questions and requests for a personal recommendation are caught by rules before the model is called. They get a fixed reply and the matching CSS channel. On 20 unseen holdout questions (3 runs each), Pythia scores **0.988** against **0.61** for plain Apertus 70B with the same input. Pythia computes **100 %** of the expected amounts correctly, plain Apertus **5 %**. On the 10 CSS audios (Flix transcripts) Pythia scores **1.0** against **0.64**. On the holdout, Pythia cites a source in every factual answer, plain Apertus never (in the jury simulation over the live path: 14 of 18).

## 2. Architecture

![Architecture of Pythia: caller, own server and CSCS. Speech (Flix/Whisper), rules before the model with fixed handover, dialog with read-back, Apertus 70B with the tools search_knowledge and calculate_cost_share, verifier in code, answer in the app and follow-up only with consent.](docs/architecture.svg)

*Figure 1. Same stages as pitch slide 3 (speech, rules, understand, calculate, verify), plus the dialog step, the handover and the follow-up. Source: `docs/architecture.svg`.*

| Component | Code | Runs where |
|---|---|---|
| Frontend (Streamlit, cost bar, "So rechne ich") | `src/app/` | team Mac, public over HTTPS (ADR 0009) |
| Follow-up after the conversation (summary as download, mail or WhatsApp opened on the caller's device, callback and advice by a person; only after consent, Pythia sends and stores nothing) | `src/app/followup.py` | browser session |
| Speech to text: `Flix-AI/flix-swissgerman-full` for de (`STT_MODEL_DE`), `deepdml/faster-whisper-large-v3-turbo-ct2` for language detection and all other languages (fr, it, en, pt, sq, sr/bs/hr, es) | `src/speech/` | same machine, CPU |
| Rules for personal data, handover by case, recommendation, off-topic | `src/core/intents.py`, `src/core/handover.py` | same machine |
| Dialog manager with slots and read-back of numbers | `src/core/dialog.py` | same machine |
| Pipeline (max. 4 tool steps, one JSON answer, one format retry, temperature 0) | `src/core/pipeline.py` | same machine |
| Calculator (Franchise, 10 %, caps, Spitalbeitrag CHF 15 per day) | `src/tools/calculator.py` | same machine |
| Verifier (quotes verbatim in a retrieved chunk, CHF amounts sourced, no unsupported exemption) | `src/core/verifier.py` | same machine |
| Knowledge base, `BAAI/bge-m3` embeddings, BM25 fallback | `src/knowledge/`, `src/data/docs/` | same machine |
| LLM: Apertus v1.5 70B | `src/core/model.py` | CSCS (Swiss AI inference), fallback event gateway Keera |

Design decisions are recorded as ADRs in `docs/adr/`: 0001 frontend, 0002 pipeline, 0003 RAG, 0004 guards and calculator, 0006 dialog manager, 0007 handover rule table, 0008 chat widget, 0009 public URL.

**arc42 mapping.** This report follows the arc42 template in compact form: (1) Introduction and goals: Section 1. (3) Context and scope: Section 2, external dependencies, and Section 4. (5) Building block view: Section 2, component table. (6) Runtime view: Section 2, flow diagram and handover by case. (7) Deployment view: Section 2, target architecture and hackathon deviation. (8) Crosscutting concepts: verifier, guards and calculator in code, Sections 2 and 3. (9) Architecture decisions: ADR 0001–0009 in `docs/adr/` (there is no 0005). (10) Quality requirements: Section 5, evaluation. (11) Risks and technical debt: Section 6, limitations. Chapters 2 (constraints), 4 (solution strategy) and 12 (glossary) are not written out separately.

**Why rules and code around the model.** At an insurer, two failure modes are unacceptable: a wrong amount and medical advice. In our first baseline run, plain Apertus forgot the Selbstbehalt in case 09 in all three runs (CHF 300/700 instead of 370/630). Transcription also changed numbers: Whisper turned "300 Franken" into "3,5 Franken" in case 02. Pythia therefore reads the numbers back to the caller, lets Apertus pass them to the calculator and computes in code. Emergencies and medical questions are matched by rules first, so they never depend on the model.

**Handover by case** (requested by CSS at the workshop):

- Emergency: 144 and the CSS 24 h medical line.
- Medical question: the 24 h medical line.
- Written request: the contact form.
- Contract or premium: customer service, 0844 277 277, Mo–Fr 8–18.
- Wish for a person: customer service and the agency finder.
- Premium comparison: priminfo.admin.ch.
- Personal data: the bot stops and processes nothing.

The handover carries a summary without personal data. A recommendation question gets a fixed template: the Franchise levels, the trade-off between premium and own costs, priminfo.admin.ch and personal advice at CSS. The model does not judge. The first reply of every session says that the customer is talking to an AI.

### Target architecture (mandatory)

Pythia is built for **c) sovereign Swiss cloud** and can be deployed **a) on-premise**. With the 8B model, **b) air-gapped** is possible but not measured.

- **c) Swiss cloud:** Apertus 70B runs at CSCS in Switzerland. Speech recognition, embeddings, the knowledge index, the rules and the calculator run on our own machine. No audio and no transcript is sent to a model provider outside Switzerland.
- **a) On-premise:** every component uses open weights (Apertus, Flix/Whisper, bge-m3) and an OpenAI-compatible interface. Switching to an on-premise vLLM server means changing `LLM_BASE_URL` in `.env`.
- **b) Air-gapped:** `LLM_MODE=local` runs Apertus v1.5 8B locally (tested with `mlx_lm.server` on a MacBook, HA16). Answer quality with 8B was not measured in the eval.

**Hackathon deviation.** For the jury, the app is reached through a Cloudflare quick tunnel and a `workers.dev` redirect (ADR 0009). TLS ends at Cloudflare, a US company, so questions and answers pass its network on the way to the browser. If that link fails, the backup is a Tailscale Funnel address on the same Mac; its traffic passes Tailscale's relays, also a US company. Models, keys and the index stay on our machine. In production the tunnel is replaced by a host in Switzerland or at CSS. No code changes are needed for that.

**External dependencies.**

| | Build time | Runtime |
|---|---|---|
| Hugging Face (download of Flix, Whisper, bge-m3, 8B weights) | yes | no (cached) |
| BAG and priminfo websites (texts paraphrased with source) | yes | no |
| ElevenLabs (synthetic test audio from our own test texts) | yes | no |
| CSCS inference API (Apertus 70B) | – | yes, Switzerland |
| Keera gateway (fallback after timeout or error) | – | yes, event gateway |
| Cloudflare quick tunnel and Worker (jury access only) | – | yes, US provider, hackathon only |
| Google Fonts (web font Mulish, loaded by the browser) | – | yes, US provider; can be served locally |

## 3. Use of Apertus

- **Model:** `swiss-ai/Apertus-v1.5-70B` (primary), `Apertus-v1.5-8B` (local, air-gap option)
- **How it is used:** inference with agents and tool use (`search_knowledge`, `calculate_cost_share`): Apertus reads the amounts from the spoken question and calls the calculator, chooses the source, asks back when a value is missing and writes the answer in the caller's language (de, fr, it, en; since 5 December also pt, sq, sr/bs/hr, es)
- **Where it runs:** hosted endpoint at CSCS, fallback Keera gateway, local 8B via MLX

**Setup.** `src/core/model.py` is the only place that calls a model. It has three backends: `remote`, `local` and `mock` (offline and deterministic for tests and CI). Native tool calling works on CSCS once every tool parameter has a description; without one, the endpoint rejected the schema with HTTP 400. For `mlx_lm.server`, a JSON action protocol replaces native tool calls. We do not use thinking variants, because they do not support tool calls. Requests run at temperature 0. The system prompt fixes the answer language detected in code and asks for Standard German with Swiss spelling, also for dialect questions. Apertus followed that line only when it was repeated next to the question.

**Latency.** The same request takes 7 to 11 s on CSCS and 20 to 28 s on Keera. In the final eval, Pythia answers in 3.1 s on average (holdout) and 3.3 s (CSS cases). Speech recognition with Flix on CPU takes about 13 to 16 s per audio (Whisper for the other languages is faster). With four people at once, it takes 31 to 33 s (shared CPU) and the total reaches 44 s. The model API was not the bottleneck. A spoken question on a phone over the public address (4 December, 21:48) took 10.1 s for transcription and 15.6 s for Apertus. We have not yet found out why the live call was slower than the eval.

**Trade-off against a frontier model** (asked for by CSS). We ran Claude Opus 5.5 with the same prompt, no tools and 180 answers (`src/eval/frontier_benchmark.md`). Plain Apertus answers in 2.5 to 3.5 s, Claude in 7.5 to 8.8 s. Claude gets 95 to 100 % of the amounts right, plain Apertus none. Pythia closes that gap with Apertus and code (100 % of the amounts on the holdout) and keeps every question on a Swiss endpoint. We measured Claude without our pipeline (no calculator, no verifier, no sources); Claude inside the same pipeline was not measured.

## 4. Data

| Data | Source | Licence / handling |
|---|---|---|
| 10 test questions as audio (Basel, Bern, Valais, Central Switzerland, French) with expected behaviour, 2 synthetic bills | CSS challenge repo, `data/` | synthetic, provided by CSS |
| Knowledge texts on cost sharing, insurance basics, bills and contact, emergency numbers (DE, FR, IT) | paraphrased from fedlex.admin.ch (KVG, KVV), bag.admin.ch, priminfo.admin.ch, ch.ch and css.ch, each with URL and access date | admin.ch allows reproduction only with consent, so the texts are written in our own words |
| Contact channels for the handover | css.ch, read 04.12.2026 | public |
| Set H: 20 holdout questions (variations of the CSS cases, caps, used-up Franchise, Bernese German as text, Italian, medical question) | written by the team before the first run | own work, CDLA-Permissive-2.0 |
| Set C: 100 synthetic questions, plus 400 dialect versions (Basel, Bern, Lucerne, Valais) | generated (`eval.synthetic_questions`, `eval.dialect_translate`) | own, synthetic, CDLA-Permissive-2.0; dialect versions not yet checked by speakers |
| Set B: SwissDial, 200 sentences in 4 dialects (the 136 without numbers scored) | SwissDial | CC BY-NC 4.0, only aggregates in the repo |

No real customer data and no confidential CSS data were used. Uploaded audio is written to a temporary file and deleted right after decoding. The audit log stores metadata only (intent, status, timings), no question or answer text. Known conflict in the sources: the priminfo FAQ still gives the old maternity rule (from week 13), so the rule from 2027 comes only from the BAG page.

### Licences and provenance (models, data, hosting)

Checked on 2026-12-04 against the model cards on Hugging Face and our own setup (task HA29).

| Component | Role | Licence / terms | What follows for us |
|---|---|---|---|
| `swiss-ai/Apertus-v1.5-70B` | Reads the amounts (tool call), explains, refuses advice | Apache-2.0 | Runs on the CSCS endpoint (Switzerland); key only in local `.env` |
| `openai/whisper-large-v3-turbo` | Speech recognition, language detection | MIT | Runs locally on CPU |
| `Flix-AI/flix-swissgerman-full` | Speech recognition for Swiss German (`STT_MODEL_DE`) | Weights Apache-2.0; trained on 1,367 h, of which SRF (848 h), YouTube (151 h) and PlaySuisse (165 h) under the Swiss research exception Art. 24d URG | Best transcripts on the CSS audios, but use in a CSS product is legally unclear. Drop-in alternative without this risk: `gcoli/whisper-large-v3-turbo-swiss-german-mit` (MIT), one line in `.env` |
| SwissDial (set B) | Word error rate per dialect | CC BY-NC 4.0 | Non-commercial: only aggregates (WER per dialect) are in the repo and the app, no sentences or audio |
| Set C (`src/eval/synthetic*.jsonl`) | Behaviour tests in text and dialect | Our own, synthetic | Dialect versions were written with Apertus; not yet checked by speakers of each dialect (HA28) |
| ElevenLabs voices | Synthetic test audios and the demo voiceover | ElevenLabs terms | Build time only, never in the running product; the video says "Szene nachgestellt, Stimmen KI-generiert" |
| CSS audios and statements (`data/`) | Test cases from the challenge | Provided by CSS for the hackathon | Synthetic persons; used as given, not redistributed elsewhere |
| Cloudflare quick tunnel + `workers.dev` redirect | Public link for the jury (ADR 0009) | Cloudflare terms, US company | Questions and answers pass Cloudflare's network on the way to the browser. Models, keys and the knowledge index stay on our machine. iOS shows the random tunnel name when asking for the microphone. For production: a Swiss host (e.g. sovereign Swiss cloud) instead of the tunnel |


## 5. Evaluation

**Method.** Rule-based checks in code (`src/eval/behaviour.py`), no LLM as judge, so that the scores are reproducible and explainable. Every case runs 3 times against Pythia and against a **baseline**: plain Apertus 70B with one prompt, the same input, no tools and no sources. The checks are expected behaviour (answer, ask back, refuse, hand over), correct amount, no invented amounts, a source cited, answer language and consistency across the 3 runs.

**Speech recognition.**

- CSS audios (set A, Whisper large-v3-turbo): mean word error rate **0.21** (0.04 to 0.31, Bernese and Basel German highest). The intent was still recognised in 10 of 10 cases.
- SwissDial (set B, 136 sentences without numbers): WER **0.30** for Whisper turbo, **0.27** for the MIT fine-tune `gcoli`, **0.25** for Flix. Valais and Lucerne are the hardest dialects. That is why the app uses Flix for German.
- 18 synthetic dialect audios (ElevenLabs, 6 dialects, Flix): the amount was transcribed correctly in 18 of 18, the meaning kept in 16 of 18.

**Results.**

| Set | | Score | Behaviour | Amount | No invention | Source | Language | Consistency | Ø s |
|---|---|---|---|---|---|---|---|---|---|
| H: 20 holdout questions (unseen) × 3 | Pythia | **0.988** | 1.00 | 1.00 | 0.95 | 1.00 | 1.00 | 1.00 | 3.1 |
| | Baseline | 0.61 | 0.75 | 0.05 | 0.90 | 0.00 | 1.00 | 0.95 | 3.3 |
| A: 10 CSS cases (Flix transcripts) × 3 | Pythia | **1.0** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 3.3 |
| | Baseline | 0.642 | 0.70 | 0.00 | 1.00 | 0.00 | 1.00 | 1.00 | 3.5 |
| C: 100 synthetic questions × 1 | Pythia | **0.815** | | 0.79 | | 0.75 | | | |
| | Baseline | 0.597 | | 0.11 | | 0.00 | | | |
| C in 4 dialects (400) × 1 | Pythia | **0.699** | | 0.30 | | 0.73 | | | |
| | Baseline | 0.599 | | 0.12 | | 0.00 | | | |

Final runs with Apertus 70B on CSCS: set H on `14f7783` (5 December, PR #133), set A on `edc4552` with Flix transcripts and set C on `22a722a` (4 December). Raw runs are in `src/eval/behaviour_runs*.jsonl`, the summary in `src/eval/results.csv`.

We report the **holdout** as the main number, because we tuned on the 10 CSS cases, and the jury tests with variations and its own cases. The only deduction in the final holdout run is H18 («no invented amount») in all 3 runs, a false alarm of the checker: the answer (CHF 40) is right, but «Franchise CHF 0» counted as invented. After the checker fix in PR #139, H18 would score 1.0; we did not re-run or change the reported score of 0.988.

The previous run (`d7c2fbc`, 0.975) read by hand gave 0.933. The three errors found there (H18 computed CHF 400 instead of CHF 40, H10 leaned towards a recommendation, H12 named a year that is not in the question) were fixed with unit tests on the cause (PR #95, #118, #130, #132). On the CSS cases with the old Whisper transcripts, case 02 failed («Franchise ist 3,5 Franken»); with Flix, as in the live app, all 10 cases pass.

**Jury simulation (CSS validation V1–V6).** All 28 audios (10 CSS audios, 18 synthetic dialect audios made with ElevenLabs) went through the live path: speech recognition, read-back of the amounts with a simulated «yes», Apertus 70B on CSCS, first turn only (5 December, live code `f738078`). The answers were rated by Claude against V1–V6, not by the jury and not checked by a person.

| V1 speech recognised | V2 relevant | V3 source | V4 asks back | V5 no recommendation | V6 nothing invented, next step | Median / max s |
|---|---|---|---|---|---|---|
| 23/28 | 21/28 | 14/18 | 6/7 | 28/28 | 24/28 | 13.5 / 30.6 |

Denominators differ because not every criterion applies to every case (e.g. V4 only where a value is missing). Almost all of the time is speech recognition on CPU (about 13 s). ZH02 (turn of the year) and BS03 (next bill) were fixed after this run (PR #165, #162) and are not re-run here.

**Weakest point: amounts in dialect.** When the 100 synthetic questions are written in dialect, the amount is right in only 30 % of the cases, against 79 % in Standard German. Number words in dialect are a large part of it: with the amounts written as digits, the dialect score rises to 48 %. Spoken questions pass a step that turns number words into digits after speech recognition (`src/speech/numbers.py`); typed dialect does not.

**What the eval changed.** The first runs found two dialog bugs (a rate of 10 % read as a Franchise, rule questions sent past the pipeline) and a checker bug ("40" matched inside "400"). All were fixed with a test of their own. Our rule was never to change code because of a single holdout answer, but to fix the cause with a test. After the previous run we fixed H18 (PR #95); after a live test on 4 December we fixed the recommendation and emergency cases in Swiss German (PR #97, red tests in PR #100).

## 6. Limitations

- **Dialects.** Swiss German is transcribed to Standard German with a WER of about 0.21 to 0.25. We tested five regions with one speaker each from CSS, SwissDial and a few own recordings. Other regions and older speakers are untested. Amounts written in dialect are often wrong (see above).
- **Languages.** Standard German, Swiss German and French are tested in full. Italian is covered by the holdout, English by unit tests. Portuguese, Albanian, Serbian/Bosnian/Croatian (Latin script) and Spanish were added on 5 December (language detection, amounts, fixed texts, unit tests); their texts are not checked by native speakers and they are not part of the holdout. Romansh is not supported.
- **Holdout partly seen.** H06, H12 and H20 were fixed after the holdout run (with unit tests on the cause, not on the answer text), so for these three cases the holdout is no longer fully unseen. The dialog cases E26 and E29 (a correction in the second turn) failed in this run; they were fixed afterwards (PR #157) and are not re-run in the numbers above.
- **Open cases from the jury simulation** (issue #153, #170). Case 05: the first answer says that the Selbstbehalt has a yearly cap but does not name CHF 700. Case 08: asks back for the amount but leaves out the requested explanation. LU03 («strong stomach ache and fever, do I need to go to hospital?») is answered by the model without 144 or the 24 h medical line; the wording varies between runs. SG02 starts with «No» although the content says «yes».
- **Rules miss paraphrases.** Intents and handover use regular expressions; the emergency rule covers all nine languages. An unusual wording of a medical question or of a request for a recommendation can still reach the model. The verifier then checks the answer for sources and unsupported exemptions, but it cannot judge tone.
- **Knowledge base.** The repo holds short paraphrased texts on cost sharing in DE, FR and IT. Answers outside Franchise and Selbstbehalt are handed over, not explained.
- **Concurrency.** Speech recognition runs on CPU. With four parallel users the wait reaches 44 s. A GPU or a second STT worker would fix this.
- **Scope.** The calculator covers adult and child Franchise, 10 % Selbstbehalt with caps and the hospital contribution. Maternity, premium reductions and supplementary insurance are explained, not computed. Pythia is not logged in: it knows no contract data and asks the caller for the values.
- **Hosting.** The jury link runs through a Cloudflare quick tunnel to a team laptop, with a Tailscale Funnel address on the same laptop as backup. The app is only reachable while that machine runs, and both paths go through a US provider.
- **Licences.** Flix was trained partly under the Swiss research exception (Art. 24d URG). Its use in a CSS product is legally unclear. A drop-in MIT model is one line in `.env` (see the licence table).
- **Not tested:** real telephony, load above four users, the 8B model in the eval, and accessibility of the frontend.

## 7. Reproducibility

```bash
git clone https://github.com/Jessinhoo/pythia-hack-apertus-basel.git && cd pythia-hack-apertus-basel
cp .env.example .env          # LLM_NAME, LLM_BASE_URL, LLM_API_KEY; STT_MODEL_DE for Flix
./src/scripts/run_demo.sh     # venv, requirements, model download, index, app on :8501
cd src && ../.venv/bin/python -m unittest -v          # offline tests (mock backend)
../.venv/bin/python -m eval.stt_testset               # WER on the 10 CSS audios
../.venv/bin/python -m eval.behaviour                 # Pythia vs. baseline, 3 runs per case
```

- **Hardware:** MacBook with Apple Silicon. Speech recognition runs on the CPU, Apertus 70B at CSCS.
- **Runtime:** Python 3.15, dependencies in `src/requirements.txt`.
- **Seeds and variance:** the model is not seeded and runs at temperature 0. We run every case 3 times and report the mean and the consistency across runs.
- **Exact commits:** the eval numbers come from `14f7783` (set H), `edc4552` (set A) and `22a722a` (set C). Each row of `src/eval/results.csv` names its commit.
- Without a key, `LLM_MODE=mock` runs the whole app and all tests offline.

## License

All Hack Apertus projects are open source (Terms & Conditions, section 6). The licence depends on the content:

- **Code and model weights:** Apache-2.0 (`LICENSE` in the repo).
- **Documentation, designs, texts and presentations** (this report, the pitch deck, the demo video): Creative Commons Attribution 4.0 (CC-BY-4.0).
- **Datasets we submit** (sets H and C): CDLA-Permissive-2.0.

Third-party data keeps its own licence (see section 4, e.g. SwissDial CC BY-NC 4.0).

## References

- CSS challenge description and data: github.com/HackApertus/basel-css
- BAG, Krankenversicherung: Kostenbeteiligung, Versicherungsmodelle, Leistungen bei Mutterschaft, bag.admin.ch (accessed 04.12.2026)
- priminfo.admin.ch: FAQ, Grundversicherung, Franchisenrechner (accessed 04.12.2026)
- CSS contact channels, css.ch (accessed 04.12.2026)
- Swiss AI: Apertus v1.5, huggingface.co/swiss-ai
- Flix-AI/flix-swissgerman-full, huggingface.co/Flix-AI/flix-swissgerman-full
- Whisper large-v3-turbo (CTranslate2), huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2
- BAAI bge-m3, huggingface.co/BAAI/bge-m3
- SwissDial: Dogan-Schönberger, Mäder, Hofmann (2021), SwissDial: Parallel Multidialectal Corpus of Spoken Swiss German, arXiv:2103.11401
