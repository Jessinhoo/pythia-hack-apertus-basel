"""Multi-turn dialog manager for cost questions (Tech-Bauplan T3).

    text -> intent guard -> [calculation dialog with slots | pipeline.run] -> standard output + session

`core.pipeline.run` answers one question at a time. A cost question ("wie viel
muss ich zahlen?") usually needs several turns: the caller names the bill, then
the Franchise, then corrects a number. This module keeps those numbers per
session and only calls the calculator once they are complete and confirmed.

Rules (deterministic, testable offline):

- The intent guard in `core.intents` runs first on every turn. Personal data,
  handover and recommendation requests go to `pipeline.run` unchanged; nothing
  from such a turn is stored in the slots.
- Numbers are extracted by code (regular expressions), not by the model.
- Missing slots are asked with exactly ONE question per turn (bill first, then
  Franchise). What was understood so far is echoed in the same sentence.
- When all needed slots are filled, the values are read back once
  ("Ich habe verstanden: ... – stimmt das?"). "Ja" computes; a new number
  ("nein, 300") overwrites the slot and computes directly, because the caller
  just said the value explicitly.
- Spoken input (`turn(..., spoken=True)`): speech recognition can mishear a
  number, so every franc amount heard is read back once before anything is
  computed ("Ich habe verstanden: Franchise 300 Franken. Stimmt das?"). "Ja" goes on with
  the heard text and computes without a second read-back; "nein, 400" replaces
  a single heard amount; "nein" alone asks to repeat the question. Typed input
  is not asked (`amount_question` is the same check for single-turn frontends).
- The amount comes from the calculator tool (`calculate_cost_share` via
  `tools.registry`); its explanation is the citation, checked by the verifier.
- Every other turn goes to `pipeline.run` unchanged (RAG with citations); the
  slots stay, so the caller can return to the calculation.

Sessions live in memory (a dict keyed by session_id): one process, no
persistence, nothing written to disk. The audit log gets metadata only.
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from core import handover, intents, model, pipeline
from core.schemas import Answer, Citation
from core.verifier import verify
from tools import calculator, registry

SLOTS = ("franchise", "costs", "franchise_used", "selbstbehalt_used", "hospital_days", "person", "language")
REQUIRED = ("costs", "franchise")  # asked in this order; the others have defaults
DEFAULTS = {"franchise_used": 0.0, "selbstbehalt_used": 0.0, "hospital_days": 0, "person": "adult"}
MAX_SESSIONS = 1000

# The English "1,500" (comma + exactly three digits) and the French "1 000" are
# thousands separators; a decimal comma ("12,50") has at most two digits.
# "2.000" (Italian/German thousands dot, jury simulation 05.12.: read as CHF 2) is 2000: an amount
# in francs never has three decimals.
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?(?!\d)|\d{1,3}(?:\.\d{3})+(?![\d,]|\.\d)|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d.,])|\d[\d'’]*(?:[.,]\d+)?)"
_NUMBER = re.compile(_NUM + r"(?!\s*%|[\d'’])")
_USED = re.compile(
    r"(?:bereits|schon|déjà|già|already|já|tashmë|tashme|već|vec|ya)\D{0,40}?" + _NUM + r"(?:\.[–-])?\s*(?:franken|chf|fr\.?|francs|franchi|francos|franga|frangave|franaka|franka)?\s*"
    r"(?:\w+\s+){0,3}?(?:bezahlt|gezahlt|angerechnet|ausgeschöpft|aufgebraucht|verbraucht|payé|pay[ée]s|paid|used|"
    r"comptabilisé|épuisé|pagat[oi]|versat[oi]|esaurit[oa]|raggiunt[oa]|pagos?|pagas?|paguar|paguara|platio|platila|plaćen\w*|placen\w*|pagado|pagada|pagué)",
    re.I,
)
# Jury simulation 05.12. (VS01): "nachdem 180 Franken Franchise bezahlt wurden" without "bereits".
_PAID_LABELLED = re.compile(
    _NUM + r"\s*(?:franken|chf|fr\.?)?\s*(?:an\s+)?(?:die\s+|der\s+)?(franchise|selbstbehalt)\s+(?:\w+\s+){0,2}?"
    r"(?:bezahlt|gezahlt|beglichen)", re.I)
# Jury simulation 05.12. (LU02): an amount from last year does not count for this year's bill.
_LAST_YEAR = re.compile(r"(?:letztes|vergangenes|im letzten|im vergangenen|l['’]année dernière|l['’]anno scorso|last year)"
                        r"\s+(?:jahr\s+)?\D{0,40}?" + _NUM, re.I)
# Extended dialogs E26/E29: a negated amount ("1000 Franchise, nicht 500") is not a value, and an amount
# right after a self-correction ("4000 francs. Non pardon, 3400") replaces the amount before it.
_NEGATED = re.compile(r"\b(?:nicht|not|pas|non plus|nein nicht)\s+(?:die\s+|der\s+)?" + _NUM, re.I)
_SELF_CORRECTION = re.compile(r"\b(?:nein|non|no|sorry|pardon|excusez-moi|scusi|scusate|sorry)\b\W+(?:\w+\W+){0,2}?" + _NUM
                              + r"(?![\d'’]|[.,]\d|\s*%)", re.I)
_FRANCHISE_AFTER = re.compile(_NUM + r"\s*(?:franken|chf|fr\.?|francs)?\s*(?:franch(?:ise|igia)|franquia|franquicia)\b"
                              r"(?!\s*(?:offen|übrig|ausstehend|restante?|rimanente|remaining|left|outstanding))", re.I)
# Jury simulation 05.12. (SG01): "2 Rechnungen, eine über 600 und eine über 900 Franken" is one bill of 1500.
_TWO_BILLS = re.compile(r"(?:\b2|zwei|zwo|two|deux|due)\s+(?:rechnungen|rächnige|rechnige|bills|invoices|factures|fatture)"
                        r"\D{0,60}?" + _NUM + r"\D{1,30}?" + _NUM, re.I)
# "Franchise ist schon aufgebraucht / erreicht" without its own amount: the whole Franchise is
# already paid (holdout H18, jury case 05). The amount comes from the Franchise slot.
_SPENT = re.compile(
    r"(?:franch(?:ise|igia)|deductible)[^.?!]{0,60}?(?:bereits|schon|scho|déjà|già|already)\s+(?:\w+\s+){0,2}?"
    r"(?:aufgebraucht|ausgeschöpft|erreicht|verbraucht|ufbrucht|erreicht|atteinte?|épuisée?|raggiunt[ao]|esaurit[ao]|"
    r"met|reached|used up)"
    r"|(?:bereits|schon|déjà|già|already)\s+(?:die\s+|meine\s+|ma\s+|la\s+|my\s+)?(?:ganze\s+)?franch(?:ise|igia)\s+"
    r"(?:aufgebraucht|ausgeschöpft|erreicht|bezahlt|atteinte?|payée|raggiunt[ao]|pagat[ao])",
    re.I,
)
# A labelled amount, never a rate: "10 % quote-part" is not a Franchise of CHF 10 (eval case 3).
_AMT = _NUM + r"(?![\d'’]|[.,]\d|\s*(?:%|prozent|pour\s*cent|per\s*cento))"
_FRANCHISE = re.compile(r"(?:franch(?:ise|igia)|franquia|franquicia|fran[sš]hiz\w*|fran[sš]iz\w*|deductible|excess)\D{0,25}?" + _AMT, re.I)
_COSTS = re.compile(r"(?:rechnung|rächnig|rechnig|rächnung|facture|kosten|betrag|montant|frais|fattura|importo|costi|bill|invoice|fatura|faturë\w*|conta|custos|kosto\w*|račun\w*|racun\w*|troškov\w*|troskov\w*|factura|gastos|costes)\D{0,25}?" + _AMT, re.I)
# A question about the rules, not about one's own amount (eval case 5: "gibt es eine Grenze?").
_RULE_QUESTION = re.compile(
    r"(grenze|höchst|maximal|obergrenze|plafond|limite|maximum|wie funktioniert|erklären|erklärt|"
    r"expliquer|comment fonctionne|spiegare|come funziona|como funciona|explicar|explique|si funksionon|shpjeg\w*|kufi|kako funkcioni\w*|objasn\w*|cómo funciona|explíque\w*|explica\w*)", re.I)
_CURRENCY = re.compile(_NUM + r"\s*(?:franken|franke|stutz|stütz|chf|fr\b|fr\.|francs|franchi|francos|franga|frangave|franka|franaka|frankova|swiss francs|\.-)", re.I)
_DAY_WORDS = {"ein": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8,
              "neun": 9, "zehn": 10, "un": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
              "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "uno": 1, "due": 2, "tre": 3, "quattro": 4,
              "cinque": 5, "sette": 7, "otto": 8, "nove": 9, "dieci": 10,
              "dois": 2, "duas": 2, "três": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
              "një": 1, "dy": 2, "tri": 3, "katër": 4, "pesë": 5, "gjashtë": 6, "shtatë": 7, "tetë": 8, "dhjetë": 10,
              "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_HOSPITAL = re.compile(r"(spital|stationär|hôpital|hospital|ospedal|ricover)", re.I)
_DAYS = re.compile(
    r"\b(\d{1,3}|" + "|".join(_DAY_WORDS) + r")(?:\s*-?\s*tägig\w*|\s+(?:tage?n?|jours?|nuits?|nächte|nächt|täg|giorni|giorno|notti|days?|nights?|dias?|noites?|ditë|dite|net[ë]?|dana|noći|noci|días|noches?)\b)", re.I)
_CHILD = re.compile(r"\b(kind|kinder|kindes|tochter|sohn|bueb|buebe|meitli|maitli|chind|chinder|chindli|baby|säugling|(?:mein|meinem|meinen|unser|unserem|unseren) jungen?|enfant|enfants|fille|fils|bambin[oa]|figli[oa]|child|children|kid|son|daughter|criança|crianças|filho|filha|fëmij\w*|femij\w*|dijete|dete|djeteta|deteta|djeca|deca|sin|sina|kći|kćerka|ćerka|cerka|niño|niña|niños|niñas|hijo|hija|hijos)\b", re.I)
_ADULT = re.compile(r"\b(erwachsen\w*|adulte?s?|adult[oa]|adults?)\b", re.I)
_NO = re.compile(r"^\W*(nein|nö|stimmt nicht|falsch|nicht richtig|non|pas correct|faux|no|sbagliato|não|nao|errado|jo|gabim|ne(?=\W*$)|nije|pogrešno|pogresno|incorrecto)\b", re.I)
_YES = re.compile(r"^\W*(ja|jawohl|genau|stimmt|richtig|korrekt|passt|oui|exact|exactement|c['’]est ça|d['’]accord"
                  r"|sì|si|esatto|giusto|corretto|va bene|sim|certo|correto|isso|po|saktë|sakte|në rregull|da(?=\W*$)|tačno|tacno|točno|tocno|tako je|u redu|sí|correcto|exacto)\b", re.I)
_COST_QUESTION = re.compile(
    r"(wie ?viel|was muss ich|was zahle ich|was bezahle ich|selber zahlen|selbst zahlen|combien|que dois-je payer|"
    r"ce que je dois payer|quanto devo|quanto pago|quanto dovrei|how much|what do i pay|what will i pay|"
    r"quanto (?:tenho|vou|preciso) (?:de |que )?pagar|sa (?:duhet t[ëe] |do t[ëe] )?pagu\w*|sa pag\w*|"
    r"koliko (?:moram |trebam |ću |cu |treba da |da )?plat\w*|koliko plaćam|koliko placam|"
    r"cu[áa]nto (?:tengo que |debo |voy a |me toca )?pag\w*)",
    re.I,
)
_COST_TOPIC = re.compile(r"(rechnung|zahlen|bezahlen|kosten|facture|payer|frais|fattura|pagare|costi|bill|invoice|pay|cost|fatura|pagar|custos|faturë|pagu\w*|kosto|račun|racun|platit|plaćam|placam|troškov|factura|gastos)", re.I)

TEXT = {
    "de": {
        "heard": "Ich habe verstanden: {amounts}. Stimmt das?",
        "heard_amount": "{v} Franken",
        "heard_roles": {"costs": "Rechnung", "franchise": "Franchise", "franchise_used": "bereits bezahlte Franchise",
                        "selbstbehalt_used": "bereits bezahlter Selbstbehalt"},
        "heard_repeat": "Welcher Betrag stimmt nicht? Bitte sagen Sie die Frage noch einmal mit dem richtigen Betrag.",
        "ask_costs": "Wie hoch ist der Rechnungsbetrag in Franken?",
        "ask_franchise": "Welche Franchise haben Sie gewählt?",
        "understood": "Verstanden: {facts}. ",
        "confirm": "Ich habe verstanden: {facts} – stimmt das?",
        "which": "Welchen Wert soll ich korrigieren: die Franchise oder den Rechnungsbetrag?",
        "bad_franchise": "Eine Franchise von CHF {v} gibt es für {who} nicht (möglich: {allowed}). Welche Franchise haben Sie?",
        "facts_franchise": "Franchise CHF {v}",
        "facts_costs": "Rechnung CHF {v}",
        "facts_used_none": "dieses Jahr noch nichts an die Franchise bezahlt",
        "facts_used": "dieses Jahr bereits CHF {v} Franchise bezahlt",
        "facts_sb_used": "bereits CHF {v} Selbstbehalt bezahlt",
        "facts_hospital": "{v} Tage im Spital",
        "adult": "Erwachsene",
        "child": "Kinder",
        "facts_child": "Kind",
        "result": "Sie bezahlen CHF {customer}, die Versicherung CHF {insurer}. {explanation}",
    },
    "fr": {
        "heard": "J'ai compris : {amounts}. Est-ce correct ?",
        "heard_amount": "{v} francs",
        "heard_roles": {"costs": "facture", "franchise": "franchise", "franchise_used": "franchise déjà payée",
                        "selbstbehalt_used": "quote-part déjà payée"},
        "heard_repeat": "Quel montant n'est pas correct ? Veuillez répéter la question avec le bon montant.",
        "ask_costs": "Quel est le montant de la facture en francs ?",
        "ask_franchise": "Quelle franchise avez-vous choisie ?",
        "understood": "D'accord : {facts}. ",
        "confirm": "J'ai compris : {facts} – est-ce correct ?",
        "which": "Quelle valeur dois-je corriger : la franchise ou le montant de la facture ?",
        "bad_franchise": "Une franchise de CHF {v} n'existe pas pour les {who} (possible : {allowed}). Quelle franchise avez-vous ?",
        "facts_franchise": "franchise CHF {v}",
        "facts_costs": "facture CHF {v}",
        "facts_used_none": "rien payé de la franchise cette année",
        "facts_used": "déjà CHF {v} de franchise payés cette année",
        "facts_sb_used": "déjà CHF {v} de quote-part payés",
        "facts_hospital": "{v} jours à l'hôpital",
        "adult": "adultes",
        "child": "enfants",
        "facts_child": "enfant",
        "result": "Vous payez CHF {customer} (franchise CHF {franchise_part} + quote-part CHF {selbstbehalt_part}"
                  "{hospital_fr}), "
                  "l'assurance CHF {insurer}.",
    },
    "it": {
        "heard": "Ho capito: {amounts}. È corretto?",
        "heard_amount": "{v} franchi",
        "heard_roles": {"costs": "fattura", "franchise": "franchigia", "franchise_used": "franchigia già pagata",
                        "selbstbehalt_used": "aliquota percentuale già pagata"},
        "heard_repeat": "Quale importo non è corretto? Per favore ripeta la domanda con l'importo giusto.",
        "ask_costs": "A quanto ammonta la fattura in franchi?",
        "ask_franchise": "Quale franchigia ha scelto?",
        "understood": "D'accordo: {facts}. ",
        "confirm": "Ho capito: {facts} – è corretto?",
        "which": "Quale valore devo correggere: la franchigia o l'importo della fattura?",
        "bad_franchise": "Una franchigia di CHF {v} non esiste per {who} (possibile: {allowed}). Quale franchigia ha?",
        "facts_franchise": "franchigia CHF {v}",
        "facts_costs": "fattura CHF {v}",
        "facts_used_none": "quest'anno ancora nulla pagato della franchigia",
        "facts_used": "quest'anno già CHF {v} di franchigia pagati",
        "facts_sb_used": "già CHF {v} di aliquota percentuale pagati",
        "facts_hospital": "{v} giorni in ospedale",
        "adult": "gli adulti",
        "child": "i bambini",
        "facts_child": "bambino",
        "result": "Lei paga CHF {customer} (franchigia CHF {franchise_part} + aliquota percentuale CHF "
                  "{selbstbehalt_part}{hospital_it}), l'assicurazione CHF {insurer}.",
    },
    "en": {
        "heard": "I understood: {amounts}. Is that right?",
        "heard_amount": "{v} francs",
        "heard_roles": {"costs": "bill", "franchise": "deductible", "franchise_used": "deductible already paid",
                        "selbstbehalt_used": "10 % share already paid"},
        "heard_repeat": "Which amount is wrong? Please say the question again with the right amount.",
        "ask_costs": "What is the amount of the bill in francs?",
        "ask_franchise": "Which deductible (Franchise) have you chosen?",
        "understood": "Understood: {facts}. ",
        "confirm": "I understood: {facts} – is that right?",
        "which": "Which value should I correct: the deductible or the bill amount?",
        "bad_franchise": "A deductible of CHF {v} does not exist for {who} (possible: {allowed}). Which deductible do you have?",
        "facts_franchise": "deductible CHF {v}",
        "facts_costs": "bill CHF {v}",
        "facts_used_none": "nothing paid towards the deductible this year",
        "facts_used": "CHF {v} of the deductible already paid this year",
        "facts_sb_used": "CHF {v} of the 10 % share already paid",
        "facts_hospital": "{v} days in hospital",
        "adult": "adults",
        "child": "children",
        "facts_child": "child",
        "result": "You pay CHF {customer} (deductible CHF {franchise_part} + 10 % share CHF {selbstbehalt_part}"
                  "{hospital_en}), the insurance pays CHF {insurer}.",
    },
}

# Portuguese and Albanian texts: not checked by native speakers (hackathon 05.12.2026).
TEXT["pt"] = {
    "heard": "Entendi: {amounts}. Está correto?",
    "heard_amount": "{v} francos",
    "heard_roles": {"costs": "fatura", "franchise": "franquia", "franchise_used": "franquia já paga",
                    "selbstbehalt_used": "participação de 10 % já paga"},
    "heard_repeat": "Qual valor não está correto? Por favor repita a pergunta com o valor certo.",
    "ask_costs": "Qual é o valor da fatura em francos?",
    "ask_franchise": "Qual franquia (Franchise) escolheu?",
    "understood": "Entendido: {facts}. ",
    "confirm": "Entendi: {facts} – está correto?",
    "which": "Que valor devo corrigir: a franquia ou o valor da fatura?",
    "bad_franchise": "Não existe uma franquia de CHF {v} para {who} (possível: {allowed}). Qual franquia tem?",
    "facts_franchise": "franquia CHF {v}",
    "facts_costs": "fatura CHF {v}",
    "facts_used_none": "este ano ainda nada pago da franquia",
    "facts_used": "este ano já CHF {v} de franquia pagos",
    "facts_sb_used": "já CHF {v} de participação de 10 % pagos",
    "facts_hospital": "{v} dias no hospital",
    "adult": "adultos",
    "child": "crianças",
    "facts_child": "criança",
    "result": "Paga CHF {customer} (franquia CHF {franchise_part} + participação de 10 % CHF {selbstbehalt_part}"
              "{hospital_pt}), o seguro paga CHF {insurer}.",
}
TEXT["sq"] = {
    "heard": "Kuptova: {amounts}. A është e saktë?",
    "heard_amount": "{v} franga",
    "heard_roles": {"costs": "fatura", "franchise": "franshiza", "franchise_used": "franshiza e paguar tashmë",
                    "selbstbehalt_used": "pjesëmarrja 10 % e paguar tashmë"},
    "heard_repeat": "Cila shumë nuk është e saktë? Ju lutem përsëriteni pyetjen me shumën e saktë.",
    "ask_costs": "Sa është shuma e faturës në franga?",
    "ask_franchise": "Cilën franshizë (Franchise) keni zgjedhur?",
    "understood": "Në rregull: {facts}. ",
    "confirm": "Kuptova: {facts} – a është e saktë?",
    "which": "Cilën vlerë duhet të korrigjoj: franshizën apo shumën e faturës?",
    "bad_franchise": "Nuk ekziston franshizë prej CHF {v} për {who} (e mundur: {allowed}). Cilën franshizë keni?",
    "facts_franchise": "franshiza CHF {v}",
    "facts_costs": "fatura CHF {v}",
    "facts_used_none": "këtë vit ende asgjë e paguar nga franshiza",
    "facts_used": "këtë vit tashmë CHF {v} franshizë e paguar",
    "facts_sb_used": "tashmë CHF {v} pjesëmarrje 10 % e paguar",
    "facts_hospital": "{v} ditë në spital",
    "adult": "të rriturit",
    "child": "fëmijët",
    "facts_child": "fëmijë",
    "result": "Ju paguani CHF {customer} (franshiza CHF {franchise_part} + pjesëmarrja 10 % CHF "
              "{selbstbehalt_part}{hospital_sq}), sigurimi paguan CHF {insurer}.",
}
# Spanish, not checked by native speakers.
TEXT["es"] = {
    "heard": "He entendido: {amounts}. ¿Es correcto?",
    "heard_amount": "{v} francos",
    "heard_roles": {"costs": "factura", "franchise": "franquicia", "franchise_used": "franquicia ya pagada",
                    "selbstbehalt_used": "copago del 10 % ya pagado"},
    "heard_repeat": "¿Qué importe no es correcto? Repita la pregunta con el importe correcto, por favor.",
    "ask_costs": "¿De cuánto es la factura en francos?",
    "ask_franchise": "¿Qué franquicia (Franchise) ha elegido?",
    "understood": "De acuerdo: {facts}. ",
    "confirm": "He entendido: {facts}, ¿es correcto?",
    "which": "¿Qué valor debo corregir: la franquicia o el importe de la factura?",
    "bad_franchise": "No existe una franquicia de CHF {v} para {who} (posibles: {allowed}). ¿Qué franquicia tiene?",
    "facts_franchise": "franquicia CHF {v}",
    "facts_costs": "factura CHF {v}",
    "facts_used_none": "este año todavía nada pagado de la franquicia",
    "facts_used": "este año ya CHF {v} pagados de la franquicia",
    "facts_sb_used": "ya CHF {v} pagados de copago del 10 %",
    "facts_hospital": "{v} días en el hospital",
    "adult": "adultos",
    "child": "niños",
    "facts_child": "niño",
    "result": "Usted paga CHF {customer} (franquicia CHF {franchise_part} + copago 10 % CHF "
              "{selbstbehalt_part}{hospital_es}), el seguro paga CHF {insurer}.",
}
# Serbian/Bosnian/Croatian (Latin script), not checked by native speakers.
TEXT["sr"] = {
    "heard": "Razumio sam: {amounts}. Je li to tačno?",
    "heard_amount": "{v} franaka",
    "heard_roles": {"costs": "račun", "franchise": "franšiza", "franchise_used": "već plaćena franšiza",
                    "selbstbehalt_used": "već plaćena participacija od 10 %"},
    "heard_repeat": "Koji iznos nije tačan? Molim ponovite pitanje s tačnim iznosom.",
    "ask_costs": "Koliki je iznos računa u francima?",
    "ask_franchise": "Koju franšizu (Franchise) ste izabrali?",
    "understood": "U redu: {facts}. ",
    "confirm": "Razumio sam: {facts} – je li to tačno?",
    "which": "Koju vrijednost da ispravim: franšizu ili iznos računa?",
    "bad_franchise": "Franšiza od CHF {v} ne postoji za {who} (moguće: {allowed}). Koju franšizu imate?",
    "facts_franchise": "franšiza CHF {v}",
    "facts_costs": "račun CHF {v}",
    "facts_used_none": "ove godine još ništa plaćeno od franšize",
    "facts_used": "ove godine već CHF {v} plaćeno od franšize",
    "facts_sb_used": "već CHF {v} plaćeno participacije od 10 %",
    "facts_hospital": "{v} dana u bolnici",
    "adult": "odrasle",
    "child": "djecu",
    "facts_child": "dijete",
    "result": "Vi plaćate CHF {customer} (franšiza CHF {franchise_part} + participacija 10 % CHF "
              "{selbstbehalt_part}{hospital_sr}), osiguranje plaća CHF {insurer}.",
}


@dataclass
class Session:
    session_id: str
    slots: dict[str, Any] = field(default_factory=dict)
    calculating: bool = False  # a cost question is in progress
    awaiting_confirmation: bool = False
    asked_slot: str | None = None  # slot asked in the previous turn
    last_filled: str | None = None  # target of an unlabeled correction ("nein, 300")
    noticed: bool = False  # the AI notice was sent with the first reply
    pending_spoken: str | None = None  # spoken text whose amounts wait for "ja" (never logged)
    pending_spans: list[tuple[int, int]] = field(default_factory=list)  # heard amounts in that text

    def public_slots(self) -> dict[str, Any]:
        return {name: self.slots.get(name) for name in SLOTS}


_SESSIONS: dict[str, Session] = {}


def get_session(session_id: str | None = None) -> Session:
    if session_id and session_id in _SESSIONS:
        return _SESSIONS[session_id]
    if len(_SESSIONS) >= MAX_SESSIONS:
        _SESSIONS.pop(next(iter(_SESSIONS)))  # oldest first: dicts keep insertion order
    session = Session(session_id or uuid.uuid4().hex[:12])
    _SESSIONS[session.session_id] = session
    return session


def reset(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)


# --- Extraction -----------------------------------------------------------------

def _to_number(text: str) -> float:
    text = re.sub(r"[ '’\u00a0\u202f]", "", text)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?", text):
        return float(text.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", text):
        return float(text.replace(".", ""))
    return float(text.replace(",", "."))


MONEY_SLOTS = ("franchise", "costs", "franchise_used", "selbstbehalt_used")


def extract(text: str) -> tuple[dict[str, Any], list[float]]:
    """Return (labelled slot values, unlabelled numbers) found in `text`."""
    found, loose, _ = _extract(text)
    return found, [value for value, _ in loose]


def _extract(text: str) -> tuple[dict[str, Any], list[tuple[float, tuple[int, int]]], dict[str, tuple[int, int]]]:
    """Like `extract`, plus the text span of every slot value and loose number."""
    found: dict[str, Any] = {}
    spans: dict[str, tuple[int, int]] = {}
    taken: list[tuple[int, int]] = []

    def free(span: tuple[int, int]) -> bool:
        return all(span[1] <= a or span[0] >= b for a, b in taken)

    for match in _NEGATED.finditer(text):  # "nicht 500": not a value
        taken.append(match.span(1))
    for match in _LAST_YEAR.finditer(text):  # last year's amounts: not a slot, not a loose number
        taken.append(match.span(1))
    two = _TWO_BILLS.search(text)
    if two:
        found["costs"] = _to_number(two.group(1)) + _to_number(two.group(2))
        spans["costs"] = (two.start(1), two.end(2))
        taken.append((two.start(), two.end()))
    for match in _PAID_LABELLED.finditer(text):
        slot = "selbstbehalt_used" if match.group(2).lower() == "selbstbehalt" else "franchise_used"
        if slot not in found and free(match.span(1)):
            found[slot] = _to_number(match.group(1))
            spans[slot] = match.span(1)
            taken.append(match.span(1))
    for match in _USED.finditer(text):  # "bereits 800 Franchise ... bereits 150 Selbstbehalt bezahlt"
        slot = "selbstbehalt_used" if re.search(r"selbstbehalt|quote-part", match.group(0), re.I) else "franchise_used"
        if slot not in found:
            found[slot] = _to_number(match.group(1))
            spans[slot] = match.span(1)
            taken.append(match.span(1))
    if _HOSPITAL.search(text):
        days = _DAYS.search(text)
        if days:
            word = days.group(1).lower()
            found["hospital_days"] = _DAY_WORDS.get(word) or int(word)
            taken.append(days.span(1))
    for slot, pattern in (("franchise", _FRANCHISE), ("franchise", _FRANCHISE_AFTER), ("costs", _COSTS),
                          ("costs", _CURRENCY)):
        if slot in found:
            continue
        for match in pattern.finditer(text):
            if free(match.span(1)):
                found[slot] = _to_number(match.group(1))
                spans[slot] = match.span(1)
                taken.append(match.span(1))
                break
    if "franchise_used" not in found and "franchise" in found and _SPENT.search(text):
        found["franchise_used"] = found["franchise"]
    if _CHILD.search(text):
        found["person"] = "child"
    elif _ADULT.search(text):
        found["person"] = "adult"
    for match in _SELF_CORRECTION.finditer(text):  # "4000 francs. Non pardon, 3400": 3400 replaces 4000
        before = [(span[1], slot) for slot, span in spans.items()
                  if slot in MONEY_SLOTS and span[1] <= match.start(1)]
        if before and free(match.span(1)):
            slot = max(before)[1]
            found[slot] = _to_number(match.group(1))
            spans[slot] = match.span(1)
            taken.append(match.span(1))
    loose = [(_to_number(m.group(1)), m.span(1)) for m in _NUMBER.finditer(text) if free(m.span(1))]
    return found, loose, spans


def is_cost_question(text: str) -> bool:
    """A question about one's own amount, with or without numbers (case 8)."""
    return bool(_COST_QUESTION.search(text) and _COST_TOPIC.search(text))


