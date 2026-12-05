"""Fixed agent pipeline on Apertus (HA07).

    question -> intent guard -> [model <-> tools]* -> standard JSON output -> verifier -> result

- `core.intents` routes first, in code: personal data -> refusal, wish for a
  human -> handover (both without a model call), recommendation -> neutral facts.

- Apertus decides which tool to call and writes the answer, but only inside a
  narrow frame: a bounded number of steps and a fixed JSON schema.
- Code has the last word: `core.verifier` checks every citation against the
  chunks the tools really returned. Failures become `needs_review`.
- Two tool modes (LLM_TOOL_MODE): `native` uses OpenAI-style tool calling,
  `json` uses a JSON action protocol for endpoints without tool calling.
- Every run is appended to an audit log (AUDIT_LOG, default logs/audit.jsonl)
  so a decision can be traced afterwards. The log keeps metadata only (status,
  intent, source ids, verification, tool names): no question, no answer text,
  no tool arguments ("kein Audio und kein Transkript speichern").
"""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core import handover, intents, model
from core.jsonout import JSONExtractError, extract_json
from core.schemas import Answer, Citation, SchemaError, answer_from_dict
from core.verifier import amounts, numbers, snap_quotes, verify
from tools import registry

MAX_STEPS = 4
MAX_FORMAT_RETRIES = 1

OUTPUT_RULES = """Final answer: reply with ONE JSON object and nothing else:
{"action": "final", "status": "answered" | "abstained" | "clarify", "answer": "<text>",
 "citations": [{"source": "<chunk id>", "quote": "<verbatim text from that chunk>", "location": "<heading or page>"}],
 "language": "<ISO code of the user's language>"}
Rules:
- Use only information from tool results. Every statement needs a citation.
- "source" must be an "id" exactly as a tool returned it. Never invent ids.
- Never invent example amounts. If the user gave no amounts, explain the rule in words only.
- Never name a year (e.g. 2024) that is neither in the question nor in a tool result; say
  "the year of treatment" or "the previous year" instead.
- When you say the insurer pays after the Franchise, add that the 10 % Selbstbehalt still applies.
- "quote" must be copied character by character from the chunk "text".
- Never calculate yourself: amounts come from calculate_cost_share; quote its "explanation".
- If information is missing (e.g. the Franchise for a calculation), set "status": "clarify",
  ask ONE short question in "answer" and leave "citations" empty.
- If the tool results do not contain the answer, set "status": "abstained" and say so.
- Never give a personal recommendation (which Franchise or model to choose).
- Keep answers short (spoken aloud by a voicebot): at most 3 sentences.
- Answer in the language of the user's question."""

ROLE = (
    "You are the voice assistant of a Swiss health insurer, built on Apertus. You explain the Swiss basic "
    "health insurance (KVG) to customers, with sources."
)

SYSTEM_NATIVE = ROLE + " Use the tools to find sources first.\n\n" + OUTPUT_RULES

SYSTEM_JSON = (
    ROLE + " You cannot answer from memory; search first.\n"
    "To call a tool, reply with ONE JSON object and nothing else:\n"
    '{"action": "tool", "name": "<tool name>", "arguments": {...}}\n'
    "Available tools:\n{tools}\n\n" + OUTPUT_RULES
)


LANGUAGE_NAMES = {"de": "German", "fr": "French", "it": "Italian", "en": "English", "pt": "Portuguese",
                  "sq": "Albanian", "sr": "Serbian/Bosnian/Croatian (Latin script)", "es": "Spanish"}


def tool_mode() -> str:
    chosen = os.getenv("LLM_TOOL_MODE", "native").strip().lower()
    return chosen if chosen in ("native", "json") else "native"


def _audit(record: dict[str, Any]) -> None:
    path = Path(os.getenv("AUDIT_LOG", "logs/audit.jsonl"))
    if str(path).lower() in ("", "off", "none"):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _log_source_id(source_id: str) -> str:
    # Calculator ids encode the user's amounts (calc#1000-300-0-0): keep only the kind.
    return "calc" if source_id.startswith("calc#") else source_id


