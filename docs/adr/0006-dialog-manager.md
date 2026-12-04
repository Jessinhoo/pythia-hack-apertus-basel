# ADR 0006: Dialog manager with code-side slots, and an audit log without wording

- **Date:** 2026-12-04
- **Status:** proposed
- **Sheet task:** T3

## Context

`core.pipeline.run` answers one question at a time. Cost questions in the CSS case need several turns:
case 8 ("wie viel muss ich zahlen?") comes without numbers, callers give the bill and the Franchise
one after the other and correct misheard numbers ("nein, 300"). Speech recognition makes numbers the
most fragile part, so the bot must read them back before it calculates.
The Tech-Bauplan also says "kein Audio und kein Transkript speichern", but the audit log kept the
question, the full answer and the tool arguments.

## Decision

- New module `src/core/dialog.py` with `turn(session_id, text) -> dict`: in-memory sessions (dict keyed
  by `session_id`) with slots `franchise`, `costs`, `franchise_used`, `selbstbehalt_used`, `person`, `language`.
- The intent guard (`core.intents`) runs first on every turn; refused, handover and recommendation turns go
  to `pipeline.run` unchanged and never fill slots.
- Numbers are extracted by regular expressions (labelled: "Franchise 500", "Rechnung über 1000", "schon 300
  bezahlt"; unlabelled numbers fill the slot asked last). Exactly one question per turn; the values are read
  back once before the calculation. A corrected number counts as confirmed. The amount comes from the existing
  calculator tool via `tools.registry`, its explanation is the citation and goes through the verifier.
- `pipeline.run` stays the single-turn API for existing callers; non-calculation turns go through it unchanged.
- The audit log is built by `pipeline.audit_record`: ts, run_id, intent, status, language, source ids
  (calculator ids reduced to `calc`), verification passed + failure count, tool names + ok, backend, model, latency.
  No question, answer text, quotes, tool arguments or slots.

## Rejected alternative(s)

- **Apertus extracts the slots (tool loop or JSON extraction):** handles free paraphrases better, but is not
  deterministic, cannot be tested offline (no Keera key yet), and a misread number would go straight into the
  amount. Kept as a later fallback for turns the rules do not understand.
- **Pass the whole conversation history to `pipeline.run`:** less code, but the model would carry and re-derive
  the numbers each turn; confirmation and "one question per turn" could not be guaranteed.
- **Redact only personal data in the log (as before):** keeps more for debugging, but still stores transcripts
  of normal questions, against the Tech-Bauplan rule.

## Consequences

- Sessions are lost on restart and are per process; enough for the demo, not for several app workers.
- The rules miss paraphrases and spoken numbers ("tausend Franken"); measure on the 10 cases and recordings.
- `"Combien dois-je payer ?"` is tagged `no_recommendation` by the rule list on main; the dialog treats cost
  questions as calculations. PR #10 (tuned intent rules) fixes this in `intents.py` itself.
- Debugging a wrong answer needs the session or a reproduction, not the log, because the log has no wording.