# --- Turn -------------------------------------------------------------------------

def turn(session_id: str | None, text: str, *, small: bool = False, spoken: bool = False) -> dict[str, Any]:
    """Handle one user turn and return the standard output plus session fields.

    `spoken=True` marks text that came from speech recognition: franc amounts in
    it are read back once before the calculator runs (see the module rules).

    Extra fields: `session_id`, `slots` (current values, None = unknown) and
    `needs_confirmation` (True while the bot waits for "ja"/"nein").
    """
    session = get_session(session_id)
    if session.pending_spoken is not None:
        pending, spans = session.pending_spoken, session.pending_spans
        session.pending_spoken, session.pending_spans = None, []
        said_no = bool(_NO.search(text))
        if _YES.search(text) and not said_no:
            return _turn(session, pending, small=small, amounts_confirmed=True)
        if said_no:
            numbers = [m for m in _NUMBER.finditer(text)]
            if len(numbers) == 1 and len(spans) == 1:  # "nein, 1200": replace the one heard amount
                a, b = spans[0]
                corrected = pending[:a] + numbers[0].group(1) + pending[b:]
                return _turn(session, corrected, small=small, amounts_confirmed=True)
            language = session.slots.get("language") or intents.language(pending)
            return _reply(session, "clarify", TEXT[language]["heard_repeat"], language)
        # Anything else is a new turn; the heard amounts are dropped.
    return _turn(session, text, small=small, spoken=spoken)