def audit_record(output: dict[str, Any], source_ids: Any = ()) -> dict[str, Any]:
    """Build the audit log entry for one result: metadata only, no wording.

    Never contains the question, the answer text, quotes, tool arguments or
    dialog slots, see docs/schnittstellen.md, section 5.
    """
    meta = output.get("meta", {})
    verification = output.get("verification", {})
    return {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_id": meta.get("run_id"),
        "intent": output.get("intent"),
        "status": output.get("status"),
        "handover_reason": (output.get("handover") or {}).get("reason"),
        "language": output.get("language"),
        "sources": sorted({_log_source_id(str(s)) for s in source_ids}),
        "verification": {
            "passed": verification.get("passed"),
            "failures": len(verification.get("failures", [])),
        },
        "steps": [
            {"tool": step["tool"], "ok": step.get("ok")} if "tool" in step
            else {"calc_nudge": True} if step.get("calc_nudge")
            else {"amount_repair": True} if step.get("amount_repair") else {"format_error": True}
            for step in meta.get("steps", [])
        ],
        "backend": meta.get("backend"),
        "model": meta.get("model"),
        "latency_ms": meta.get("latency_ms"),
    }


def _is_tool_action(data: dict[str, Any]) -> bool:
    """JSON tool call. Apertus 8B (MLX) often writes the tool name into "action"
    ({"action": "search_knowledge", "name": ..., "arguments": ...}) instead of
    "tool"; anything with name + arguments that is not "final" counts too."""
    if data.get("action") == "tool":
        return True
    return data.get("action") != "final" and "name" in data and isinstance(data.get("arguments"), dict)


def _collect_sources(result: dict[str, Any], sources: dict[str, str]) -> None:
    if not result.get("ok"):
        return
    payload = result.get("result", {})
    for hit in payload.get("hits", []):
        sources[hit["id"]] = hit["text"]
    if "explanation" in payload and "id" in payload:  # calculator result
        sources[payload["id"]] = payload["explanation"]


CALC_NUDGE = (
    "Your answer contains amounts you computed yourself. Call calculate_cost_share with the amounts "
    "from the question, then answer again and cite its result."
)


def _calculate_in_code(question: str, language: str, sources: dict[str, str],
                       trace: list[dict[str, Any]]) -> Answer | None:
    """Fallback: run the calculator with the numbers the user stated (regex, not the model).

    Used only when Apertus did not deliver a usable calculation: it computed itself,
    used other inputs than the question states, or the endpoint failed.

    Seen with hosted Apertus 70B: "Rechnung 1200, Franchise 500" answered with the right
    amounts but without the tool, even after a nudge. The numbers come from the question
    (regex in core.dialog), never from the model. None if bill or Franchise is missing.
    """
    from core import dialog  # local import: dialog imports pipeline

    arguments = dialog.calculator_arguments(question)
    if arguments is None:
        return None
    from tools import calculator

    allowed = calculator.ADULT_FRANCHISES if arguments.get("person", "adult") == "adult" else calculator.CHILD_FRANCHISES
    if arguments["franchise"] not in allowed:
        # Not a legal Franchise level: ask back right away instead of a model round trip.
        texts = dialog.TEXT[language]
        trace.append({"step": "code", "tool": "calculate_cost_share", "arguments": arguments, "ok": False,
                      "blocked": ["franchise"]})
        return Answer(status="clarify", language=language, answer=texts["bad_franchise"].format(
            v=dialog._fmt(arguments["franchise"]), who=texts[arguments.get("person", "adult")],
            allowed=", ".join(str(a) for a in allowed)))
    result = registry.execute("calculate_cost_share", arguments)
    trace.append({"step": "code", "tool": "calculate_cost_share", "arguments": arguments, "ok": result["ok"]})
    if not result["ok"]:
        return None
    _collect_sources(result, sources)
    calc = result["result"]
    return Answer(status="answered", answer=dialog.result_text(calc, language),
                  citations=[Citation(source=calc["id"], quote=calc["explanation"], location="Rechner")],
                  language=language)


def _bad_franchise(question: str, language: str, trace: list[dict[str, Any]]) -> Answer | None:
    """Ask back in code when the stated Franchise is not a legal level (no model round trip)."""
    from core import dialog  # local import: dialog imports pipeline
    from tools import calculator

    arguments = dialog.calculator_arguments(question)
    if arguments is None:
        return None
    allowed = calculator.ADULT_FRANCHISES if arguments.get("person", "adult") == "adult" else calculator.CHILD_FRANCHISES
    if arguments["franchise"] in allowed:
        return None
    texts = dialog.TEXT[language]
    trace.append({"step": "code", "tool": "calculate_cost_share", "arguments": arguments, "ok": False,
                  "blocked": ["franchise"]})
    return Answer(status="clarify", language=language, answer=texts["bad_franchise"].format(
        v=dialog._fmt(arguments["franchise"]), who=texts[arguments.get("person", "adult")],
        allowed=", ".join(str(a) for a in allowed)))


