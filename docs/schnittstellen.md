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
- **Multi-turn (T3, 04.12.):** `core.dialog.turn(session_id: str | None, text: str, *, small: bool = False) -> dict`.
  Same standard output (section 2) plus `session_id` (new id if `None` or unknown), `slots` and `needs_confirmation`.
  Sessions are in memory only (dict keyed by `session_id`); `core.dialog.reset(session_id)` drops one.
  - **Slots:** `franchise`, `costs` (bill amount), `franchise_used`, `selbstbehalt_used`, `person` (`adult` | `child`), `language`; `null` = unknown.
    Required for a calculation: `costs`, then `franchise`. Defaults: `franchise_used` 0, `selbstbehalt_used` 0, `person` adult (stated in the read-back).
  - **Flow:** intent guard first (personal data, handover, recommendation -> `pipeline.run`, slots untouched) ->
    cost question: numbers extracted by code, ONE question per turn for a missing slot (`status: clarify`) ->
    read-back once ("Ich habe verstanden: … – stimmt das?", `needs_confirmation: true`) ->
    "ja" or a corrected number ("nein, 300") -> calculator -> `answered` with the calculator explanation as citation.
    Any other turn -> `pipeline.run` unchanged; slots are kept.
  - **Spoken input (JE2, 04.12.):** `turn(..., spoken=True)` when `text` is a transcript from `speech.stt`.
    If the turn would store or compute franc amounts, they are read back first, nothing is stored yet
    with their role ("Ich habe verstanden: Rechnung 1'000 Franken, Franchise 300 Franken. Stimmt das?"; a bare
    number gets the role of the slot just asked for), `status: clarify`, `needs_confirmation: true`, no steps).
    "ja" -> the heard text is processed and computed without the second read-back; "nein, 400" -> replaces the
    one heard amount (only if exactly one was heard); "nein" alone -> asks to repeat the question; any other
    turn drops the heard text. Typed input (`spoken=False`, default) is never asked about amounts.
    Single-turn frontends use `core.dialog.amount_question(text) -> str | None` (same check, no session):
    the Streamlit app puts the transcript into the question field and shows this question instead of answering.
  - **CLI:** `python -m app.demo --chat`

---

## 2. Standard output

What the pipeline returns for every request (core -> frontend / eval / audit log).

- **Owner:** Tim
- **Format:**

```json
{
  "status": "answered | abstained | clarify | needs_review | refused | handover | error",
  "intent": "answer | calculate | no_recommendation | handover | pii_refusal | off_topic",
  "answer": "text in the user's language",
  "citations": [{"source": "sample_de.md#2", "quote": "verbatim text", "location": "Selbstbehalt"}],
  "language": "de",
  "verification": {"passed": true, "checked": 1, "failures": []},
  "meta": {"run_id": "…", "backend": "remote | local | mock", "model": "…", "answer_source": "model | code",
           "tool_mode": "native | json", "steps": [{"step": 0, "tool": "search_knowledge", "arguments": "…", "ok": true}],
           "latency_ms": 1234}
}
```

- **Required fields:** all top-level fields are always present.
- **`meta.answer_source`:** `model` when Apertus wrote the answer (for cost questions it reads the amounts
  and calls `calculate_cost_share`, the code computes). `code` when the wording comes from code: guarded intents,
  an illegal Franchise asked back, or the calculator fallback (Apertus computed itself, used other inputs than
  the question states, or the endpoint failed). The frontend labels `code` answers "Rechner", not "Apertus".
- **Status meaning:**
  - `answered`: model answered and the verifier confirmed every quote.
  - `abstained`: sources did not contain the answer; nothing is claimed.
    With `intent: off_topic` (no topic word and no number, e.g. the weather) the bot answers with a fixed
    reply that it only handles costs of the basic insurance, with an example; no model call. The frontend shows
    that reply instead of "no source found".
  - `needs_review`: model answered, but at least one citation failed the verifier. Show it only flagged, for a human to check.
  - `clarify`: information is missing (e.g. the Franchise); `answer` holds ONE short question back. (CSS, 04.12.)
  - `refused`: personal data in the question; fixed reply, no model call; the question is never logged (section 5). (CSS, 04.12.)
  - `handover`: the caller wants a person (or complaint, cancellation, emergency); reply and channel from the rule table in `core/handover.py` (T5): emergency 144 plus 24/7 medical line, medical question, written request, contract or premium, wants a person, general question (priminfo). (CSS, 04.12.)
