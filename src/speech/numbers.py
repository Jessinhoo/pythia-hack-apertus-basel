"""Number words -> digits after speech recognition (inverse text normalisation).

The Swiss German fine-tune (gcoli/whisper-large-v3-turbo-swiss-german-mit) writes
numbers as words ("dreihundert Franken"), but the pipeline reads amounts as
digits only (`core.verifier.numbers`, `core.dialog.extract`). This module turns
German and Swiss German number words into digits before the text goes on:

    words_to_digits("Rechnig vo drüühundert Stutz")  ->  "Rechnig vo 300 Franken"

Rules (deterministic, no model):

- Whole words only, up to 999,999: "zweitausendfünfhundert" -> 2500,
  "neunzehnhundertsiebzehn" -> 1917, also split over spaces ("zwei tausend").
- Swiss forms as written by dialect-aware models: drüü, föif, zwöi, sibe, nüün,
  zwänzg, füfzg, tusig, "einezwänzg" (21).
- "ein", "eine", "eis" alone stay words (article, "Eis"); "zäh" alone stays
  ("tough"); capitalised "Acht" alone stays (the noun).
- "drei Komma fünf" -> "3,5"; "Stutz" -> "Franken" (so amounts are read).
"""

from __future__ import annotations

import re

UNITS = {
    "ein": 1, "eins": 1, "ei": 1, "eis": 1, "zwei": 2, "zwo": 2, "zwöi": 2, "zwee": 2, "drei": 3, "drü": 3,
    "drüü": 3, "vier": 4, "fünf": 5, "füf": 5, "föif": 5, "sechs": 6, "sächs": 6, "sieben": 7, "siebe": 7,
    "sibe": 7, "acht": 8, "neun": 9, "nün": 9, "nüün": 9,
}
TEENS = {
    "zehn": 10, "zäh": 10, "elf": 11, "zwölf": 12, "dreizehn": 13, "drizäh": 13, "dreizäh": 13, "vierzehn": 14,
    "vierzäh": 14, "fünfzehn": 15, "füfzäh": 15, "föifzäh": 15, "sechzehn": 16, "sächzäh": 16, "siebzehn": 17,
    "sibzäh": 17, "achtzehn": 18, "achzäh": 18, "neunzehn": 19, "nünzäh": 19,
}
TENS = {
    "zwanzig": 20, "zwänzg": 20, "zwanzg": 20, "dreissig": 30, "drissig": 30, "drissg": 30, "vierzig": 40,
    "vierzg": 40, "fünfzig": 50, "füfzg": 50, "föifzg": 50, "fufzg": 50, "sechzig": 60, "sächzg": 60,
    "siebzig": 70, "siebzg": 70, "sibezg": 70, "achtzig": 80, "achzg": 80, "neunzig": 90, "nünzg": 90,
}
HUNDRED = "hundert"
THOUSANDS = ("tuusig", "tausend", "tausig", "tusend", "tusig")
CONNECTORS = ("und", "e", "ä", "a")  # einundzwanzig, Swiss einezwänzg / einäzwänzg
NOT_ALONE = {"ein", "ei", "eis", "zäh"}  # article, "Eis", "zäh" (tough)
ONE = ("", "ein", "ei", "eis")

_TENS_BY_LENGTH = sorted(TENS, key=len, reverse=True)
_TOKEN = re.compile(r"[^\W\d_]+")
_COMMA = re.compile(r"(\d+)\s+Komma\s+(\d+)", re.I)
_STUTZ = re.compile(r"\b[Ss]t[uü]tz\b")


def _below_100(word: str, alone: bool) -> int | None:
    if alone and word in NOT_ALONE:
        return None
    for table in (UNITS, TEENS, TENS):
        if word in table:
            return table[word]
    if word == "null" and alone:
        return 0
    for tens in _TENS_BY_LENGTH:
        if word.endswith(tens) and len(word) > len(tens):
            head = word[: -len(tens)]
            for connector in CONNECTORS:
                unit = head[: -len(connector)]
                if head.endswith(connector) and unit in UNITS:
                    return UNITS[unit] + TENS[tens]
    return None


def _below_1000(word: str, alone: bool) -> int | None:
    if HUNDRED not in word:
        return _below_100(word, alone)
    left, right = word.split(HUNDRED, 1)
    high = 1 if left in ONE else _below_100(left, False)
    low = 0 if not right else _below_100(right.removeprefix("und"), False)
    if high is None or low is None:
        return None
    return high * 100 + low