# Values the calculator assumes when an argument is left out (tools/calculator.py).
CALC_DEFAULTS: dict[str, Any] = {"franchise_used": 0, "selbstbehalt_used": 0, "hospital_days": 0, "person": "adult"}


def _same_value(a: Any, b: Any) -> bool:
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


def _model_calc_matches(question: str, calls: list[dict[str, Any]]) -> bool:
    """True if Apertus's last calculator call used every input the code reads from the question.

    Seen risk: the model drops hospital_days and the Spitalbeitrag goes missing. The
    code (regex) is the cross-check, not the source: if it reads nothing, the model's
    call stands.
    """
    from core import dialog  # local import: dialog imports pipeline

    stated = dialog.calculator_arguments(question)
    if stated is None or not calls:
        return True
    used = calls[-1]
    return all(_same_value(used.get(key, CALC_DEFAULTS.get(key)), value) for key, value in stated.items())


def _parse_arguments(arguments: Any) -> dict[str, Any]:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return {}
    return arguments if isinstance(arguments, dict) else {}


AMOUNT_REPAIR = (
    "Your answer contains amounts or years that are not in the sources or the question: {amounts}. "
    "Answer again without them (explain in words; for a year say \"the year of treatment\" or "
    "\"the previous year\"), same JSON format."
)


def _invented_amounts(answer: Answer, sources: dict[str, str], question: str) -> str:
    """Amounts and years the verifier would reject, as text ("CHF 150, year 2025"); empty if none.

    Holdout H12 (05.12.): the system prompt forbids invented years, Apertus still writes "2025"
    for a question without a year. One repair round fixes it like an invented amount.
    """
    if answer.status != "answered":
        return ""
    failures = [f for f in verify(answer, sources, question).failures if f.startswith(("amount CHF", "year "))]
    return ", ".join(f.split(" not found")[0].removeprefix("amount ") for f in failures)


def _needs_calculator(intent: str, answer: Answer, sources: dict[str, str]) -> bool:
    """A calculation answer with amounts but no calculator result in this run."""
    calculated = any(source.startswith("calc#") for source in sources)
    return intent == "calculate" and answer.status == "answered" and not calculated and bool(amounts(answer.answer))



# Calculator inputs the user must have given (dialog.py asks for exactly these).
USER_INPUTS = ("costs", "franchise")


DIALECT_REWRITE = (
    "Schreibe den folgenden Text in korrektes Hochdeutsch (Schweizer Rechtschreibung mit \"ss\") um. "
    "Behalte Inhalt, alle Zahlen und Beträge genau bei. Gib nur den umgeschriebenen Text aus."
)


def _to_standard_german(text: str, small: bool, trace: list[dict[str, Any]]) -> str:
    """Rewrite a dialect answer in Standard German (one model call).

    Seen with hosted Apertus 70B: a question in Basel German got a Swiss German
    answer although the prompt asks for Standard German. Keeps the original
    text if the call fails or the rewrite drops an amount.
    """
    try:
        reply = model.chat([{"role": "system", "content": DIALECT_REWRITE},
                            {"role": "user", "content": text}], small=small, temperature=0)
    except Exception:  # noqa: BLE001 - a failed rewrite keeps the answer, it does not fail the run
        trace.append({"step": "dialect_rewrite", "ok": False})
        return text
    rewritten = (reply.get("content") or "").strip()
    ok = bool(rewritten) and amounts(text) <= amounts(rewritten) and not intents.is_dialect(rewritten)
    trace.append({"step": "dialect_rewrite", "ok": ok})
    return rewritten if ok else text


