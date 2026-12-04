"""Offline tests for the agent core. Run: python -m unittest -v"""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

os.environ["LLM_MODE"] = "mock"
os.environ["AUDIT_LOG"] = "off"

from core import intents, pipeline  # noqa: E402
from core.jsonout import JSONExtractError, extract_json  # noqa: E402
from core.schemas import Answer, Citation, SchemaError, answer_from_dict  # noqa: E402
from core.verifier import verify  # noqa: E402
from knowledge import store  # noqa: E402
from tools import registry  # noqa: E402
from tools.calculator import cost_share  # noqa: E402


class JsonOutTest(unittest.TestCase):
    def test_fenced_and_prose(self):
        text = 'Sure, here it is:\n```json\n{"a": "x {y}", "b": [1, 2]}\n```\nDone.'
        self.assertEqual(extract_json(text), {"a": "x {y}", "b": [1, 2]})

    def test_escaped_quote_in_string(self):
        self.assertEqual(extract_json('{"a": "say \\"hi\\" }"}'), {"a": 'say "hi" }'})

    def test_errors(self):
        for bad in ("", "no json here", '{"a": 1', "{'a': 1}"):
            with self.assertRaises(JSONExtractError):
                extract_json(bad)


class SchemaTest(unittest.TestCase):
    def test_valid(self):
        answer = answer_from_dict({"status": "answered", "answer": "x", "citations": [{"source": "s", "quote": "q"}]})
        self.assertEqual(answer.citations[0].location, "")

    def test_invalid(self):
        for bad in ({"status": "maybe", "answer": "x"}, {"status": "answered"}, {"status": "answered", "answer": "x", "citations": "s"}):
            with self.assertRaises(SchemaError):
                answer_from_dict(bad)


class VerifierTest(unittest.TestCase):
    sources = {"doc#1": "Der Selbstbehalt beträgt CHF 200 pro\n Schadenfall."}

    def test_invented_amount_fails(self):
        answer = Answer(status="answered", answer="Sie zahlen CHF 250.",
                        citations=[Citation("doc#1", "Der Selbstbehalt beträgt CHF 200")])
        result = verify(answer, self.sources)
        self.assertFalse(result.passed)
        self.assertIn("250", result.failures[0])

    def test_amount_from_source_passes(self):
        answer = Answer(status="answered", answer="Der Selbstbehalt ist 200 Franken.",
                        citations=[Citation("doc#1", "Der Selbstbehalt beträgt CHF 200")])
        self.assertTrue(verify(answer, self.sources).passed)

    def _answer(self, *citations, status="answered"):
        return Answer(status=status, answer="x", citations=list(citations))

    def test_verbatim_quote_passes_with_whitespace_and_case(self):
        result = verify(self._answer(Citation("doc#1", "der selbstbehalt beträgt CHF 200 pro Schadenfall.")), self.sources)
        self.assertTrue(result.passed, result.failures)

    def test_invented_quote_fails(self):
        result = verify(self._answer(Citation("doc#1", "Der Selbstbehalt beträgt CHF 100.")), self.sources)
        self.assertFalse(result.passed)

    def test_unknown_source_fails(self):
        result = verify(self._answer(Citation("other#3", "Der Selbstbehalt")), self.sources)
        self.assertIn("unknown source", result.failures[0])

    def test_answered_without_citation_fails(self):
        self.assertFalse(verify(self._answer(), self.sources).passed)

    def test_abstained_without_citation_passes(self):
        self.assertTrue(verify(self._answer(status="abstained"), self.sources).passed)


class ToolsTest(unittest.TestCase):
    def test_search_finds_relevant_chunk(self):
        hits = store.search("Selbstbehalt höchstens pro Jahr", 2)
        self.assertEqual(hits[0]["location"], "Selbstbehalt")
        self.assertTrue(hits[0]["id"].startswith("kvg_kostenbeteiligung_de.md#"))

    def test_source_comments_are_not_chunks(self):
        self.assertFalse(any("<!--" in c.text or "Placeholder" in c.text for c in store.load_chunks()))

    def test_document_titles_lists_each_document_once(self):
        titles = store.document_titles()
        self.assertEqual(len(titles), len(set(titles)))
        self.assertIn(store.document_title(store.search("Selbstbehalt", 1)[0]["id"]), titles)

    def test_execute_errors_do_not_raise(self):
        self.assertFalse(registry.execute("nope", {})["ok"])
        self.assertFalse(registry.execute("search_knowledge", "{not json")["ok"])
        self.assertFalse(registry.execute("search_knowledge", {"wrong": 1})["ok"])

    def test_specs_are_openai_style(self):
        spec = registry.specs()[0]
        self.assertEqual(spec["type"], "function")
        self.assertIn("parameters", spec["function"])


