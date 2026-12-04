"""Fetch the Swiss emergency numbers from ch.ch (DE/FR/IT) into kb_raw/chch_notfall.json."""
import html, json, re, subprocess, sys
from pathlib import Path

URLS = {"de": "https://www.ch.ch/de/reisen-und-auswandern/ferien-in-der-schweiz/gefahren-und-notfalle/",
        "fr": "https://www.ch.ch/fr/voyager-et-emigrer/vacances-en-suisse/dangers-et-urgences/",
        "it": "https://www.ch.ch/it/viaggiare-e-emigrare/vacanze-in-svizzera/pericoli-in-svizzera/"}
out = {}
for lang, url in URLS.items():
    page = subprocess.run(["curl", "-sSL", "-m", "30", url], capture_output=True, text=True).stdout
    rows = []
    for table in re.findall(r"<table.*?</table>", page, re.S):
        for tr in re.findall(r"<tr.*?</tr>", table, re.S):
            cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                     for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
            if any(cells):
                rows.append("| " + " | ".join(c for c in cells if c) + " |")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"<(script|style)[^>]*>.*?</\1>", "", page, flags=re.S))))
    intro = re.search(r"(Die wichtigste|Le numéro|Il numero)[^.]*\b112\b[^.]*\.[^.]*\.[^.]*\.", text).group(0)
    out[lang] = {"url": url, "intro": intro, "table": intro + "\n\n" + "\n".join(rows)}
Path(sys.argv[1], "chch_notfall.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