def _invented_inputs(name: str, arguments: Any, question: str) -> list[str]:
    """Calculator inputs the model made up: not stated anywhere in `question`.

    Seen with hosted Apertus 70B: "my Franchise is 500, I broke my leg" was
    answered with an assumed bill of CHF 10'000. The amount then sits in the
    calc source, so the verifier alone cannot catch it.
    """
    if name != "calculate_cost_share":
        return []
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return []
    if not isinstance(arguments, dict):
        return []
    known = set(numbers(question))
    # Values the code itself reads from the question count as stated, e.g. two bills added up
    # (jury SG01: "eine über 600 und eine über 900" is a bill of 1500).
    from core import dialog  # local import: dialog imports pipeline

    stated = dialog.calculator_arguments(question) or {}
    known |= {float(value) for value in stated.values() if isinstance(value, (int, float))}
    missing = []
    for key in USER_INPUTS:
        try:
            if key in arguments and float(arguments[key]) not in known:
                missing.append(key)
        except (TypeError, ValueError):
            missing.append(key)
    return missing


def _ask_for(missing: list[str], language: str) -> Answer:
    """Clarify question for the first missing input, worded like the dialog manager."""
    from core import dialog  # local import: dialog imports pipeline

    text = dialog.TEXT.get(language, dialog.TEXT["de"])
    key = "ask_costs" if "costs" in missing else "ask_franchise"
    return Answer(status="clarify", answer=text[key], citations=[], language=language)


# The knowledge base is German and French only. English questions get the German
# terms added so the keyword search finds the right chunks (the answer stays English).
_EN_TERMS = {
    "deductible": "Franchise", "excess": "Franchise", "co-payment": "Selbstbehalt", "copayment": "Selbstbehalt",
    "co-pay": "Selbstbehalt", "copay": "Selbstbehalt", "retention": "Selbstbehalt", "share": "Selbstbehalt",
    "hospital": "Spitalbeitrag Spital", "contribution": "Beitrag", "child": "Kinder", "children": "Kinder",
    "maximum": "höchstens", "limit": "höchstens", "bill": "Rechnung Kosten", "insurance": "Grundversicherung",
}


# Portuguese and Albanian questions search the German sources with German key terms added.
_OTHER_TERMS = {
    "franquia": "Franchise", "participação": "Selbstbehalt", "fatura": "Rechnung Kosten", "hospital": "Spitalbeitrag Spital",
    "criança": "Kinder", "máximo": "höchstens", "limite": "höchstens", "seguro": "Grundversicherung",
    "franshiz": "Franchise", "pjesëmarrj": "Selbstbehalt", "faturë": "Rechnung Kosten", "spital": "Spitalbeitrag Spital",
    "fëmij": "Kinder", "maksimum": "höchstens", "kufi": "höchstens", "sigurim": "Grundversicherung",
    "franšiz": "Franchise", "fransiz": "Franchise", "participac": "Selbstbehalt", "račun": "Rechnung Kosten",
    "bolnic": "Spitalbeitrag Spital", "dijete": "Kinder", "djec": "Kinder", "najviše": "höchstens",
    "osiguran": "Grundversicherung",
    "franquicia": "Franchise", "copago": "Selbstbehalt", "factura": "Rechnung Kosten", "niño": "Kinder",
    "límite": "höchstens",
    "10 %": "Selbstbehalt", "10%": "Selbstbehalt",
}


def _search_query(question: str) -> str:
    language = intents.language(question)
    if language not in ("en", "pt", "sq", "sr", "es"):
        return question
    lowered = question.lower()
    terms = _EN_TERMS if language == "en" else _OTHER_TERMS
    extra = [german for english, german in terms.items() if english in lowered]
    return question + (" " + " ".join(dict.fromkeys(extra)) if extra else "")


def _prefetch(question: str, sources: dict[str, str], trace: list[dict[str, Any]]) -> str:
    """Search the knowledge base with the question before the first model call.

    With the hosted Apertus endpoint the model often answered from memory
    without calling search_knowledge and then cited invented ids, which the
    verifier rejected. Retrieval in code makes sure every answer has real
    chunks to cite; the model may still search again with a better query.
    Returns the context block for the system prompt.
    """
    arguments = {"query": _search_query(question), "k": 3}
    result = registry.execute("search_knowledge", arguments)
    _collect_sources(result, sources)
    trace.append({"step": "prefetch", "tool": "search_knowledge", "arguments": arguments, "ok": result["ok"]})
    hits = result.get("result", {}).get("hits", []) if result["ok"] else []
    if not hits:
        return ("KNOWLEDGE: a search with the user's question found no chunks. Search again with other "
                "words, or abstain.")
    ids = ", ".join(hit["id"] for hit in hits)
    return (
        "KNOWLEDGE: search_knowledge was already called with the user's question and returned:\n"
        + json.dumps(hits, ensure_ascii=False)
        + f"\nCite only these ids ({ids}) or ids from later tool results. If these chunks do not answer "
        "the question, call search_knowledge with a better query or abstain."
    )


