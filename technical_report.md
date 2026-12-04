# Technical report — `project name`, `team name`

A deeper write-up than the README: what you built, how it works, and what the
numbers say.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel
- **Team:** `team name` — `member`, `member`, `member`
- **Demo:** `link to video`

## 1. Summary

The problem, your approach, and the headline result in one paragraph.

## 2. Architecture

Components, data flow, and where each one runs. Put diagrams in `docs/` and
reference them here.

### Target architecture (mandatory)

State which of the three architectures your project is deployable in, and how
it meets that constraint:

- **a) On-premise** — on the organisation's own infrastructure, under its own administration.
- **b) Air-gapped** — with no external network connection at runtime.
- **c) Sovereign Swiss cloud** — on a cloud platform operated in Switzerland, under Swiss jurisdiction, with Swiss data residency.

List any external dependencies, and separate build time from runtime.

## 3. Use of Apertus

- **Model:** `e.g. swiss-ai/Apertus-v1.5-8B`
- **How it is used:** inference | fine-tuning | evaluation | red-teaming | agents / tool use
- **Where it runs:** `local weights, hosted endpoint, ...`

Prompts, adapters, quantisation, serving stack — whatever a reader needs to
rebuild your setup.

## 4. Data

What you used, where it came from, and its licence. Flag anything personal or
non-redistributable, and keep it out of the repository (see `.gitignore`).
If data comes from human subjects or contains personal information, describe
how consent was obtained.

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

## 5. Limitations

Where it breaks, what you did not test, and known failure modes.

## 6. Reproducibility

What a judge needs to get your numbers back: hardware, runtime, seeds, and the
exact commit.


## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References