class PipelineMockTest(unittest.TestCase):
    def _run(self, question, tool_mode):
        with mock.patch.dict(os.environ, {"LLM_TOOL_MODE": tool_mode}):
            return pipeline.run(question)

    def test_end_to_end_both_tool_modes(self):
        for tool_mode in ("native", "json"):
            with self.subTest(tool_mode=tool_mode):
                result = self._run("Wie hoch ist der Selbstbehalt?", tool_mode)
                self.assertEqual(result["status"], "answered")
                self.assertTrue(result["verification"]["passed"], result["verification"])
                self.assertEqual(result["meta"]["tool_mode"], tool_mode)
                self.assertEqual(result["meta"]["steps"][0]["tool"], "search_knowledge")

    def test_french_question_gets_french_source(self):
        result = self._run("Quelle est la quote-part maximale par an ?", "native")
        self.assertEqual(result["language"], "fr")
        self.assertTrue(result["citations"][0]["source"].startswith("kvg_participation_fr.md#"))

    def test_no_hit_abstains(self):
        result = self._run("Quantenchromodynamik Gluonen", "native")
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(result["citations"], [])


def _final(quote, source):
    return {"role": "assistant", "content": json.dumps({
        "action": "final", "status": "answered", "answer": "x",
        "citations": [{"source": source, "quote": quote}], "language": "de"})}


_TOOL_CALL = {"role": "assistant", "content": None, "tool_calls": [{
    "id": "c1", "type": "function",
    "function": {"name": "search_knowledge", "arguments": '{"query": "Selbstbehalt"}'}}]}