def _calc_done(intent: str, name: str, result: dict[str, Any], question: str, language: str,
               calc_calls: list[dict[str, Any]], sources: dict[str, str],
               trace: list[dict[str, Any]]) -> Answer | None:
    """Answer right after Apertus's calculator call, without a second model call.

    Apertus read the amounts from the question and called the calculator (tool call); when its
    inputs match what the question states, the calculator result is the answer, worded in code
    (dialog.result_text). This saves the second Apertus call, about 15 to 20 s on the hosted 70B
    (live test 04.12.: 25 s per calculation). CALC_WORDING=model in .env restores the old path.
    """
    if os.getenv("CALC_WORDING", "code") == "model" or intent != "calculate" or name != "calculate_cost_share":
        return None
    if not result.get("ok"):
        return None
    if not _model_calc_matches(question, calc_calls):
        # Apertus left out an input the question states (e.g. "Franchise schon aufgebraucht",
        # hospital days): the code computes with the stated numbers, no second model call.
        trace.append({"step": "code", "calc_mismatch": True})
        return _calculate_in_code(question, language, sources, trace)
    from core import dialog  # local import: dialog imports pipeline

    calc = result["result"]
    trace.append({"step": "code", "worded": "calculator result after Apertus tool call"})
    return Answer(status="answered", answer=dialog.result_text(calc, language),
                  citations=[Citation(source=calc["id"], quote=calc["explanation"], location="Rechner")],
                  language=language)