def _turn(session: Session, text: str, *, small: bool, spoken: bool = False,
          amounts_confirmed: bool = False) -> dict[str, Any]:
    intent = intents.classify(text)

    # Guards first: these turns never touch the slots. "Combien dois-je payer ?" asks for an
    # amount, not for advice, but the rule list on main tags "dois-je" as a recommendation.
    recommendation = intent == "no_recommendation" and not is_cost_question(text)
    if intent == "off_topic" and (session.calculating or session.noticed):
        # Mid-dialog, "ja" or "und bei Kindern?" carry no topic word but belong to the conversation.
        intent = "answer"
    if intent in intents.FIXED_REPLIES or recommendation:
        return _with_session(pipeline.run(text, small=small), session)

    language = intents.language(text)
    if "language" not in session.slots or language != "de":  # short replies ("500", "ja") keep FR/IT
        session.slots["language"] = language
    language = session.slots["language"]

    found, loose_spans, spans = _extract(text)
    loose = [value for value, _ in loose_spans]
    said_yes, said_no = bool(_YES.search(text)) and not _NO.search(text), bool(_NO.search(text))
    rules_only = not found and not loose and bool(_RULE_QUESTION.search(text))
    starts = not rules_only and (intent == "calculate" or is_cost_question(text) or bool(set(found) & set(REQUIRED)))
    if not session.calculating and not starts:
        return _with_session(pipeline.run(text, small=small), session)

    if spoken:
        heard = _heard_spans(session, found, loose_spans, spans)
        if heard:  # read the heard amounts back before anything is stored or computed
            session.pending_spoken, session.pending_spans = text, [span for _, span, _ in heard]
            return _reply(session, "clarify", _heard_text([(value, slot) for value, _, slot in heard], language), language,
                          needs_confirmation=True)
    session.calculating = True

    if session.awaiting_confirmation:
        if found or loose:
            if not found:
                found = {session.last_filled or "franchise": loose[0]}
            _apply(session, found)
            return _calculate_or_ask(session, language, confirmed=True)
        if said_yes:
            return _calculate_or_ask(session, language, confirmed=True)
        if said_no:
            return _reply(session, "clarify", TEXT[language]["which"], language, needs_confirmation=True)
        return _with_session(pipeline.run(text, small=small), session)  # side question, keep the slots

    if not found and loose:
        target = session.asked_slot or next((s for s in REQUIRED if s not in session.slots), None)
        if target:
            found = {target: loose[0]}
    if not found and session.asked_slot and not starts:
        return _with_session(pipeline.run(text, small=small), session)  # side question while we wait
    _apply(session, found)
    return _calculate_or_ask(session, language, confirmed=amounts_confirmed)