class PipelineGuardTest(unittest.TestCase):
    def _run_with(self, replies):
        with mock.patch("core.model.chat", side_effect=replies):
            return pipeline.run("Selbstbehalt?")

    def test_hallucinated_quote_needs_review(self):
        result = self._run_with([_TOOL_CALL, _final("Der Selbstbehalt beträgt 5 Prozent.", "kvg_kostenbeteiligung_de.md#3")])
        self.assertEqual(result["status"], "needs_review")
        self.assertFalse(result["verification"]["passed"])

    def test_format_error_is_retried_once(self):
        source = store.search("Selbstbehalt", 1)[0]
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        replies = [_TOOL_CALL, {"role": "assistant", "content": "Der Selbstbehalt ist 200."}, _final(quote, source["id"])]
        result = self._run_with(replies)
        self.assertEqual(result["status"], "answered", result)

    def test_persistent_format_error_is_error(self):
        garbage = {"role": "assistant", "content": "no json"}
        result = self._run_with([_TOOL_CALL, garbage, garbage])
        self.assertEqual(result["status"], "error")

    def test_json_tool_call_with_tool_name_as_action(self):
        # Seen with Apertus 8B via mlx_lm.server: tool name in "action".
        call = {"role": "assistant", "content": json.dumps(
            {"action": "search_knowledge", "name": "search_knowledge", "arguments": {"query": "Selbstbehalt"}})}
        source = store.search("Selbstbehalt", 1)[0]
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        with mock.patch.dict(os.environ, {"LLM_TOOL_MODE": "json"}):
            result = self._run_with([call, _final(quote, source["id"])])
        self.assertEqual(result["meta"]["steps"][0]["tool"], "search_knowledge")
        self.assertEqual(result["status"], "answered", result)

    def test_prefetch_lets_answer_without_tool_call_pass(self):
        # Seen with hosted Apertus 70B: final answer at once, no search_knowledge call.
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        seen = []

        def reply(messages, **_):
            seen.append(messages[0]["content"])
            return _final(quote, store.search("Selbstbehalt", 1)[0]["id"])

        with mock.patch("core.model.chat", side_effect=reply):
            result = pipeline.run("Selbstbehalt?")
        self.assertEqual(result["status"], "answered", result)
        self.assertEqual(result["meta"]["steps"][0]["step"], "prefetch")
        self.assertIn("KNOWLEDGE", seen[0])

    def test_italian_amount_is_checked(self):
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        source = store.search("Selbstbehalt", 1)[0]
        answer = Answer(status="answered", answer="Il tuo contributo è quindi 430 franchi.",
                        citations=[Citation(source=source["id"], quote=quote)], language="it")
        self.assertFalse(verify(answer, {source["id"]: source["text"]}).passed)

    def test_amount_from_question_is_not_invented(self):
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        source = store.search("Selbstbehalt", 1)[0]["id"]
        answer = Answer(status="answered", answer="Für Ihre Rechnung von CHF 200 gilt: zuerst die Franchise.",
                        citations=[Citation(source=source, quote=quote)], language="de")
        sources = {source: store.search("Selbstbehalt", 1)[0]["text"]}
        self.assertFalse(verify(answer, sources).passed)
        self.assertTrue(verify(answer, sources, "Ich habe eine Rechnung von 200 Franken.").passed)

    def test_self_computed_amounts_get_one_calculator_nudge(self):
        question = "Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Wie viel zahle ich?"
        own = {"role": "assistant", "content": json.dumps({
            "action": "final", "status": "answered", "answer": "Sie zahlen CHF 370.",
            "citations": [], "language": "de"})}
        calc = {"role": "assistant", "content": None, "tool_calls": [{"id": "c2", "type": "function", "function": {
            "name": "calculate_cost_share", "arguments": '{"costs": 1000, "franchise": 300}'}}]}
        explanation = cost_share(1000, 300)["explanation"]
        final = {"role": "assistant", "content": json.dumps({
            "action": "final", "status": "answered", "answer": explanation,
            "citations": [{"source": "calc#1000-300-0-0", "quote": explanation}], "language": "de"})}
        # Apertus is asked first; it computed itself, so the code computes with the stated inputs.
        with mock.patch("core.model.chat", side_effect=[own]) as chat:
            result = pipeline.run(question)
        self.assertEqual(chat.call_count, 1)
        self.assertEqual(result["status"], "answered", result)
        self.assertIn("Sie bezahlen CHF 370", result["answer"])
        self.assertTrue(result["verification"]["passed"])
        self.assertEqual(result["meta"]["answer_source"], "code")
        self.assertTrue(any(s.get("step") == "code" for s in result["meta"]["steps"]))
        # Inputs not readable by code ("tiefste Stufe"): one nudge, the model calls the tool.
        vague = "Ich habe eine Rechnung über 1000 Franken und die tiefste Franchise. Wie viel zahle ich?"
        with mock.patch("core.model.chat", side_effect=[own, calc, final]):
            result = pipeline.run(vague)
        self.assertTrue(any(s.get("calc_nudge") for s in result["meta"]["steps"]))

    def test_invented_source_id_still_needs_review(self):
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        with mock.patch("core.model.chat", side_effect=[_final(quote, "general_kvg_info")]):
            result = pipeline.run("Selbstbehalt?")
        self.assertEqual(result["status"], "needs_review")

    def test_invented_calculator_input_asks_back(self):
        # Seen with hosted Apertus 70B: no bill amount given, model assumed CHF 10'000.
        question = "Ich habe mein Bein gebrochen, meine Franchise liegt bei 500 CHF"
        calc = {"role": "assistant", "content": None, "tool_calls": [{"id": "c3", "type": "function", "function": {
            "name": "calculate_cost_share", "arguments": '{"costs": 10000, "franchise": 500}'}}]}
        with mock.patch("core.model.chat", side_effect=[calc]):
            result = pipeline.run(question)
        self.assertEqual(result["status"], "clarify", result)
        self.assertIn("Rechnungsbetrag", result["answer"])
        self.assertNotIn("10", result["answer"])
        self.assertTrue(any(s.get("blocked") == ["costs"] for s in result["meta"]["steps"]))

    def test_stated_calculator_input_runs(self):
        question = "Rechnung 1'200 Franken, Franchise 500. Wie viel zahle ich?"
        self.assertEqual(pipeline._invented_inputs("calculate_cost_share", {"costs": 1200, "franchise": 500}, question), [])

    def test_invented_example_amount_gets_one_repair(self):
        # Seen with hosted Apertus 70B on case 03: a made-up example with CHF 150.
        quote = "Nach der Franchise bezahlen versicherte Personen einen Selbstbehalt von 10 Prozent der weiteren Kosten."
        source = store.search("Selbstbehalt", 1)[0]["id"]
        made_up = {"role": "assistant", "content": json.dumps({
            "action": "final", "status": "answered", "answer": "Zum Beispiel zahlen Sie CHF 150 Selbstbehalt.",
            "citations": [{"source": source, "quote": quote}], "language": "de"})}
        with mock.patch("core.model.chat", side_effect=[made_up, _final(quote, source)]) as chat:
            result = pipeline.run("Wie funktioniert der Selbstbehalt?")
        self.assertEqual(chat.call_count, 2)
        repair = [m["content"] for m in chat.call_args_list[1].args[0] if m["role"] == "user"][-1]
        self.assertIn("CHF 150", repair)  # the model is told which amount to drop
        self.assertEqual(result["status"], "answered", result)
        self.assertTrue(any(s.get("amount_repair") for s in result["meta"]["steps"]))

    def test_language_detection(self):
        for text, expected in {
            "Combien dois-je payer ?": "fr",
            "J'ai passé trois jours à l'hôpital, facture de 5000 francs, franchise 300. Combien dois-je payer ?": "fr",
            "Ma franchise ?": "fr",
            "Ich habe eine Rechnung über 1000 Franken. Wie viel muss ich zahlen?": "de",
            "Franchise 500": "de",
            "Was kostet eine Brille?": "de",
            "Quanto devo pagare per la fattura?": "it",
            "Vorrei parlare con una persona.": "it",
        }.items():
            with self.subTest(text=text):
                self.assertEqual(intents.language(text), expected)

    def test_backend_exception_is_error_not_crash(self):
        with mock.patch("core.model.chat", side_effect=ConnectionError("endpoint down")):
            result = pipeline.run("Selbstbehalt?")
        self.assertEqual(result["status"], "error")
        self.assertIn("endpoint down", result["answer"])