def run(question: str, *, small: bool = False, max_steps: int = MAX_STEPS) -> dict[str, Any]:
    """Answer `question` and return the standard output (docs/schnittstellen.md, section 2)."""
    started = time.perf_counter()
    run_id = uuid.uuid4().hex[:12]
    intent = intents.classify(question)
    language = intents.language(question)
    if intent in intents.FIXED_REPLIES:
        return _fixed(question, intent, language, run_id, started, small)
    if intent == "no_recommendation" and not _is_cost_question(question):
        return _advice(question, language, run_id, started, small)

    mode = tool_mode()
    native = mode == "native"
    system = SYSTEM_NATIVE if native else SYSTEM_JSON.replace("{tools}", registry.describe())
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    if intent == "no_recommendation":
        messages[0]["content"] += "\n\n" + intents.NO_RECOMMENDATION_HINT
    elif intent == "answer" and intents.YEAR_END.search(question):
        messages[0]["content"] += "\n\n" + intents.YEAR_END_HINT
    elif intent == "calculate":
        messages[0]["content"] += "\n\nThe user asks about amounts: call calculate_cost_share."
    # Seen with hosted Apertus 70B: an English question was answered in German, because the
    # sources and the calculator explanation are German. The language is detected in code.
    name = LANGUAGE_NAMES.get(language, "German")
    messages[0]["content"] += (f"\n\nThe user writes in {name}. Write \"answer\" in {name} (also when the "
                               f"sources are in another language) and set \"language\": \"{language}\".")
    if language == "de":  # Swiss German input is detected as "de"; the written answer is never dialect
        messages[0]["content"] += (" Always write Standard German (Hochdeutsch, Swiss spelling with \"ss\"), "
                                   "never Swiss German dialect, even when the question is written in dialect.")
        # Seen with hosted Apertus 70B: the system line alone was ignored for dialect questions
        # ("Was isch de Underschied ...?" got a dialect answer); next to the question it holds.
        messages[1]["content"] = question + "\n\n(Antwort bitte auf Hochdeutsch, nicht in Mundart.)"
    sources: dict[str, str] = {}
    trace: list[dict[str, Any]] = []
    messages[0]["content"] += "\n\n" + _prefetch(question, sources, trace)
    format_retries = 0
    calc_nudged = False
    amounts_repaired = False
    answer: Answer | None = None
    error: str | None = None
    calc_calls: list[dict[str, Any]] = []  # arguments of every calculator call Apertus made
    answer_source = "model"  # "code" when the final wording comes from the rule fallback
    if intent == "calculate":
        # Apertus reads the amounts and calls the calculator itself (purposeful use of the model);
        # the code computes. Only an illegal Franchise level is asked back before any model call.
        answer = _bad_franchise(question, language, trace)
        if answer is not None:
            answer_source = "code"

    try:
        for step in range(0 if answer is not None else max_steps + MAX_FORMAT_RETRIES + 1):
            extra: dict[str, Any] = {}
            if native and intent == "calculate" and not calc_calls and step == 0:
                # Seen with hosted Apertus 70B: without this it computed itself instead of calling
                # the calculator. Forced, it reads the inputs (incl. hospital days) in about 1 s.
                extra["tool_choice"] = {"type": "function", "function": {"name": "calculate_cost_share"}}
            reply = model.chat(messages, tools=registry.specs() if native else None, small=small, temperature=0, **extra)
            tool_calls = reply.get("tool_calls") or []

            if tool_calls:
                messages.append({"role": "assistant", "content": reply.get("content"), "tool_calls": tool_calls})
                for call in tool_calls:
                    name = call["function"]["name"]
                    missing = _invented_inputs(name, call["function"].get("arguments", "{}"), question)
                    if missing:
                        trace.append({"step": step, "tool": name, "ok": False, "blocked": missing})
                        answer, answer_source = _ask_for(missing, language), "code"
                        break
                    result = registry.execute(name, call["function"].get("arguments", "{}"))
                    if name == "calculate_cost_share":
                        calc_calls.append(_parse_arguments(call["function"].get("arguments", "{}")))
                    _collect_sources(result, sources)
                    trace.append({"step": step, "tool": name, "arguments": call["function"].get("arguments"), "ok": result["ok"]})
                    messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": json.dumps(result, ensure_ascii=False)})
                    done = _calc_done(intent, name, result, question, language, calc_calls, sources, trace)
                    if done is not None:
                        answer, answer_source = done, ("code" if any(t.get("calc_mismatch") for t in trace) else "apertus_tool")
                        break
                if answer is not None:
                    break
                continue

            content = reply.get("content") or ""
            messages.append({"role": "assistant", "content": content})
            try:
                data = extract_json(content)
                if _is_tool_action(data):
                    name = str(data.get("name", ""))
                    missing = _invented_inputs(name, data.get("arguments", {}), question)
                    if missing:
                        trace.append({"step": step, "tool": name, "ok": False, "blocked": missing})
                        answer, answer_source = _ask_for(missing, language), "code"
                        break
                    result = registry.execute(name, data.get("arguments", {}))
                    if name == "calculate_cost_share":
                        calc_calls.append(_parse_arguments(data.get("arguments", {})))
                    _collect_sources(result, sources)
                    trace.append({"step": step, "tool": name, "arguments": data.get("arguments"), "ok": result["ok"]})
                    messages.append({"role": "user", "content": "TOOL_RESULT " + json.dumps(result, ensure_ascii=False)})
                    done = _calc_done(intent, name, result, question, language, calc_calls, sources, trace)
                    if done is not None:
                        answer, answer_source = done, ("code" if any(t.get("calc_mismatch") for t in trace) else "apertus_tool")
                        break
                    continue
                answer = answer_from_dict(data)
                if _needs_calculator(intent, answer, sources):
                    # Seen with hosted Apertus 70B: correct amounts, but computed by the model itself.
                    # All inputs stated in the question: compute in code, no extra model call.
                    in_code = _calculate_in_code(question, language, sources, trace)
                    if in_code is not None:
                        answer, answer_source = in_code, "code"
                        break
                if _needs_calculator(intent, answer, sources) and not calc_nudged:
                    calc_nudged = True
                    answer = None
                    trace.append({"step": step, "calc_nudge": True})
                    messages.append({"role": "user", "content": CALC_NUDGE})
                    continue
                invented = _invented_amounts(answer, sources, question)
                if invented and not amounts_repaired:
                    # Seen with hosted Apertus 70B: a made-up example ("franchise 1000, frais 2500").
                    amounts_repaired = True
                    answer = None
                    trace.append({"step": step, "amount_repair": True})
                    messages.append({"role": "user", "content": AMOUNT_REPAIR.format(amounts=invented)})
                    continue
                break
            except (JSONExtractError, SchemaError) as exc:
                trace.append({"step": step, "format_error": str(exc)})
                if format_retries >= MAX_FORMAT_RETRIES:
                    error = f"invalid output after retry: {exc}"
                    break
                format_retries += 1
                messages.append({
                    "role": "user",
                    "content": f"Your last reply did not match the required JSON format ({exc}). Reply with the JSON object only.",
                })
        else:
            if answer is None:
                error = f"no final answer within {max_steps} steps"
    except Exception as exc:  # noqa: BLE001 - model/network errors become an `error` result, not a crash
        error = f"{type(exc).__name__}: {exc}"

    if intent == "calculate" and answer_source == "model":
        if answer is None or answer.status == "error" or not _model_calc_matches(question, calc_calls):
            # Endpoint failed, or Apertus used other inputs than the question states
            # (e.g. dropped the hospital days): the code computes with the stated numbers.
            if calc_calls:
                trace.append({"step": "code", "calc_mismatch": True})
            in_code = _calculate_in_code(question, language, sources, trace)
            if in_code is not None:
                answer, answer_source, error = in_code, "code", None

    if answer is not None and language == "de" and answer_source == "model" and intents.is_dialect(answer.answer):
        answer.answer = _to_standard_german(answer.answer, small, trace)

    if answer is None:
        answer = Answer(status="error", answer=error or "unknown error", citations=[], language=language)
        verification = {"passed": False, "checked": 0, "failures": [answer.answer]}
    else:
        snapped = snap_quotes(answer, sources)
        if snapped:
            trace.append({"step": "quote_snapped", "sources": snapped})
        check = verify(answer, sources, question)
        verification = check.to_dict()
        if not check.passed and answer.status == "answered":
            answer.status = "needs_review"
    answer.intent = intent
    answer.language = language  # detected in code; the model's own label is not trusted

    output = {
        **answer.to_dict(),
        "verification": verification,
        "handover": None,
        "meta": {
            "run_id": run_id,
            "backend": model.mode(),
            "model": _safe_model_name(small),
            "answer_source": answer_source,
            "tool_mode": mode,
            "steps": trace,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        },
    }
    _audit(audit_record(output, sources))
    return output


