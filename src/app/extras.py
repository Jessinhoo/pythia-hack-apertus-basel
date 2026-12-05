"""Small UI extras for the Streamlit demo, kept free of Streamlit so they can be tested.

- Off-topic card: a friendly "nice try" card with example questions instead of
  "no source found" (the question was outside the topic, not unanswered).
- Cost split: bar "you pay / the insurer pays" and the steps of the calculation,
  recomputed from the calculator arguments of the run (no amounts from the model).
- Translation of an answer into de/fr/it/en via Apertus (core.model only). A
  translation is shown only if every amount of the original is still in it.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

from core import model
from tools import calculator


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


# --- Example questions (clickable, they fill the question field) -----------------
EXAMPLES = {
    "de": (
        "Ich habe eine Rechnung über 1000 Franken und eine Franchise von 300. Was zahle ich?",
        "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
        "Wie hoch ist der Spitalbeitrag pro Tag?",
        # Swiss German on purpose: the challenge asks for dialect, and Apertus reads it (04.12.).
        "Ha e Rächnig vo 1000 Stutz übercho, mini Franchise isch 300. Wieviel mues ich zahle?",
    ),
    "fr": (
        "J'ai une facture de 1000 francs et une franchise de 300. Combien dois-je payer ?",
        "Quelle est la différence entre la franchise et la quote-part ?",
        "Combien coûte la contribution hospitalière par jour ?",
    ),
    "it": (
        "Ho una fattura di 1000 franchi e una franchigia di 300. Quanto devo pagare?",
        "Qual è la differenza tra franchigia e aliquota percentuale?",
        "Quanto costa il contributo ai costi ospedalieri al giorno?",
    ),
    "en": (
        "I have a bill of 1000 francs and a deductible of 300. How much do I pay?",
        "What is the difference between the deductible and the 10 % share?",
        "How much is the hospital contribution per day?",
    ),
}

# Portuguese and Albanian texts: not checked by native speakers (hackathon 05.12.2026).
EXAMPLES["pt"] = (
    "Tenho uma fatura de 1000 francos e uma franquia de 300. Quanto tenho de pagar?",
    "Qual é a diferença entre a franquia e a participação de 10 %?",
)
EXAMPLES["es"] = (
    "Tengo una factura de 1000 francos y una franquicia de 300. ¿Cuánto tengo que pagar?",
    "¿Cuál es la diferencia entre la franquicia y el copago del 10 %?",
)
EXAMPLES["sr"] = (
    "Imam račun od 1000 franaka i franšizu od 300. Koliko moram platiti?",
    "Koja je razlika između franšize i participacije od 10 %?",
)
EXAMPLES["sq"] = (
    "Kam një faturë prej 1000 frangash dhe franshizë 300. Sa duhet të paguaj?",
    "Cili është ndryshimi midis franshizës dhe pjesëmarrjes 10 %?",
)


def examples(language: str = "de") -> tuple[str, ...]:
    return EXAMPLES.get(language, EXAMPLES["de"])


# --- Off-topic card -----------------------------------------------------------------
OFF_TOPIC = {
    "de": {
        "tag": "Ausserhalb des Themas",
        "title": "Haha, guter Versuch!",
        "hint": "Da muss ich passen. Pythia beantwortet nur Fragen zu den Kosten in der Grundversicherung: "
                "Franchise, Selbstbehalt und Spitalbeitrag, und was Sie von einer Rechnung selber bezahlen.",
    },
    "fr": {
        "tag": "Hors sujet",
        "title": "Haha, bien essayé !",
        "hint": "Là, je dois passer. Pythia répond seulement aux questions sur les coûts de l'assurance de base : "
                "franchise, quote-part et contribution hospitalière, et ce que vous payez vous-même sur une facture.",
    },
    "it": {
        "tag": "Fuori tema",
        "title": "Haha, bel tentativo!",
        "hint": "Qui devo passare. Pythia risponde solo a domande sui costi dell'assicurazione di base: "
                "franchigia, aliquota percentuale e contributo ospedaliero, e quanto paga lei di una fattura.",
    },
    "en": {
        "tag": "Off topic",
        "title": "Haha, nice try!",
        "hint": "I have to pass on that. Pythia only answers questions about costs in basic health insurance: "
                "the deductible, the 10 % share and the hospital contribution, and what you pay yourself on a bill.",
    },
}

OFF_TOPIC["pt"] = {
    "tag": "Fora do tema",
    "title": "Haha, boa tentativa!",
    "hint": "Aqui tenho de passar. A Pythia só responde a perguntas sobre os custos do seguro de base: "
            "franquia, participação de 10 % e contribuição hospitalar, e o que paga de uma fatura.",
}
OFF_TOPIC["es"] = {
    "tag": "Fuera de tema",
    "title": "¡Jaja, buen intento!",
    "hint": "Aquí no puedo ayudar. Pythia solo responde sobre los costes del seguro básico: "
            "franquicia, copago del 10 % y contribución hospitalaria, y lo que paga usted de una factura.",
}
OFF_TOPIC["sr"] = {
    "tag": "Izvan teme",
    "title": "Haha, dobar pokušaj!",
    "hint": "Ovdje ne mogu pomoći. Pythia odgovara samo na troškove osnovnog osiguranja: "
            "franšiza, participacija od 10 % i doprinos za bolnicu, i koliko sami plaćate od računa.",
}
OFF_TOPIC["sq"] = {
    "tag": "Jashtë temës",
    "title": "Haha, përpjekje e mirë!",
    "hint": "Këtu nuk mund të ndihmoj. Pythia përgjigjet vetëm për kostot e sigurimit bazë: "
            "franshiza, pjesëmarrja 10 % dhe kontributi për spitalin, dhe sa paguani vetë nga një faturë.",
}


def off_topic_html(language: str) -> str:
    """Card for questions outside the topic: no 'no source' tag, no sources box.
    The example questions are rendered as buttons right below (Streamlit widgets)."""
    text = OFF_TOPIC.get(language, OFF_TOPIC["de"])
    return (
        '<article class="py-card app-answer app-offtopic">'
        f'<span class="py-tag">{esc(text["tag"])}</span>'
        f'<h2 class="app-offtopic__title">{esc(text["title"])}</h2>'
        f'<p class="app-offtopic__hint">{esc(text["hint"])}</p>'
        "</article>"
    )


# --- Cost split ------------------------------------------------------------------------
_CALC_ARGS = ("costs", "franchise", "franchise_used", "selbstbehalt_used", "person", "hospital_days")


def calculation(result: dict[str, Any]) -> dict[str, Any] | None:
    """The calculator result behind an answer, recomputed from the run's last successful
    calculate_cost_share call; None if the answer is not a confirmed calculation."""
    if result.get("status") != "answered":
        return None
    if not any(str(c.get("source", "")).startswith("calc#") for c in result.get("citations", [])):
        return None
    for step in reversed(result.get("meta", {}).get("steps", [])):
        if step.get("tool") != "calculate_cost_share" or not step.get("ok"):
            continue
        arguments = step.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                return None
        if not isinstance(arguments, dict):
            return None
        try:
            return calculator.cost_share(**{k: v for k, v in arguments.items() if k in _CALC_ARGS})
        except (TypeError, ValueError):
            return None
    return None


def chf(value: float) -> str:
    """CHF 1'234.50 / CHF 300 (Swiss thousands separator)."""
    whole, cents = f"{float(value):.2f}".split(".")
    whole = f"{int(whole):,}".replace(",", "'")
    return f"CHF {whole}" if cents == "00" else f"CHF {whole}.{cents}"