def _heard_spans(session: Session, found: dict[str, Any], loose: list[tuple[float, tuple[int, int]]],
                 spans: dict[str, tuple[int, int]]) -> list[tuple[float, tuple[int, int], str | None]]:
    """Franc amounts the turn would store, with their text spans and slot, in text order."""
    heard = [(float(found[slot]), spans[slot], slot) for slot in MONEY_SLOTS if slot in found and slot in spans]
    if not heard and loose and (session.awaiting_confirmation or session.asked_slot in REQUIRED):
        role = None if session.awaiting_confirmation else session.asked_slot
        heard = [(loose[0][0], loose[0][1], role)]  # a bare "500" that answers the open question
    return sorted(heard, key=lambda item: item[1])


def _swiss(value: float) -> str:
    """1000 -> 1'000 (Swiss thousands separator, the same in every language of the read-back)."""
    whole, _, cents = _fmt(value).partition(".")
    return f"{int(whole):,}".replace(",", "'") + (f".{cents}" if cents else "")


def _heard_text(heard: list[tuple[float, str | None]], language: str) -> str:
    """Read-back with the role of each amount: "Ich habe verstanden: Rechnung 1'000 Franken, Franchise 300 Franken."

    Without a role ("nein, 500" while confirming) only the amount is read back. Bill first,
    then franchise, then amounts already paid, so the caller hears them in a fixed order.
    """
    texts = TEXT[language]
    order = {slot: i for i, slot in enumerate(("costs", "franchise", "franchise_used", "selbstbehalt_used"))}
    items = []
    for value, slot in sorted(heard, key=lambda item: order.get(item[1], len(order))):
        amount = texts["heard_amount"].format(v=_swiss(value))
        items.append(f"{texts['heard_roles'][slot]} {amount}" if slot in texts["heard_roles"] else amount)
    return texts["heard"].format(amounts=", ".join(items))


