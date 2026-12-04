"""Clickable phone numbers, web addresses and e-mails in answer texts.

On a phone a tap on a number starts the call (tel:), a web address opens in a new tab.
The text is escaped first; only the matched parts become links, so no model output
can inject HTML. Numbers are only linked when they look like Swiss phone numbers
(9 digits after +41 / 0041 / 0) or the emergency number 144 right after a word like
"Notrufnummer", "call" or "le" - never an amount such as "CHF 144".
"""

from __future__ import annotations

import html
import re

_PHONE = r"(?<![\w+])(?:\+41|0041|0)(?:[  ]?\d){9}(?![\d'’])"
_EMERGENCY = (
    r"(?P<epre>\b(?:Notrufnummer|Notruf|Nummer|wählen Sie|rufen Sie|chiami il|composez le|appelez le|call|number|le|il|die) )"
    r"144(?![\d'’]|[.,]\d)"
)
_URL = r"\bhttps?://[^\s<>«»\"']+"
_DOMAIN = r"(?<![\w@/.])(?:www\.)?(?:[a-z0-9-]+\.)*(?:css\.ch|admin\.ch|ch\.ch)(?:/[^\s<>«»\"']*)?"
_MAIL = r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"

_PATTERN = re.compile(
    "|".join(f"(?P<{name}>{rx})" for name, rx in (
        ("mail", _MAIL), ("url", _URL), ("domain", _DOMAIN), ("phone", _PHONE), ("emergency", _EMERGENCY))),
    re.IGNORECASE,
)
_TRAILING = ".,;:!?)»"


def _tel(number: str) -> str:
    digits = re.sub(r"\D", "", number)
    if number.startswith("+"):
        return "+" + digits
    if digits.startswith("0041"):
        return "+" + digits[2:]
    if len(digits) == 3:  # 144
        return digits
    return "+41" + digits[1:]


def _anchor(href: str, label: str, external: bool) -> str:
    attrs = ' target="_blank" rel="noopener noreferrer"' if external else ""
    return f'<a class="py-link" href="{html.escape(href, quote=True)}"{attrs}>{html.escape(label)}</a>'


def linkify(text: str) -> str:
    """Escape `text` for HTML and turn phone numbers, web addresses and e-mails into links."""
    out: list[str] = []
    pos = 0
    for match in _PATTERN.finditer(text):
        kind = match.lastgroup
        label = match.group()
        tail = ""
        if kind in ("url", "domain", "mail"):
            while label and label[-1] in _TRAILING:
                label, tail = label[:-1], label[-1] + tail
        out.append(html.escape(text[pos:match.start()]))
        if kind == "emergency":
            prefix = match.group("epre")
            out.append(html.escape(prefix))
            label = label[len(prefix):]
        if kind in ("phone", "emergency"):
            out.append(_anchor(f"tel:{_tel(label)}", label, external=False))
        elif kind == "mail":
            out.append(_anchor(f"mailto:{label}", label, external=False))
        else:
            href = label if kind == "url" else f"https://{label if label.lower().startswith('www.') or label.count('.') > 1 else 'www.' + label}"
            out.append(_anchor(href, label, external=True))
        out.append(html.escape(tail))
        pos = match.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)