def parse_number(word: str) -> int | None:
    """Value of one German or Swiss German number word, or None if it is not one."""
    word = word.lower().replace("ß", "ss")
    if not word.isalpha():
        return None
    for thousand in THOUSANDS:
        if thousand in word:
            left, right = word.split(thousand, 1)
            high = 1 if left in ONE else _below_1000(left, False)
            low = 0 if not right else _below_1000(right.removeprefix("und"), False)
            if high is None or low is None:
                return None
            return high * 1000 + low
    return _below_1000(word, True)


def _numberish(token: str) -> bool:
    """A word that can be part of a number written with spaces ("ein tausend")."""
    return parse_number(token) is not None or token.lower() in ONE


def _value(tokens: list[str]) -> int | None:
    if len(tokens) == 1:
        return None if tokens[0] == "Acht" else parse_number(tokens[0])  # "Acht geben": the noun
    return parse_number("".join(tokens))


def words_to_digits(text: str) -> str:
    """Replace number words in `text` with digits; everything else stays as it is."""
    matches = list(_TOKEN.finditer(text))
    out, position, i = [], 0, 0
    while i < len(matches):
        # Longest run of number words separated by plain spaces ("zwei tausend fünf hundert").
        run_end = i
        while (run_end + 1 < len(matches) and _numberish(matches[run_end].group())
               and _numberish(matches[run_end + 1].group())
               and text[matches[run_end].end():matches[run_end + 1].start()].isspace()):
            run_end += 1
        for end in range(run_end, i - 1, -1):  # prefer the longest run that is one number
            value = _value([m.group() for m in matches[i:end + 1]])
            if value is not None:
                out.append(text[position:matches[i].start()] + str(value))
                position, i = matches[end].end(), end + 1
                break
        else:
            i += 1
    out.append(text[position:])
    result = _COMMA.sub(r"\1,\2", "".join(out))
    return _STUTZ.sub("Franken", result)


# Spanish and Portuguese (05.12.): Whisper writes "mil francos" as a word, so the bill was not read.
_ROMANCE_UNITS = {"un": 1, "uno": 1, "una": 1, "um": 1, "uma": 1, "dos": 2, "dois": 2, "duas": 2, "tres": 3,
                  "três": 3, "cuatro": 4, "quatro": 4, "cinco": 5, "seis": 6, "siete": 7, "sete": 7, "ocho": 8,
                  "oito": 8, "nueve": 9, "nove": 9, "diez": 10, "dez": 10}
_ROMANCE_HUNDREDS = {"cien": 100, "ciento": 100, "cem": 100, "cento": 100, "doscientos": 200, "duzentos": 200,
                     "trescientos": 300, "trezentos": 300, "cuatrocientos": 400, "quatrocentos": 400,
                     "quinientos": 500, "quinhentos": 500, "seiscientos": 600, "seiscentos": 600,
                     "setecientos": 700, "setecentos": 700, "ochocientos": 800, "oitocentos": 800,
                     "novecientos": 900, "novecentos": 900}
_ROMANCE_TENS = {"veinte": 20, "vinte": 20, "treinta": 30, "trinta": 30, "cuarenta": 40, "quarenta": 40,
                 "cincuenta": 50, "cinquenta": 50}
_W = "[a-záéíóúâêôãõç]+"
# Only a number made of these words right before "francos" (or "mil" with digits), so other text stays.
_ROMANCE_AMOUNT = re.compile(rf"\b((?:{_W}\s+(?:e\s+|y\s+)?){{0,4}}?{_W}|\d+\s+mil)\s+(?=francos?\b)", re.I)


def _romance_value(words: list[str]) -> int | None:
    total, current = 0, 0
    for word in words:
        if word in ("y", "e"):
            continue
        if word.isdigit():
            current += int(word)
        elif word == "mil":
            total += (current or 1) * 1000
            current = 0
        elif word in _ROMANCE_HUNDREDS:
            current += _ROMANCE_HUNDREDS[word]
        elif word in _ROMANCE_TENS:
            current += _ROMANCE_TENS[word]
        elif word in _ROMANCE_UNITS:
            current += _ROMANCE_UNITS[word]
        else:
            return None
    return total + current


def romance_words_to_digits(text: str) -> str:
    """Spanish/Portuguese number words right before "francos" -> digits ("dos mil francos" -> "2000 francos")."""
    def replace(match: re.Match) -> str:
        words = match.group(1).lower().split()
        for start in range(len(words)):  # longest tail that is a number ("de mil" -> "mil")
            if words[start] in ("y", "e"):
                continue
            value = _romance_value(words[start:])
            if value is not None and value > 0:
                prefix = match.group(1).split()[:start]
                return (" ".join(prefix) + " " if prefix else "") + str(value) + " "
        return match.group(0)
    return _ROMANCE_AMOUNT.sub(replace, text)