def amount_question(text: str, language: str | None = None) -> str | None:
    """The read-back question for spoken `text`, or None if it holds no franc amount to compute with.

    For frontends without a dialog session (Streamlit puts the transcript into the
    question field and waits for "Fragen" instead of answering at once). `language` is the
    language speech recognition reported; without it (or if unknown) it is detected from the text.
    """
    intent = intents.classify(text)
    if intent in intents.FIXED_REPLIES or (intent == "no_recommendation" and not is_cost_question(text)):
        return None
    found, _, spans = _extract(text)
    rules_only = not found and bool(_RULE_QUESTION.search(text))
    if rules_only or not (intent == "calculate" or is_cost_question(text) or set(found) & set(REQUIRED)):
        return None
    heard = [(float(found[slot]), slot) for slot in MONEY_SLOTS if slot in found and slot in spans]
    language = language if language in TEXT else intents.language(text)
    return _heard_text(heard, language) if heard else None


def _apply(session: Session, found: dict[str, Any]) -> None:
    for slot, value in found.items():
        session.slots[slot] = value
        if slot in REQUIRED or slot in ("franchise_used", "selbstbehalt_used"):
            session.last_filled = slot


def _calculate_or_ask(session: Session, language: str, *, confirmed: bool) -> dict[str, Any]:
    texts = TEXT[language]
    person = session.slots.get("person", DEFAULTS["person"])
    franchise = session.slots.get("franchise")
    allowed = calculator.ADULT_FRANCHISES if person == "adult" else calculator.CHILD_FRANCHISES
    if franchise is not None and franchise not in allowed:
        session.slots.pop("franchise")
        session.asked_slot, session.awaiting_confirmation = "franchise", False
        message = texts["bad_franchise"].format(
            v=_fmt(franchise), who=texts[person], allowed=", ".join(str(a) for a in allowed))
        return _reply(session, "clarify", message, language)

    missing = next((slot for slot in REQUIRED if slot not in session.slots), None)
    if missing:
        session.asked_slot, session.awaiting_confirmation = missing, False
        known = _facts(session, language, required_only=True)
        message = (texts["understood"].format(facts=known) if known else "") + texts["ask_" + missing]
        return _reply(session, "clarify", message, language)

    if not confirmed:
        session.asked_slot, session.awaiting_confirmation = None, True
        message = texts["confirm"].format(facts=_facts(session, language))
        return _reply(session, "clarify", message, language, needs_confirmation=True)

    return _answer(session, language)