# Labels of the cost bar and the calculation steps, in the language of the question (audit A05).
CALC_TEXT = {
    "de": {
        "aria": "Aufteilung der Rechnung: Sie zahlen {you}, die Versicherung zahlt {insurer}.",
        "you": "Sie zahlen", "insurer": "Versicherung", "summary": "So rechne ich",
        "bill": "Rechnung: {costs}.",
        "franchise": "Zuerst zahlen Sie die Franchise, soweit sie noch offen ist: {part}.",
        "selbstbehalt": "Vom Rest ({rest}) zahlen Sie 10 % Selbstbehalt: {part} (höchstens CHF 700 im Jahr, Kinder CHF 350).",
        "hospital": "Dazu kommt der Spitalbeitrag: {part}.",
        "total": "Total für Sie: {you}. Die Versicherung übernimmt {insurer}.",
    },
    "fr": {
        "aria": "Répartition de la facture : vous payez {you}, l'assurance paie {insurer}.",
        "you": "Vous payez", "insurer": "Assurance", "summary": "Voici mon calcul",
        "bill": "Facture : {costs}.",
        "franchise": "Vous payez d'abord la franchise, dans la mesure où elle n'est pas encore atteinte : {part}.",
        "selbstbehalt": "Sur le reste ({rest}), vous payez 10 % de quote-part : {part} (au maximum CHF 700 par an, enfants CHF 350).",
        "hospital": "S'y ajoute la contribution aux frais de séjour hospitalier : {part}.",
        "total": "Total à votre charge : {you}. L'assurance prend en charge {insurer}.",
    },
    "it": {
        "aria": "Ripartizione della fattura: lei paga {you}, l'assicurazione paga {insurer}.",
        "you": "Lei paga", "insurer": "Assicurazione", "summary": "Ecco il mio calcolo",
        "bill": "Fattura: {costs}.",
        "franchise": "Prima paga la franchigia, nella misura in cui non è ancora raggiunta: {part}.",
        "selbstbehalt": "Sul resto ({rest}) paga il 10 % di aliquota percentuale: {part} (al massimo CHF 700 all'anno, bambini CHF 350).",
        "hospital": "A ciò si aggiunge il contributo ai costi di degenza ospedaliera: {part}.",
        "total": "Totale a suo carico: {you}. L'assicurazione assume {insurer}.",
    },
    "en": {
        "aria": "Split of the bill: you pay {you}, the insurance pays {insurer}.",
        "you": "You pay", "insurer": "Insurance", "summary": "How I calculate",
        "bill": "Bill: {costs}.",
        "franchise": "First you pay the deductible (Franchise), as far as it is still open: {part}.",
        "selbstbehalt": "Of the rest ({rest}) you pay 10 % co-payment (Selbstbehalt): {part} (at most CHF 700 a year, children CHF 350).",
        "hospital": "Plus the hospital contribution: {part}.",
        "total": "Total for you: {you}. The insurance covers {insurer}.",
    },
}

