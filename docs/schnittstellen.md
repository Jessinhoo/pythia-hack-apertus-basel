# Interfaces

The four interfaces from the "Tech-Bauplan" tab. **Content is decided by Tim.**
Change an interface only via issue + PR, and note the decision in `docs/adr/`.
First version: HA07 (ADR 0002). Field names may be extended once the case is known (04.12.), not renamed.

---

## 1. Request

How a request enters the system (frontend -> core).

- **Owner:** Tim
- **Call:** `core.pipeline.run(question: str, *, small: bool = False) -> dict`
- **Required fields:** `question` (non-empty string, any language)
- **Optional:** `small=True` uses the 8B model (`LLM_NAME_SMALL`)
- **Example:** `run("Wie hoch ist der Selbstbehalt bei Diebstahl?")`

---

## 2. Standard output

What the pipeline returns for every request (core -> frontend / eval / audit log).

- **Owner:** Tim
- **Format:**

```json
{
  "status": "answered | abstained | clarify | needs_review | refused | handover | error",
  "intent": "answer | calculate | no_recommendation | handover | pii_refusal",
  "answer": "text in the user's language",
  "citations": [{"source": "sample_de.md#2", "quote": "verbatim text", "location": "Selbstbehalt"}],
  "language": "de",
  "verification": {"passed": true, "checked": 1, "failures": []},
  "meta": {"run_id": "…", "backend": "remote | local | mock", "model": "…",
           "tool_mode": "native | json", "steps": [{"step": 0, "tool": "search_knowledge", "arguments": "…", "ok": true}],
           "latency_ms": 1234}
}
```

- **Required fields:** all top-level fields are always present.
- **Status meaning:**
  - `answered`: model answered and the verifier confirmed every quote.
  - `abstained`: sources did not contain the answer; nothing is claimed.
  - `needs_review`: model answered, but at least one citation failed the verifier. Show it only flagged, for a human to check.
  - `clarify`: information is missing (e.g. the Franchise); `answer` holds ONE short question back. (CSS, 04.12.)
  - `refused`: personal data in the question; fixed reply, no model call, question redacted in the audit log. (CSS, 04.12.)
  - `handover`: the caller wants a person (or complaint, cancellation, emergency); fixed reply to the customer center. (CSS, 04.12.)
  - `error`: no valid answer (backend down, invalid JSON after one retry, step limit). `answer` holds the reason.
- **Frontend rule:** only `answered` may be shown as a confirmed answer.

---

## 3. Knowledge query

How core queries `knowledge/` (RAG).

- **Owner:** Jessey (HA08); placeholder BM25 by Tim (HA07)
- **Call:** `knowledge.store.search(query: str, k: int = 3) -> list[dict]`
- **Output (incl. sources):** `[{"id": "<file>#<n>", "text": "<chunk>", "location": "<heading/page>", "score": 3.21}]`, best first
- **Contract:** `id` is stable within a run; `text` is the exact chunk text (the verifier checks quotes against it). HA08 may replace the implementation (embeddings, hybrid), not the format.
- **Example:** `search("Selbstbehalt Diebstahl", 2)` -> first hit `sample_de.md#2`, location `Selbstbehalt`

---

## 4. Tool calls

How the model calls tools in `tools/` (via `core/model.py`, `tools=` argument).

- **Owner:** Tim
- **Tool definition format:** `tools.registry.Tool(name, description, parameters=<JSON Schema>, fn)`; `registry.specs()` gives OpenAI-style specs.
- **Two modes** (`LLM_TOOL_MODE`):
  - `native`: OpenAI `tool_calls`; results go back as `{"role": "tool", "tool_call_id": …}`.
  - `json`: for endpoints without tool calling. The model replies `{"action": "tool", "name": "…", "arguments": {…}}`; the result goes back as a user message `TOOL_RESULT {…}`.
- **Call / result format:** `registry.execute(name, arguments) -> {"ok": true, "result": …}` or `{"ok": false, "error": "…"}`
- **Error handling:** tools never raise; errors go back to the model as `ok: false` so it can retry or abstain. At most 4 tool steps per request.
- **Example:** `execute("search_knowledge", {"query": "Franchise vol", "k": 2})`
- **Calculator (CSS, 04.12.):** `calculate_cost_share(costs, franchise, franchise_used=0, selbstbehalt_used=0, person="adult"|"child")` returns parts, totals and an `explanation` with an `id` (`calc#…`). The explanation is citable like a chunk; the verifier checks every CHF amount in an answer against the cited sources.