def _answer(session: Session, language: str) -> dict[str, Any]:
    started = time.perf_counter()
    arguments = {"costs": session.slots["costs"], "franchise": session.slots["franchise"]}
    for slot in ("franchise_used", "selbstbehalt_used", "hospital_days", "person"):
        arguments[slot] = session.slots.get(slot, DEFAULTS[slot])
    result = registry.execute("calculate_cost_share", arguments)
    steps = [{"step": 0, "tool": "calculate_cost_share", "arguments": arguments, "ok": result["ok"]}]
    session.calculating, session.awaiting_confirmation, session.asked_slot = False, False, None
    if not result["ok"]:
        answer = Answer(status="error", answer=result["error"], language=language, intent="calculate")
        return _finish(session, answer, {"passed": False, "checked": 0, "failures": [result["error"]]}, steps, [], started)

    calc = result["result"]
    explanation = calc["explanation"]
    text = result_text(calc, language)
    answer = Answer(
        status="answered",
        answer=text,
        citations=[Citation(source=calc["id"], quote=explanation, location="Rechner")],
        language=language,
        intent="calculate",
    )
    sources = {calc["id"]: explanation}
    check = verify(answer, sources)
    if not check.passed:
        answer.status = "needs_review"
    return _finish(session, answer, check.to_dict(), steps, sources, started)