CALC_TEXT["pt"] = {
    "aria": "Repartição da fatura: paga {you}, o seguro paga {insurer}.",
    "you": "Paga", "insurer": "Seguro", "summary": "Como calculo",
    "bill": "Fatura: {costs}.",
    "franchise": "Primeiro paga a franquia, na medida em que ainda está em aberto: {part}.",
    "selbstbehalt": "Do resto ({rest}) paga 10 % de participação: {part} (no máximo CHF 700 por ano, crianças CHF 350).",
    "hospital": "Acresce a contribuição hospitalar: {part}.",
    "total": "Total a seu cargo: {you}. O seguro assume {insurer}.",
}
CALC_TEXT["es"] = {
    "aria": "Reparto de la factura: usted paga {you}, el seguro paga {insurer}.",
    "you": "Usted paga", "insurer": "Seguro", "summary": "Cómo lo calculo",
    "bill": "Factura: {costs}.",
    "franchise": "Primero paga la franquicia, en la medida en que siga abierta: {part}.",
    "selbstbehalt": "Del resto ({rest}) paga un copago del 10 %: {part} (como máximo CHF 700 al año, niños CHF 350).",
    "hospital": "Se añade la contribución hospitalaria: {part}.",
    "total": "Total a su cargo: {you}. El seguro asume {insurer}.",
}
CALC_TEXT["sr"] = {
    "aria": "Podjela računa: Vi plaćate {you}, osiguranje plaća {insurer}.",
    "you": "Vi plaćate", "insurer": "Osiguranje", "summary": "Kako računam",
    "bill": "Račun: {costs}.",
    "franchise": "Prvo plaćate franšizu, koliko je još otvoreno: {part}.",
    "selbstbehalt": "Od ostatka ({rest}) plaćate 10 % participacije: {part} (najviše CHF 700 godišnje, djeca CHF 350).",
    "hospital": "Dodaje se doprinos za bolnicu: {part}.",
    "total": "Ukupno za Vas: {you}. Osiguranje preuzima {insurer}.",
}
CALC_TEXT["sq"] = {
    "aria": "Ndarja e faturës: ju paguani {you}, sigurimi paguan {insurer}.",
    "you": "Ju paguani", "insurer": "Sigurimi", "summary": "Si e llogaris",
    "bill": "Fatura: {costs}.",
    "franchise": "Së pari paguani franshizën, për aq sa është ende e hapur: {part}.",
    "selbstbehalt": "Nga pjesa tjetër ({rest}) paguani 10 % pjesëmarrje: {part} (maksimumi CHF 700 në vit, fëmijët CHF 350).",
    "hospital": "Shtohet kontributi për spitalin: {part}.",
    "total": "Totali për ju: {you}. Sigurimi mbulon {insurer}.",
}


def _calc_text(language: str) -> dict[str, str]:
    return CALC_TEXT.get(language, CALC_TEXT["de"])


