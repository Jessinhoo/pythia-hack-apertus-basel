# ADR 0007: Handover by case from a rule table, plus an AI notice

- **Date:** 2026-12-04
- **Status:** proposed
- **Sheet task:** T5

## Context

At the workshop on 04.12. CSS asked that the handover depends on the case: medical advice, customer
service, a matching source, the own advisor or a written channel. Until now every handover got one fixed
reply ("Kundencenter, medizinische Beratung rund um die Uhr") without numbers, and medical questions without
the word "Notfall" went to the model, which could start to give medical advice. The Tech-Bauplan also asks
for an AI notice and a handover summary without personal data.

## Decision

- New module `src/core/handover.py` with an ordered rule table (regular expressions, DE/FR/IT):
  emergency, medical, written, contract, advisor, source; `personal_data` is set by the existing PII guard.
  The first matching rule wins; emergency comes first, so chest pain is never answered as a billing question.
- `uebergabe(grund, zusammenfassung, language)` (name from `docs/schnittstellen.md`) returns the reply
  with the contact of the channel and a summary for the person who takes over. The summary is scrubbed
  (PII patterns, long digit runs); for `personal_data` it keeps only the topic.
- Contact data from css.ch (read 04.12.2026): customer service 0844 277 277 (Mo–Fr 8–18), 24h medical advice
  +41 58 277 77 77, contact form, agency finder. css.ch publishes no general e-mail address, so "Info-Mail"
  becomes the contact form. 144 and priminfo.admin.ch are public Swiss services.
- `intents.classify` asks the rule table after the PII guard; the pipeline answers handovers in code,
  without a model call. Output field `handover`, audit log only `handover_reason`.
- AI notice: `dialog.turn` adds `ai_notice` (caller's language) to the first reply of a session.

## Rejected alternatives

- Let Apertus pick the channel with a tool call `uebergabe(...)`: slower, and the cases that must never go
  wrong (emergency, medical advice) would depend on the model. The tool name stays free for later.
- Put the AI notice into every answer text: longer answers for every turn, and it would mix with the
  checked answer text. The frontend shows it once instead.

## Consequences

- New wording for a handover needs a rule and a test in `tests/test_handover.py`; a test guards that none
  of the 10 CSS cases is taken over by the table.
- Rules are keyword-based: unusual wording of a medical question can still reach the model. The holdout
  eval (`eval/holdout.jsonl`, case H17) measures this; do not tune the rules on single holdout answers.
- The frontend has to show `ai_notice` and may use `handover.contact` for a call button (Jessey).