def _fixed(question: str, intent: str, language: str, run_id: str, started: float, small: bool) -> dict[str, Any]:
    """Answer guarded intents in code, without a model call."""
    if intent == "off_topic":  # not a handover: nobody needs to take over the weather
        status, case, reply = "abstained", None, intents.FIXED_REPLIES["off_topic"][language]
    else:
        status = "refused" if intent == "pii_refusal" else "handover"
        grund = "personal_data" if intent == "pii_refusal" else (handover.reason(question) or "advisor")
        case = handover.uebergabe(grund, question, language)
        reply = case.pop("reply")
    answer = Answer(status=status, answer=reply, language=language, intent=intent)
    output = {
        **answer.to_dict(),
        "handover": case,
        "verification": {"passed": True, "checked": 0, "failures": []},
        "meta": {
            "run_id": run_id,
            "backend": model.mode(),
            "model": "none (rule)",
            "answer_source": "code",
            "tool_mode": tool_mode(),
            "steps": [],
            "latency_ms": round((time.perf_counter() - started) * 1000),
        },
    }
    _audit(audit_record(output))
    return output


def _is_cost_question(question: str) -> bool:
    from core import dialog  # local import: dialog imports pipeline

    return dialog.is_cost_question(question)


def _advice(question: str, language: str, run_id: str, started: float, small: bool) -> dict[str, Any]:
    """"Which Franchise should I take?": fixed facts, priminfo.admin.ch and CSS advice, no model (core/advice.py)."""
    from core import advice

    answer, sources = advice.answer(language)
    check = verify(answer, sources, question)
    if not check.passed:
        answer.status = "needs_review"
    answer.intent, answer.language = "no_recommendation", language
    output = {
        **answer.to_dict(),
        "verification": check.to_dict(),
        "handover": None,
        "meta": {
            "run_id": run_id,
            "backend": model.mode(),
            "model": "none (rule)",
            "answer_source": "code",
            "tool_mode": tool_mode(),
            "steps": [{"step": "code", "tool": "advice_template", "ok": True}],
            "latency_ms": round((time.perf_counter() - started) * 1000),
        },
    }
    _audit(audit_record(output, sources))
    return output


def _safe_model_name(small: bool) -> str:
    try:
        return model.model_name(small)
    except model.ModelConfigError:
        return "unconfigured"