def cost_bar_html(calc: dict[str, Any], language: str = "de") -> str:
    """Bar 'Sie zahlen' vs. 'Die Versicherung zahlt', widths in % of the bill."""
    text = _calc_text(language)
    customer, insurer = calc["customer_total"], calc["insurer_total"]
    total = customer + insurer
    if total <= 0:
        return ""
    share = round(customer / total * 100)
    share = min(max(share, 2 if customer else 0), 100 if not insurer else 98)  # both parts stay visible
    label = text["aria"].format(you=chf(customer), insurer=chf(insurer))
    return (
        f'<figure class="app-split" role="img" aria-label="{esc(label)}">'
        '<div class="app-split__bar" aria-hidden="true">'
        f'<span class="app-split__you" style="width:{share}%"></span>'
        f'<span class="app-split__insurer" style="width:{100 - share}%"></span>'
        "</div>"
        '<figcaption class="app-split__legend">'
        f'<span><i class="app-split__dot app-split__dot--you"></i>{esc(text["you"])} <strong>{esc(chf(customer))}</strong></span>'
        f'<span><i class="app-split__dot app-split__dot--insurer"></i>{esc(text["insurer"])} <strong>{esc(chf(insurer))}</strong></span>'
        "</figcaption></figure>"
    )


def steps(calc: dict[str, Any], language: str = "de") -> list[str]:
    """The calculation as short sentences, in the order the law applies it."""
    text = _calc_text(language)
    lines = [text["bill"].format(costs=chf(calc["costs"]))]
    lines.append(text["franchise"].format(part=chf(calc["franchise_part"])))
    above = calc["costs"] - calc["franchise_part"]
    if above > 0:
        lines.append(text["selbstbehalt"].format(rest=chf(above), part=chf(calc["selbstbehalt_part"])))
    if calc["spitalbeitrag_part"]:
        lines.append(text["hospital"].format(part=chf(calc["spitalbeitrag_part"])))
    lines.append(text["total"].format(you=chf(calc["customer_total"]), insurer=chf(calc["insurer_total"])))
    return lines


def steps_html(calc: dict[str, Any], language: str = "de") -> str:
    items = "".join(f"<li>{esc(line)}</li>" for line in steps(calc, language))
    return (
        f'<details class="app-steps"><summary>{esc(_calc_text(language)["summary"])}</summary>'
        f"<ol>{items}</ol></details>"
    )


# --- Translation via Apertus ---------------------------------------------------------------
LANGUAGES = {"de": "Deutsch", "fr": "Français", "it": "Italiano", "en": "English", "pt": "Português", "sq": "Shqip",
             "sr": "BHS", "es": "Español"}
_LANGUAGE_NAMES = {"de": "German", "fr": "French", "it": "Italian", "en": "English", "pt": "Portuguese",
                   "sq": "Albanian", "sr": "Serbian/Bosnian/Croatian (Latin script)", "es": "Spanish"}
_NUMBER = re.compile(r"\d(?:[\d'’]|[.,](?=\d))*")


def _numbers(text: str) -> list[str]:
    """All numbers as normalised values: 1'000.50 = 1,000.50 and 12,50 = 12.50, so formats may differ."""
    values = []
    for raw in _NUMBER.findall(text):
        number = re.sub(r"[’']", "", raw)
        if "," in number and "." in number or re.fullmatch(r"\d{1,3}(?:,\d{3})+", number):
            number = number.replace(",", "")  # English thousands separator
        number = number.replace(",", ".")
        try:
            values.append(f"{float(number):.2f}")
        except ValueError:
            values.append(number)
    return sorted(values)


def translate(text: str, target: str) -> str | None:
    """Translate an answer with Apertus. None if the call fails or an amount changed:
    a translated answer must never show different numbers than the verified original."""
    if target not in _LANGUAGE_NAMES:
        return None
    messages = [
        {"role": "system", "content": (
            f"Translate the user's text into {_LANGUAGE_NAMES[target]}. Swiss health insurance context: "
            "keep every number and every CHF amount exactly as written, keep the terms Franchise/franchise/"
            "franchigia, Selbstbehalt/quote-part/aliquota percentuale accurate. Output only the translation."
        )},
        {"role": "user", "content": text},
    ]
    try:
        reply = model.chat(messages, temperature=0)
    except Exception:  # noqa: BLE001 - a failed translation only hides the translation
        return None
    translated = str(reply.get("content") or "").strip()
    if not translated or _numbers(translated) != _numbers(text):
        return None
    return translated