# --- Output -----------------------------------------------------------------------

def result_text(calc: dict[str, Any], language: str) -> str:
    """Answer text for a calculator result; every amount also appears in its explanation (verifier)."""
    return TEXT[language]["result"].format(
        customer=_fmt(calc["customer_total"]), insurer=_fmt(calc["insurer_total"]), explanation=calc["explanation"],
        franchise_part=_fmt(calc["franchise_part"]), selbstbehalt_part=_fmt(calc["selbstbehalt_part"]),
        hospital_fr=(f" + contribution hospitalière CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""),
        hospital_it=(f" + contributo ai costi ospedalieri CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""),
        hospital_en=(f" + hospital contribution CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""),
        hospital_pt=(f" + contribuição hospitalar CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""),
        hospital_sq=(f" + kontributi për spitalin CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""),
        hospital_sr=(f" + doprinos za bolnicu CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""),
        hospital_es=(f" + contribución hospitalaria CHF {_fmt(calc['spitalbeitrag_part'])}"
                     if calc["spitalbeitrag_part"] else ""))


def calculator_arguments(text: str) -> dict[str, Any] | None:
    """Calculator arguments stated in `text` itself, or None if bill or Franchise is missing."""
    found, _ = extract(text)
    if any(slot not in found for slot in REQUIRED):
        return None
    arguments = {slot: found[slot] for slot in REQUIRED}
    for slot in ("franchise_used", "selbstbehalt_used", "hospital_days", "person"):
        arguments[slot] = found.get(slot, DEFAULTS[slot])
    return arguments


def _fmt(value: float) -> str:
    return f"{float(value):.2f}".removesuffix(".00")


def _facts(session: Session, language: str, *, required_only: bool = False) -> str:
    texts, slots = TEXT[language], session.slots
    facts = []
    if "franchise" in slots:
        facts.append(texts["facts_franchise"].format(v=_fmt(slots["franchise"])))
    if "costs" in slots:
        facts.append(texts["facts_costs"].format(v=_fmt(slots["costs"])))
    if required_only:
        return ", ".join(facts)
    used = slots.get("franchise_used", 0)
    facts.append(texts["facts_used"].format(v=_fmt(used)) if used else texts["facts_used_none"])
    if slots.get("selbstbehalt_used"):
        facts.append(texts["facts_sb_used"].format(v=_fmt(slots["selbstbehalt_used"])))
    if slots.get("hospital_days"):
        facts.append(texts["facts_hospital"].format(v=slots["hospital_days"]))
    if slots.get("person") == "child":
        facts.append(texts["facts_child"])
    return ", ".join(facts)


def _reply(session: Session, status: str, message: str, language: str, *, needs_confirmation: bool = False) -> dict[str, Any]:
    answer = Answer(status=status, answer=message, language=language, intent="calculate")
    output = _finish(session, answer, {"passed": True, "checked": 0, "failures": []}, [], {}, time.perf_counter())
    output["needs_confirmation"] = needs_confirmation
    return output


def _finish(session: Session, answer: Answer, verification: dict[str, Any], steps: list[dict[str, Any]],
            sources: Any, started: float) -> dict[str, Any]:
    output = {
        **answer.to_dict(),
        "verification": verification,
        "meta": {
            "run_id": uuid.uuid4().hex[:12],
            "backend": model.mode(),
            "model": "none (rule)",
            "answer_source": "code",
            "tool_mode": pipeline.tool_mode(),
            "steps": steps,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        },
    }
    pipeline._audit(pipeline.audit_record(output, sources))  # metadata only, no slots
    return _with_session(output, session)


def _with_session(output: dict[str, Any], session: Session) -> dict[str, Any]:
    output["session_id"] = session.session_id
    output["slots"] = session.public_slots()
    output.setdefault("needs_confirmation", session.awaiting_confirmation and output.get("status") == "clarify")
    output.setdefault("handover", None)
    # AI notice (T5): with the first reply of a session only; the frontend shows it above the answer.
    output["ai_notice"] = None if session.noticed else handover.AI_NOTICE.get(output.get("language"), handover.AI_NOTICE["de"])
    session.noticed = True
    return output