class DirectCalculationTest(unittest.TestCase):
    def test_invalid_franchise_is_asked_back_without_model(self):
        question = "Je suis resté deux jours à l'hôpital, facture de 2000 francs, franchise 1400. Combien dois-je payer ?"
        with mock.patch("core.model.chat") as chat:
            result = pipeline.run(question)
        self.assertEqual(chat.call_count, 0)
        self.assertEqual(result["status"], "clarify")
        self.assertIn("1400", result["answer"])
        self.assertIn("franchise", result["answer"])

    def test_french_hospital_case_falls_back_to_code_when_endpoint_fails(self):
        question = "Je suis resté deux jours à l'hôpital, facture de 2000 francs, franchise 1500. Combien dois-je payer ?"
        with mock.patch("core.model.chat", side_effect=ConnectionError("endpoint down")):
            result = pipeline.run(question)
        self.assertEqual(result["status"], "answered", result)
        self.assertTrue(result["verification"]["passed"])
        self.assertIn("1580", result["answer"].replace("'", ""))
        self.assertEqual(result["meta"]["answer_source"], "code")

    def _calc_then_final(self, arguments, costs, franchise, days):
        calc = {"role": "assistant", "content": None, "tool_calls": [{"id": "c9", "type": "function", "function": {
            "name": "calculate_cost_share", "arguments": json.dumps(arguments)}}]}
        explanation = cost_share(costs, franchise, hospital_days=days)["explanation"]
        source = "calc#" + "-".join(str(arguments.get(k, 0)) for k in ("costs", "franchise", "franchise_used", "selbstbehalt_used"))
        if arguments.get("hospital_days"):
            source += f"-h{arguments['hospital_days']}"
        final = {"role": "assistant", "content": json.dumps({
            "action": "final", "status": "answered", "answer": "Laut Rechner: " + explanation,
            "citations": [{"source": source, "quote": explanation}], "language": "de"})}
        return [calc, final]

    def test_apertus_calls_calculator_and_writes_answer(self):
        question = "Ich war 3 Tage im Spital, die Rechnung beträgt 2000 Franken, meine Franchise ist 300. Wie viel zahle ich?"
        replies = self._calc_then_final({"costs": 2000, "franchise": 300, "hospital_days": 3}, 2000, 300, 3)
        with mock.patch("core.model.chat", side_effect=replies) as chat:
            result = pipeline.run(question)
        self.assertEqual(chat.call_count, 2)
        self.assertEqual(result["status"], "answered", result)
        self.assertEqual(result["meta"]["answer_source"], "model")
        self.assertTrue(result["answer"].startswith("Laut Rechner"))
        self.assertIn("515", result["answer"])

    def test_apertus_dropping_hospital_days_falls_back_to_code(self):
        question = "Ich war 3 Tage im Spital, die Rechnung beträgt 2000 Franken, meine Franchise ist 300. Wie viel zahle ich?"
        replies = self._calc_then_final({"costs": 2000, "franchise": 300}, 2000, 300, 0)
        with mock.patch("core.model.chat", side_effect=replies):
            result = pipeline.run(question)
        self.assertEqual(result["meta"]["answer_source"], "code")
        self.assertIn("515", result["answer"])
        self.assertTrue(any(s.get("calc_mismatch") for s in result["meta"]["steps"]))


class FrenchAmountTest(unittest.TestCase):
    def test_space_as_thousands_separator(self):
        from core.verifier import amounts
        self.assertEqual(amounts("la franchise est de 1 000 CHF"), {1000.0})
        self.assertEqual(amounts("CHF 2\u202f500 et 1\u00a0500 francs"), {2500.0, 1500.0})
        self.assertEqual(amounts("CHF 1'200 und 370 Franken"), {1200.0, 370.0})


if __name__ == "__main__":
    unittest.main()


class ToolSchemaTest(unittest.TestCase):
    def test_every_parameter_has_a_description(self):
        """The CSCS endpoint answers 400 when a tool parameter has no description (tested 04.12.)."""
        from tools import registry

        for spec in registry.specs():
            function = spec.get("function", spec)
            self.assertTrue(function.get("description"), function["name"])
            for name, prop in function["parameters"].get("properties", {}).items():
                self.assertTrue(prop.get("description"), f"{function['name']}.{name}")