- **`handover` field:** `null`, or for `handover` and `refused`: `{"reason", "channel", "contact", "summary"}`; `summary` is for the person who takes over and never contains personal data (PII patterns and long digit runs removed; for `personal_data` only the topic). The audit log keeps only `handover_reason`. (T5)
- **`ai_notice` (dialog only):** AI notice in the caller's language with the first reply of a session, `null` afterwards; the frontend shows it above the answer. (T5)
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

---

## 5. Audit log

What is kept after a request (`AUDIT_LOG`, default `logs/audit.jsonl`, gitignored; `off` disables it).

- **Owner:** Tim
- **Rule (Tech-Bauplan):** no audio and no transcript are stored. The log keeps metadata only. (T3, 04.12.)
- **One JSON line per result** (`pipeline.run` and every `dialog.turn`):

```json
{"ts": "2026-12-04T18:00:00+00:00", "run_id": "…", "intent": "calculate", "status": "answered", "language": "de",
 "sources": ["calc", "kvg_kostenbeteiligung_de.md#2"], "verification": {"passed": true, "failures": 0},
 "steps": [{"tool": "calculate_cost_share", "ok": true}], "backend": "mock", "model": "…", "latency_ms": 12}
```

- **Never logged:** the question, the answer text, quotes, tool arguments, verifier failure texts, dialog slots, `session_id`.
  Calculator source ids (`calc#<amounts>`) are logged as `calc`. A model format error is logged as `{"format_error": true}`.
- **Built by:** `core.pipeline.audit_record(output, source_ids)`.


---

## 6. Widget API (proposal, JE3 – Tim decides)

How the chat widget talks to the backend over HTTP (`src/widget/server.py`). JE3 serves it with the
mock (`src/widget/mock.py`); JE4 puts `core.dialog.turn` and `speech.stt` behind the same route.
Proposed by Jessey; the extra output fields below are not part of section 2 until Tim accepts them.

- **Owner:** Jessey (widget), Tim (content of the output)
- **Call:** `POST /api/turn`, JSON, max. 10 MB per file or recording. Exactly one of `text`, `audio`, `file`:

```json
{"session_id": "… or null", "language_hint": "de | fr | it | null",
 "text": "Rechnung 1000 Franken, Franchise 300",
 "audio": {"b64": "<base64>", "mime": "audio/webm"},
 "file":  {"b64": "<base64 PDF>", "name": "abrechnung.pdf", "mime": "application/pdf"}}
```

- **Answer:** the standard output (section 2) plus the dialog fields of `dialog.turn` (`session_id`, `slots`,
  `needs_confirmation`) plus these widget fields, each `null` when not used:
  - `transcript`: `{"text", "language", "model"}`: what speech-to-text heard (only for `audio`).
  - `calc`: the result of `tools.calculator.cost_share` plus `franchise`, `franchise_used_before`,
    `selbstbehalt_cap`, `selbstbehalt_used_before` (for the cost bar and the yearly meters).
  - `handover`: `{"channel", "title", "reason", "contact", "hours", "summary", "offered"}`; `summary` has no
    personal data; `offered: true` = advice offered next to an answer (e.g. no recommendation).
  - `bill`: `{"title", "date", "positions": [{"label", "amount"}], "total", "franchise", "mock"}`; never the
    header of the bill (name, address, numbers).
- **Errors:** `400 {"error"}` for an invalid request, `413` above the size limit, `500 {"error": "backend failed"}`.
- **Other routes:** `POST /api/reset {"session_id"}`, `GET /health` -> `{"ok", "backend"}`.
- **Privacy:** audio and files are decoded in memory and dropped after the turn; the server logs method and path only.
