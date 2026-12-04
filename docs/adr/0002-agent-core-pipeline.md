# ADR 0002: Agent core as a fixed pipeline with a code verifier

- **Date:** 2026-12-03
- **Status:** proposed
- **Sheet task:** HA07

## Context

The case is announced on 04.12. We need a core that works for any of the likely
challenges (document Q&A, extraction, classification) and matches what the jury
scores: purposeful use of AI, technical rigour, sovereign deployability and
implementation feasibility. Earlier winners (Zurich, online hack) let the model
decide narrowly and let code check the result, measured against a baseline, and
ran without a key via mock or a local model.

## Decision

- A fixed pipeline (`core/pipeline.py`): the model may call tools for at most 4
  steps, then must return one JSON object in the standard output schema.
- A code verifier (`core/verifier.py`) has the last word: every quote must appear
  verbatim in a chunk that a tool returned in this run, otherwise
  `needs_review`. No source -> `abstained`.
- One model adapter (`core/model.py`) with three backends: `remote` (CSCS/Keera),
  `local` (LM Studio/vLLM, 8B) and `mock` (offline, deterministic).
- Two tool modes: native tool calling, and a JSON action protocol as fallback,
  because tool calling on the event endpoint is not yet tested (HA15).
- Every run is appended to a local audit log (`logs/`, gitignored). Since T3 (ADR 0006) it holds metadata only, no question or answer text.
- No new dependencies (stdlib + requests + python-dotenv); tests use `unittest`.

## Rejected alternative(s)

- **Free agent loop / agent framework (LangChain, LangGraph, smolagents):**
  more moving parts, harder to test and to explain in 5 minutes; a new
  dependency on Python 3.15 is a risk one day before the event.
- **Model checks itself (LLM-as-judge) instead of code:** not deterministic and
  weaker evidence for "trust the result"; can be added later as a second check.
- **Pydantic for the schema:** cleaner, but an extra compiled dependency; the
  schema is small enough for dataclasses with explicit validation.

## Consequences

- Swapping the case-specific parts means: new tools in `tools/registry.py`,
  documents in `knowledge/docs/` (or HA08's store), and extra fields in the
  output schema. The loop, verifier and adapter stay.
- The BM25 search is a placeholder until HA08.
- The mock is a stand-in, not a model: it quotes the first sentence of the best
  hit and can be factually wrong. It proves the plumbing, not answer quality.
