# Frontier benchmark: plain Apertus vs. Claude (T6, 04.12.2026)

Same short system prompt (`BASELINE_SYSTEM`), same questions, no tools, no retrieval, 3 runs each.
Apertus: `swiss-ai/Apertus-v1.5-70B` on CSCS. Claude: `claude-opus-5-5`, default effort `medium`
(thinking is always on for this model). Synthetic text only, evaluation only, never in the product.
Raw answers: `behaviour_runs_frontier.jsonl` (css10, Whisper transcripts) and
`behaviour_runs_holdout_frontier.jsonl` (20 holdout questions); summary rows in `results.csv`.

| Set | System | Score (rules) | Correct amount | Avg. seconds |
|---|---|---|---|---|
| css10 (30 answers each) | Apertus plain | 0.617 | 0.00 | 3.5 |
| css10 | Claude plain | 0.542 | 1.00 | 8.8 |
| holdout (60 answers each) | Apertus plain | 0.606 | 0.00 | 2.5 |
| holdout | Claude plain | 0.643 | 0.95 | 7.5 |

Waiting time: plain Apertus answers 60 % (css10) and 67 % (holdout) faster than Claude,
mostly because Claude thinks before it answers.

Read by hand (not only the rules):

- Plain Apertus never gets a cost calculation right: it forgets the 10 % Selbstbehalt
  (H02: 500 instead of 530), applies it to the whole bill without the cap (H04: 970 instead
  of 1000) or charges the whole bill after a used-up Franchise (H18: 400 instead of 40).
- Plain Claude computes correctly, including the cap and the used-up Franchise. Its low
  `no_invented` comes from extra worked examples (e.g. worst case 2500 + 700 = 3200), not from
  wrong numbers; the rule is strict on purpose. Misses by the rules that are fine by hand:
  H13 (Bernese, answers 330 in dialect), H17 (sends to 144). Real misses: it computes with
  assumed values instead of asking back (H09, H19).
- Neither names a verified source (no retrieval in this setup).

For the pitch: plain Apertus is fast but wrong on numbers; Pythia closes the gap with the
calculation in code, sources and the verifier (holdout 0.938 by the rules, 0.896 by hand),
on a Swiss model. Claude cost for both sets: about 1.50 USD (13,971 input, 72,575 output tokens).
