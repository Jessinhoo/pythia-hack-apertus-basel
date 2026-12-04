# ADR 0004: CSS voicebot – template layout, guards and calculator in code

- **Date:** 2026-12-04
- **Status:** proposed
- **Sheet task:** HA07 (core), case CSS Basel

## Context

Case Basel: voicebot for CSS customers that explains Swiss basic health insurance with sources,
asks back when information is missing, gives no personal recommendation, hands over to a person
and refuses personal data (expected behaviours in `data/data_description.md`). The submission must
follow the template HackApertus/basel-css: code in `src/`, env names `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY`.

## Decision

- Move the existing code into `src/` and add the template files at the root, instead of a second repo.
- Personal data, handover and recommendation requests are detected by rules in `src/core/intents.py`
  before the model is called; personal data and handover get a fixed reply without a model call.
- Amounts are computed by the tool `calculate_cost_share` (Franchise + 10 % Selbstbehalt, cap 700/350,
  rounded to 5 Rappen). The model only extracts inputs; the verifier rejects CHF amounts that are not in a cited source.
- New statuses `clarify`, `refused`, `handover`; new field `intent`.

## Rejected alternative(s)

- **New repo from "Use this template":** clean, but loses the history, PRs and the team's links; same layout reached by moving files.
- **Model decides and calculates itself:** not deterministic; V5/V6 (no recommendation, no invented facts) could not be guaranteed or tested.
- **LLM classifier for intents:** better recall on free speech, but slower and untestable offline; can be added behind the rules later.

## Consequences

- Teammates must pull and use `src/` paths (`./src/scripts/run_demo.sh`); `.venv` and `.env` stay at the root.
- The rule lists in `intents.py` will miss paraphrases; measure on the 10 cases plus own recordings.
- `src/data/docs/kvg_*.md` are placeholder summaries, to be replaced or checked against BAG/CSS sources.
