---
title: Pythia CSS
emoji: 🩺
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Swiss health insurance questions, built on Apertus
---

# Pythia (Hack Apertus Basel 2026, CSS challenge)

Prototype, not an official CSS offer. Code: https://github.com/Jessinhoo/pythia-hack-apertus-basel

This Space builds the Streamlit app from the public GitHub repo (`Dockerfile`, argument
`PYTHIA_REF`). It runs without the team's laptops, so the jury and the team can open it at any time.

## Setup (once)

1. Space settings › Variables and secrets › New secret: `LLM_API_KEY` (CSCS) and
   `FALLBACK_API_KEY` (Keera). Never put keys into the Dockerfile or the repo.
2. Restart the Space.

## Deploy a new state of main

Set `PYTHIA_REF` in the Dockerfile to the new commit (or keep `main` and use
Settings › Factory rebuild) and push. The build takes about 20 to 30 minutes (Flix is converted
to CTranslate2 during the build).

## Models

- Swiss German speech: `Flix-AI/flix-swissgerman-full` (Apache-2.0, trained on SRF/PlaySuisse
  material under Art. 24d URG), converted to CTranslate2 int8 at build time.
- Other languages: `deepdml/faster-whisper-large-v3-turbo-ct2` (MIT).
- Search: `BAAI/bge-m3` (MIT). Answers: Apertus 70B (CSCS, fallback Keera).

## Limits

Free CPU (2 vCPU): spoken questions take longer than on a laptop. The Space sleeps after a long
time without visitors; the first visit then wakes it (about a minute).
