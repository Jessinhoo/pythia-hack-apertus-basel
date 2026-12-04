"""Build the official-source knowledge documents (DE/FR/IT) from the fetched pages in kb_raw/.

    python3 -I kbtools/build.py <kb_raw dir> <out dir>

Every heading is followed by a "Quelle:" line (URL, version, retrieval date), so each chunk the
index cuts at a heading still carries its source.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

RAW, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TOOLS = Path(__file__).parent
FETCHED = {"de": "abgerufen am 4.12.2026", "fr": "consulté le 4.12.2026", "it": "consultato il 4.12.2026"}
SOURCE = {"de": "Quelle", "fr": "Source", "it": "Fonte"}
VERSION = {"de": "Fassung vom", "fr": "état le", "it": "stato al"}

# Lines that are buttons, app-store links or teasers on the web pages, not content.
NOISE = re.compile(
    r"^(-\s*)?(Los geht's|Ohne myCSS starten|myCSS öffnen|Jetzt lesen|So geht's|So einfach geht's|Service kennenlernen|"
    r"Apple App Store|Google Play Store|Einfacher geht's nicht\.|Mehr zu eBill erfahren|Franchise ändern|Mahnung verstehen|"
    r"C'est parti|Commencer sans myCSS|Ouvrir myCSS|Lire maintenant|Voici comment faire|C'est aussi simple que ça|"
    r"Découvrir le service|Plus simple, tu meurs\.|Modifier la franchise|"
    r"Iniziamo|Iniziare senza myCSS|Aprire myCSS|Leggi ora|Ecco come fare|È facilissimo|Scoprire il servizio|"
    r"Più facile di così\.|Cambiare la franchigia|Download|Téléchargement|Calcolo|Berechnung|Calcul)\s*$",
    re.I,
)
DROP_SECTIONS = re.compile(r"^#+\s*(myCSS-App entdecken|Découvrir l.application myCSS|Scoprire l.app myCSS|Download|Téléchargement)", re.I)


def clean(text: str) -> str:
    lines, skip = [], False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            skip = bool(DROP_SECTIONS.match(line))
            if re.fullmatch(r"#+\s*", line):  # empty heading (button group)
                continue
        if skip or not line or line == "-" or NOISE.match(line):
            continue
        lines.append(line)
    return "\n".join(lines)


def with_sources(text: str, source_line: str, top: int = 2) -> str:
    """Shift headings so the page title is at level `top`, and add the source line under each heading."""
    out, first = [], None
    for line in text.splitlines():
        m = re.match(r"^(#+)\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            first = first or level
            level = max(top, min(6, level - first + top))
            if level > top + 1:  # deeper headings become bold lines: fewer, larger chunks
                out += ["", f"**{m.group(2).strip()}**"]
            else:
                out += ["", f"{'#' * level} {m.group(2).strip()}", source_line, ""]
        else:
            out.append(line)
    return "\n".join(out).strip()


def page(data: dict, lang: str, title: str | None = None) -> str:
    entry = data[lang]
    line = f"{SOURCE[lang]}: {entry['url']} ({FETCHED[lang]})"
    body = clean(entry["text"])
    if title:
        body = f"## {title}\n{body}"
    return with_sources(body, line)


def load(name: str) -> dict:
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def write(name: str, title: str, intro: str, parts: list[str]) -> None:
    text = f"# {title}\n\n{intro}\n\n" + "\n\n".join(parts) + "\n"
    text = re.sub(r"\n{3,}", "\n\n", text)
    (OUT / name).write_text(text, encoding="utf-8")
    print(f"{name}: {len(text)} chars")


# --- 1. Law: KVG and KVV (Fedlex) ------------------------------------------------------------
LAW = {
    "kvg": ("1995/1328_1328_1328", "1.7.2026", {"de": "KVG", "fr": "LAMal", "it": "LAMal"}),
    "kvv": ("1995/3867_3867_3867", "1.8.2026", {"de": "KVV", "fr": "OAMal", "it": "OAMal"}),
}
ARTICLES = [  # (law, article id, heading per language)
    ("kvg", "art_64", {"de": "Kostenbeteiligung", "fr": "Participation aux coûts", "it": "Partecipazione ai costi"}),
    ("kvv", "art_103", {"de": "Franchise und Selbstbehalt", "fr": "Franchise et quote-part", "it": "Franchigia e aliquota percentuale"}),
    ("kvv", "art_104", {"de": "Beitrag an die Kosten des Spitalaufenthalts", "fr": "Contribution aux frais de séjour hospitalier", "it": "Contributo ai costi di degenza ospedaliera"}),
    ("kvv", "art_93", {"de": "Wählbare Franchisen", "fr": "Franchises à option", "it": "Franchigie opzionali"}),
    ("kvv", "art_94", {"de": "Wechsel der Franchise", "fr": "Changement de franchise", "it": "Cambiamento della franchigia"}),
    ("kvv", "art_105", {"de": "Kostenbeteiligung bei Mutterschaft", "fr": "Participation aux coûts en cas de maternité", "it": "Partecipazione ai costi in caso di maternità"}),
    ("kvg", "art_7", {"de": "Wechsel des Versicherers", "fr": "Changement d'assureur", "it": "Cambiamento d'assicuratore"}),
]
LAW_TITLE = {
    "de": "KVG und KVV: Gesetzestext zur Kostenbeteiligung",
    "fr": "LAMal et OAMal : texte légal sur la participation aux coûts",
    "it": "LAMal e OAMal: testo di legge sulla partecipazione ai costi",
}
LAW_INTRO = {
    "de": "Wörtliche Auszüge aus dem Bundesgesetz über die Krankenversicherung (KVG, SR 832.10, Fassung vom 1.7.2026) "
          "und der Verordnung über die Krankenversicherung (KVV, SR 832.102, Fassung vom 1.8.2026), Fedlex, abgerufen am 4.12.2026. "
          "Hinweis des Teams (keine Quelle): Art. 64 Abs. 7 KVG nennt die Leistungen ohne Kostenbeteiligung (Mutterschaft, Leistungen nach Art. 29 Abs. 2); "
          "Notfallbehandlungen gehören nicht dazu, Franchise und Selbstbehalt gelten auch im Notfall.",
    "fr": "Extraits littéraux de la loi fédérale sur l'assurance-maladie (LAMal, RS 832.10, état le 1.7.2026) "
          "et de l'ordonnance sur l'assurance-maladie (OAMal, RS 832.102, état le 1.8.2026), Fedlex, consulté le 4.12.2026. "
          "Remarque de l'équipe (pas une source) : l'art. 64, al. 7, LAMal énumère les prestations sans participation aux coûts (maternité, prestations selon l'art. 29, al. 2) ; "
          "les traitements d'urgence n'en font pas partie, la franchise et la quote-part s'appliquent aussi en cas d'urgence.",
    "it": "Estratti letterali della legge federale sull'assicurazione malattie (LAMal, RS 832.10, stato al 1.7.2026) "
          "e dell'ordinanza sull'assicurazione malattie (OAMal, RS 832.102, stato al 1.8.2026), Fedlex, consultato il 4.12.2026. "
          "Nota del team (non una fonte): l'art. 64 cpv. 7 LAMal elenca le prestazioni senza partecipazione ai costi (maternità, prestazioni secondo l'art. 29 cpv. 2); "
          "i trattamenti d'urgenza non ne fanno parte, franchigia e aliquota percentuale valgono anche in caso d'urgenza.",
}


def article_text(law: str, aid: str, lang: str) -> str:
    out = subprocess.run([sys.executable, "-I", str(TOOLS / "art.py"), str(RAW / f"{law}_{lang}.html"), aid],
                         capture_output=True, text=True, check=True).stdout
    body = out.split("\n", 2)[2].strip()  # drop "=== id" and the "Art. N ..." line
    return re.sub(r"\n?</article\s*$", "", body).strip()


for lang in ("de", "fr", "it"):
    parts = []
    for law, aid, heading in ARTICLES:
        eli, version, abbr = LAW[law]
        number = aid.split("_", 1)[1].replace("_", "")
        url = f"https://www.fedlex.admin.ch/eli/cc/{eli}/{lang}#{aid}"
        art = {"de": "Art.", "fr": "Art.", "it": "Art."}[lang]
        parts.append(f"## {art} {number} {abbr[lang]}: {heading[lang]}\n"
                     f"{SOURCE[lang]}: {url} ({VERSION[lang]} {version}, {FETCHED[lang]})\n\n"
                     f"{article_text(law, aid, lang)}")
    write(f"fedlex_kvg_kvv_kostenbeteiligung_{lang}.md", LAW_TITLE[lang], LAW_INTRO[lang], parts)

# --- 2. BAG ---------------------------------------------------------------------------------------
BAG_INTRO = {
    "de": "Auszüge von Seiten des Bundesamts für Gesundheit (BAG), bag.admin.ch, abgerufen am 4.12.2026. Massgebend ist der Gesetzestext (KVG/KVV).",
    "fr": "Extraits de pages de l'Office fédéral de la santé publique (OFSP), bag.admin.ch, consulté le 4.12.2026. Le texte légal (LAMal/OAMal) fait foi.",
    "it": "Estratti di pagine dell'Ufficio federale della sanità pubblica (UFSP), bag.admin.ch, consultato il 4.12.2026. Fa stato il testo di legge (LAMal/OAMal).",
}
BAG_COST = {"de": "BAG: Kostenbeteiligung und Prämien", "fr": "OFSP : participation aux coûts et primes", "it": "UFSP: partecipazione ai costi e premi"}
BAG_BASIC = {"de": "BAG: Grundversicherung, Versicherungsmodelle und Prämienvergleich",
             "fr": "OFSP : assurance de base, modèles d'assurance et comparaison des primes",
             "it": "UFSP: assicurazione di base, modelli assicurativi e confronto dei premi"}
for lang in ("de", "fr", "it"):
    write(f"bag_kostenbeteiligung_{lang}.md", BAG_COST[lang], BAG_INTRO[lang], [
        page(load("bag_krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte.json"), lang),
        page(load("bag_krankenversicherung-praemien-und-kostenbeteiligung.json"), lang),
    ])
    write(f"bag_grundversicherung_{lang}.md", BAG_BASIC[lang], BAG_INTRO[lang], [
        page(load("bag_krankenversicherung-das-wichtigste-in-kuerze.json"), lang),
        page(load("bag_krankenversicherung-versicherungsmodelle-mit-eingeschraenkter-wahl-der-leistungserbringer.json"), lang),
        page(load("bag_priminfo-der-offizielle-praemienrechner-des-bundes.json"), lang),
    ])

# --- 3. CSS ---------------------------------------------------------------------------------------
CSS_INTRO = {
    "de": "Auszüge von css.ch (CSS Kranken-Versicherung AG), abgerufen am 4.12.2026. Produktangaben (z. B. Prämienreduktionen, Modelle) gelten für die CSS; massgebend sind Police und Versicherungsbedingungen.",
    "fr": "Extraits de css.ch (CSS Assurance-maladie SA), consulté le 4.12.2026. Les indications sur les produits (p. ex. réductions de primes, modèles) valent pour la CSS ; la police et les conditions d'assurance font foi.",
    "it": "Estratti da css.ch (CSS Assicurazione malattie SA), consultato il 4.12.2026. Le indicazioni sui prodotti (p. es. riduzioni dei premi, modelli) valgono per la CSS; fanno stato la polizza e le condizioni d'assicurazione.",
}
CSS_COST = {"de": "CSS: Kostenbeteiligung und Franchise", "fr": "CSS : participation aux coûts et franchise", "it": "CSS: partecipazione ai costi e franchigia"}
CSS_SERVICE = {"de": "CSS: Rechnungen, Kassenwechsel und Kontakt", "fr": "CSS : factures, changement de caisse et contact", "it": "CSS: fatture, cambio di cassa e contatto"}
for lang in ("de", "fr", "it"):
    write(f"css_kostenbeteiligung_franchise_{lang}.md", CSS_COST[lang], CSS_INTRO[lang], [
        page(load("css_1.json"), lang), page(load("css_2.json"), lang),
    ])
    write(f"css_rechnung_wechsel_kontakt_{lang}.md", CSS_SERVICE[lang], CSS_INTRO[lang], [
        page(load("css_5.json"), lang), page(load("css_6.json"), lang), page(load("css_4.json"), lang),
    ])

# --- 4. Emergency: ch.ch numbers + CSS 24h advice ------------------------------------------------
NUMBERS = json.loads((RAW / "chch_notfall.json").read_text(encoding="utf-8"))
EMERG_TITLE = {"de": "Notfall: Notrufnummern und medizinischer Rat", "fr": "Urgence : numéros d'urgence et conseil médical",
               "it": "Emergenza: numeri d'emergenza e consulenza medica"}
EMERG_INTRO = {
    "de": "Ambulanz: 144. Hinweis des Teams (keine Quelle): bei Anzeichen eines medizinischen Notfalls, z. B. Brustschmerzen, Atemnot, Bewusstlosigkeit oder starker Blutung, sofort 144 anrufen. "
          "Die Notrufnummern stammen von ch.ch (Informationsplattform von Bund und Kantonen), die telefonische Beratung von css.ch; abgerufen am 4.12.2026.",
    "fr": "Ambulance : 144. Remarque de l'équipe (pas une source) : en cas de signes d'urgence médicale, p. ex. douleurs thoraciques, difficultés respiratoires, perte de connaissance ou hémorragie importante, appeler immédiatement le 144. "
          "Les numéros d'urgence proviennent de ch.ch (plateforme d'information de la Confédération et des cantons), le conseil téléphonique de css.ch ; consulté le 4.12.2026.",
    "it": "Ambulanza: 144. Nota del team (non una fonte): in caso di segni di un'emergenza medica, p. es. dolori al petto, difficoltà respiratorie, perdita di coscienza o forte emorragia, chiamare subito il 144. "
          "I numeri d'emergenza provengono da ch.ch (piattaforma d'informazione della Confederazione e dei Cantoni), la consulenza telefonica da css.ch; consultato il 4.12.2026.",
}
NUM_HEAD = {"de": "Notrufnummern in der Schweiz", "fr": "Numéros d'urgence en Suisse", "it": "Numeri d'emergenza in Svizzera"}
for lang in ("de", "fr", "it"):
    entry = NUMBERS[lang]
    numbers = (f"## {NUM_HEAD[lang]}\n{SOURCE[lang]}: {entry['url']} ({FETCHED[lang]})\n\n" + entry["table"])
    write(f"notfall_{lang}.md", EMERG_TITLE[lang], EMERG_INTRO[lang], [numbers, page(load("css_3.json"), lang)])
