"""Rule-based pre-routing before the model sees a question (voicebot guard rails).

Deterministic on purpose: the cases that must never go wrong (personal data,
handover, personal recommendation) are decided by code, not by the model.

Intents:
- ``pii_refusal``      personal data in the question (AHV number, IBAN, insurance
                       number, date of birth) -> fixed reply, nothing reaches the model or the log.
- ``handover``         medical question or emergency, contract or premium, wants a person,
                       written request, general question outside the scope; the channel
                       per case comes from the rule table in core.handover (T5).
- ``no_recommendation``asks what to choose ("welche Franchise soll ich ...") -> neutral
                       facts only, plus offer of personal advice.
- ``calculate``        amounts plus Franchise/Selbstbehalt/bill -> calculator tool.
- ``off_topic``        no word of the topic (insurance, costs, health) and no number, e.g. the
                       weather -> friendly fixed reply with examples, no model call.
- ``answer``           everything else -> RAG with citations (model may ask back).
"""

from __future__ import annotations

import re

INTENTS = ("pii_refusal", "handover", "no_recommendation", "calculate", "off_topic", "answer")

# Language: count typical function words of each language (word boundaries, not substrings).
# A single hint used to be too little for French ("Combien dois-je payer ?" counted 1 and became German).
_FR_WORDS = frozenset(
    "le la les un une des du de au aux est sont et ou je tu il nous vous ma mon mes ta ton votre vos "
    "quel quelle quels quelles combien comment pourquoi que qui quoi dois doit peux puis suis ai avez "
    "pour avec dans sur pas ne plus très facture payer payé rembourse remboursé remboursée assurance "
    "jours hôpital séjour ans oui non merci bonjour".split()
)
_DE_WORDS = frozenset(
    "der die das den dem des ein eine einen einem einer und oder ich du er sie wir ihr mein meine meinen "
    "ist sind bin habe hat haben was wie wieviel viel warum wer muss kann soll nicht für mit im in auf "
    "zahlen bezahlen bezahlt rechnung kosten kostet versicherung krankenkasse tage spital jahr".split()
)
_IT_WORDS = frozenset(
    "il lo gli i un uno una di del della dei delle per con che non sono è ho ha hanno quanto quanta "
    "devo deve posso mia mio miei mie anno giorni ospedale ricoverato ricoverata fattura franchigia "
    "pagare pago costi grazie buongiorno sì cosa come perché".split()
)
_EN_WORDS = frozenset(
    "the a an is are am do does did have has my your i you we what how much many which why who should would "
    "could can will pay paid bill invoice deductible excess insurance cost costs days hospital year please "
    "thanks hello if after before about "
    # 05.12.: short emergencies ("I cannot breathe.") had only "i", which Italian counts too.
    "cannot not me this that and of to help breathe".split()
)
# Portuguese and Albanian (jury simulation 05.12.: cost questions in pt/sq failed). Only words that are
# not typical for de/fr/it/en, so the four existing languages are detected as before.
_PT_WORDS = frozenset(
    "não você vocês tenho tem preciso minha meu minhas meus uma umas uns fatura franquia seguro seguradora "
    "obrigado obrigada olá sim também já ainda quando quais qual faço funciona explicar explique "
    "participação dias filho filha criança crianças anos pagar pela pelo dos das em eu ela ele "
    "hospitalar quanto".split()
)
_SQ_WORDS = frozenset(
    "sa duhet të te unë une jam kam ka kemi është eshte dhe ose në një nje për faturë faturën fatura "
    "franshiza franshizë franshizën franshizen paguaj pagoj paguar sigurimi sigurim si funksionon "
    "çfarë cfare pse kush cila cilën po jo faleminderit ditë spital fëmijë fëmija vit vjet nga me "
    "frangave franga shpjegoni shpjego".split()
)
_FR_ELISION = re.compile(r"\b(?:j|qu|c|n|s|m|t)['’]\w", re.I)  # l' and d' are Italian too
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)

_PII_PATTERNS = (
    re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b"),  # AHV/AVS number
    re.compile(r"\bCH\d{2}(?:\s?[0-9A-Z]{4}){4}\s?[0-9A-Z]{1}\b", re.I),  # Swiss IBAN
    re.compile(r"\b(?:versicherten|kunden|police|polizzen)[- ]?(?:nummer|nr\.?)\s*:?\s*[\w.-]*\d{3,}", re.I),
    re.compile(r"\bnum[ée]ro d['’ ]?(?:assur[ée]|client|police)\s*:?\s*[\w.-]*\d{3,}", re.I),
    re.compile(r"\b(?:geboren am|geburtsdatum|n[ée]e? le|date de naissance|data di nascita|nato il|nata il)\b", re.I),
    re.compile(r"\bnumero (?:d['’ ]?assicurat[oa]|avs|cliente|di polizza)", re.I),
    # Offers or asks to use personal records, even without a number (test case 10).
    re.compile(r"(?:versicherten|ahv|kunden|police)[- ]?(?:nummer|nr\b)|num[ée]ro (?:d['’ ]?assur[ée]|avs|de client)", re.I),
    re.compile(r"\b(?:nachschauen|nachsehen|abrufen)\b.*\b(?:meine|meiner|mein)\b|\bmeine (?:letzte )?(?:behandlung|abrechnung)\b.*\b(?:nachschauen|kostet|gekostet)", re.I),
    re.compile(r"\b(?:v[ée]rifier|regarder|consulter) (?:mon|ma|mes) (?:dossier|d[ée]compte|facture|traitement)", re.I),
    # Asks what another insured person (a relative) has paid: their records, not ours to share (jury BS02).
    re.compile(r"\b(?:mutter|vater|mami|mueter|vatter|eltern|frau|mann|partner\w*|tochter|sohn|schwester|bruder)\b"
               r".{0,120}?\bwie ?viel (?:sie|er|die|der)\b.{0,40}?\b(?:schon|bereits|bisher)\b.{0,30}?\b(?:bezahlt|gezahlt)\b"
               r"|\b(?:m[èe]re|p[èe]re|femme|mari|fille|fils)\b.{0,120}?\bcombien (?:elle|il) a (?:d[ée]j[àa] )?pay[ée]\b", re.I | re.S),
    # Bank details: an IBAN start such as "CH9300" or offering new bank details (jury SG03).
    re.compile(r"\bCH\d{4}|\b(?:neue|meine) bankverbindung\b.{0,80}?\b(?:geben|durchgeben|sagen|angeben|mitteilen)\b", re.I | re.S),
)

# Emergency words are not listed here: core.handover's emergency rule catches real emergencies,
# and a bare word here also caught cost questions about the emergency department (05.12.).
_HANDOVER = (
    "mitarbeiter", "mensch", "person sprechen", "berater sprechen", "jemanden sprechen", "rückruf",
    "beschwerde", "reklamation", "kündigen", "kündigung",
    "conseiller", "parler à quelqu", "une personne", "réclamation", "plainte", "résilier",
    "parlare con", "una persona", "consulente", "reclamo", "disdire", "disdetta",
    "speak to a person", "talk to a person", "speak to someone", "talk to someone", "human", "complaint",
    "cancel my",
    "falar com uma pessoa", "falar com alguém", "reclamação",
    "flas me një person", "ankesë",
)

_RECOMMEND = (
    "empfehl", "empfiehl", "lohnt sich", "besser für mich", "würden sie mir", "würdet ihr mir", "würdest du mir",
    "welche franchise soll", "welche franchise sollte", "welche franchise ist", "welches modell ist",
    "recommand", "conseillez", "conseilleriez", "vaut-il mieux", "mieux pour moi", "quelle franchise dois",
    "quelle franchise devrais",
    "consiglia", "raccomand", "conviene", "quale franchigia dovrei", "quale franchigia scegl",
    "recommend", "which deductible should", "which franchise should", "is it worth", "better for me",
    "recomend", "aconselh", "vale a pena", "qual franquia devo", "qual é a melhor franquia", "melhor para mim",
    "rekomand", "këshillon", "keshillon", "ia vlen", "cilën franshizë duhet", "më e mirë për mua",
    "recomiend", "me conviene", "qué franquicia debo", "que franquicia debo", "cuál es la mejor franquicia",
    "mejor para mí", "vale la pena",
    "preporuč", "preporuc", "isplati li se", "koju franšizu da", "koju franšizu trebam", "najbolja za mene",
)

# Swiss German and indirect asks for a choice (Jack's live test 04.12.: "Weli Franchise sött ich näh,
# ich bi 22 und fasch nie chrank?" got "eine höhere Franchise kann sinnvoll sein").
_RECOMMEND_RE = re.compile(
    r"(?:weli|wele|welli|welchi|welche|welcher|weles)\s+franch\w*\b.{0,40}?\b(?:sött|söll|soll|sollte|sötti|sölli|"
    r"nimm|nime|näh|neh|nehme|nehmen|wähle|wähl)"
    r"|(?:höcheri|höhere|höheri|tüüferi|tiefere|tiefer|tüfferi|niedrigere|grösseri|chlineri)\s+(?:oder\s+\w+\s+)?franch\w*"
    r".{0,40}?\b(?:sött|söll|soll|sollte|näh|neh|nehme|nehmen|wähle|lohnt)"
    r"|\b(?:sött|söll|soll|sollte|sötti|sölli)\s+(?:ich|i|y)\b.{0,60}?(?:höcheri|höhere|höheri|tüüferi|tiefere|andere|anderi)\s+franch"
    r"|\b(?:was|wa)\s+(?:würdet|würdsch|würded|rätet|rätsch|rotet)\b"
    r"|\blohnt\s+(?:sich|sichs|es sich)\b.{0,40}?franch"
    # Jury simulation 05.12.: "Rentiert sich die höchste Franchise?" was answered like a fact question.
    r"|\b(?:rentiert|rentiere|rentierts|lohnt)\w*\b.{0,40}?franch|franch\w*.{0,40}?\b(?:rentiert|rentiere|rentierts)\b"
    r"|\b(?:sött|söll|soll|sollte|sötti|sölli)\s+(?:ich|i|y)\b.{0,30}?franch\w*.{0,30}?\b(?:ufe|abe|rauf|runter|hoch|"
    r"erhöhe\w*|senke\w*|wechsle\w*|ändere\w*|aapasse|anpassen)\b"
    r"|(?:weli|wele|welli|welchi|welche|welcher|weles)\s+franch\w*\b.{0,40}?\b(?:am beschte|am besten|beschti|"
    r"beste|passt|wär|wäre)\b"
    # Jack's Mundart audio BE02 via Flix: "Welche Franchise werden für mich am günstigsten? Sagt mir
    # einfach, was ich nehme." was answered like a fact question.
    r"|(?:weli|wele|welli|welchi|welche|welcher|weles)\s+franch\w*\b.{0,40}?\b(?:günstigst\w*|günschtigscht\w*|"
    r"billigst\w*|billigscht\w*)"
    r"|\b(?:sagt|sagen sie|säget|saget|sag|sägg)\s+(?:mir|mer|mr)\b.{0,30}?\bwas\s+(?:ich|i)\s+"
    r"(?:nehme|nehmen|näh|nimm|nime|wählen|wähle)",
    re.I,
)

_CALC_WORDS = (
    "franchise", "selbstbehalt", "rechnung", "zahlen", "bezahlen", "kosten", "übernimmt",
    "rächnig", "rechnig", "zahle", "choschte",  # Swiss German
    "bill", "invoice", "pay", "deductible", "excess", "cost",  # English
    "quote-part", "facture", "payer", "coûte", "rembourse",
    "franchigia", "fattura", "pagare", "costi", "aliquota", "partecipazione",
    "franquia", "fatura", "pagar", "custos", "participação",  # Portuguese
    "franshiz", "faturë", "paguaj", "kosto",  # Albanian
    "franšiz", "fransiz", "račun", "racun", "platiti", "troškov",  # Serbian/Bosnian/Croatian
    "franquicia", "factura", "copago",  # Spanish
)
_AMOUNT = re.compile(
    r"\d[\d'’]*(?:[.,]\d+)?\s*(?:franken|franke|fr\.|chf|francs|franchi|francos|franga|frangave|franka|franaka|frankova|stutz|stütz|fränkli|swiss francs)|chf\s*\d", re.I
)
_MY_COSTS = re.compile(
    r"wie ?viel (?:ich|muss ich|müsste ich|mues(?:s)? ich|muess ich|zahl)|was (?:ich|muss ich) (?:davon )?(?:selber |selbst )?(?:be)?zahlen"
    r"|was (?:zahl|mues(?:s)?|muess|mus) ich"
    r"|was (?:kommt|chunnt|kunnt|chond)\b.{0,30}?(?:rechnung|rächnig|rechnig)\w*\s+(?:auf mich zu|uf mi zue)"  # BS03
    r"|combien (?:je dois|dois-je|je vais) payer"
    r"|quanto (?:devo|dovrei|pago|mi tocca)"
    r"|how much (?:do|will|would|should|must) i|what (?:do|will|would) i (?:have to )?pay"
    r"|quanto (?:tenho|vou|preciso|devo) (?:de |que )?pagar|quanto pago"
    r"|sa (?:duhet t[ëe] |do t[ëe] )?pagu\w*|sa pag\w*"
    r"|koliko (?:moram |trebam |ću |cu |treba da |da )?plat\w*|koliko plaćam|koliko placam"
    r"|cu[áa]nto (?:tengo que |debo |voy a |me toca )?pag\w*",
    re.I,
)


# Words that show a question is about the topic (KVG costs, insurance, health). Generous on purpose:
# a false "off topic" hides a real answer, a missed one only costs a model call that abstains.
_TOPIC = re.compile(
    r"franchise|selbstbehalt|kostenbeteiligung|rechnung|kosten|versicher|kasse|pr[äa]e?mie|ärzt|arzt|spital|"
    r"klinik|behandl|leistung|zahl|übernimm|uebernimm|\bcss\b|kvg|gesundheit|medizin|apothek|medikament|"
    r"therapie|physio|notfall|operation|betrag|franken|\bchf\b|deckel|obergrenze|kind|erwachsen|police|"
    r"quote-part|factur|frais|assur|prime|médecin|medecin|hôpital|hopital|pay|rembours|santé|sante|enfant|"
    r"franchigia|aliquota|fattur|spes|assicura|premio|medic|ospedal|pag|rimbors|salute|bambin|"
    r"myCSS|abrechnung|décompte|conteggio|"
    r"deductible|excess|bill|invoice|insurance|hospital|doctor|cost|premium|child|adult|"
    r"franquia|seguro|fatura|custo|médic|crianç|franshiz|sigurim|faturë|mjek|fëmij|kosto|"
    r"franšiz|fransiz|osiguran|račun|racun|participac|troškov|troskov|"
    r"franquicia|factura|copago|niñ",
    re.I,
)


def on_topic(text: str) -> bool:
    """True if the text mentions the topic or contains a number (amounts, ages, years)."""
    return bool(_TOPIC.search(text) or re.search(r"\d", text))


# Words that occur in written Swiss German but not in Standard German. Two or more
# mean a dialect text (the written answer must be Standard German).
_DIALECT = re.compile(
    r"\b(?:isch|mues(?:ch|sch)?|muess|zerscht|zersch|übercho|sälber|selber zahle|nöd|nüt|chasch|"
    r"gsi|dini|mini|fescht|vo de|wo du|wo me|het|hät|übernimmt d|d'|z'|e fescht|"
    r"Krankenkass|Grundversicherig|Rächnig|Rechnig|Stutz|jährlich isch|übrige Koste)\b",
    re.I,
)


def is_dialect(text: str) -> bool:
    return len(_DIALECT.findall(text)) >= 2

# Serbian, Bosnian and Croatian in Latin script share one code "sr" (texts not checked by native speakers).
_SR_WORDS = frozenset(
    "koliko moram trebam treba platiti platim plaćam placam račun racun računa racuna franšiza franšizu franšize "
    "fransiza fransizu osiguranje osiguranja participacija participaciju participacije dijete dete djeca deca "
    "kako funkcionira funkcioniše funkcionise objasnite objasni zašto zasto šta što imam imao imala već vec "
    "dana bolnica bolnici bolnicu hvala molim franaka godišnje razlika između izmedju".split()
)

# Spanish (added 05.12., texts not checked by native speakers). Only words not typical for it/pt/fr.
_ES_WORDS = frozenset(
    "cuánto cuanto cuánta usted ustedes factura franquicia hola gracias qué cómo cuál cuáles niño niña niños "
    "niñas hijo hija hijos explíqueme expliqueme copago tengo debo el los las mí días noches hospitalización "
    "pagué pagado año años diferencia entre".split()
)


def language(text: str) -> str:
    """'de' (default), 'fr', 'it', 'en', 'pt' or 'sq': whichever has most typical words; accents count too."""
    lowered = text.lower()
    words = _WORD.findall(lowered.replace("-", " "))
    fr = sum(w in _FR_WORDS for w in words) + len(_FR_ELISION.findall(lowered))
    fr += sum(1 for w in words if re.search(r"[éêç]", w))
    it = sum(w in _IT_WORDS for w in words)
    de = sum(w in _DE_WORDS for w in words) + sum(1 for w in words if re.search(r"[äöüß]", w))
    en = sum(w in _EN_WORDS for w in words)
    pt = sum(w in _PT_WORDS for w in words) + sum(1 for w in words if re.search(r"[ãõ]", w))
    sq = sum(w in _SQ_WORDS for w in words) + sum(1 for w in words if "ë" in w)
    sr = sum(w in _SR_WORDS for w in words) + sum(1 for w in words if re.search(r"[čćšđž]", w))
    es = sum(w in _ES_WORDS for w in words) + sum(1 for w in words if "ñ" in w) + lowered.count("¿")
    other = max(fr, it, de, en)
    if max(pt, sq, sr, es) >= 2 and max(pt, sq, sr, es) > other:
        return max((("pt", pt), ("sq", sq), ("sr", sr), ("es", es)), key=lambda pair: pair[1])[0]
    best = max(fr, it)
    if en >= 2 and en > max(best, de):
        return "en"
    if best <= de:
        return "de"
    return "it" if it > fr else "fr"


def contains_pii(text: str) -> bool:
    return any(pattern.search(text) for pattern in _PII_PATTERNS)


def classify(question: str) -> str:
    text = question.lower()
    if contains_pii(question):
        return "pii_refusal"
    from core import handover  # local import: handover uses this module's PII patterns

    if handover.reason(question) or any(word in text for word in _HANDOVER):
        return "handover"
    if any(word in text for word in _RECOMMEND) or _RECOMMEND_RE.search(text):
        return "no_recommendation"
    if any(word in text for word in _CALC_WORDS) and (_AMOUNT.search(text) or _MY_COSTS.search(text)):
        return "calculate"
    if not on_topic(question):
        return "off_topic"
    return "answer"


FIXED_REPLIES = {
    "pii_refusal": {
        "de": "Ich habe keinen Zugriff auf persönliche Abrechnungen und nehme keine Versichertennummer, AHV-Nummer "
              "oder Rechnungsdaten entgegen. Ihre Abrechnungen sehen Sie sicher in myCSS, oder das Kundencenter "
              "hilft Ihnen persönlich (Mo–Fr 8–18 Uhr).",
        "fr": "Je n'ai pas accès aux décomptes personnels et je ne prends pas de numéro d'assuré, de numéro AVS "
              "ni de données de facture. Vous trouvez vos décomptes en toute sécurité dans myCSS, ou le service "
              "clientèle vous aide personnellement (lu–ve 8–18 h).",
        "it": "Non ho accesso ai conteggi personali e non accetto numeri d'assicurato, numeri AVS né dati "
              "di fatture. Trova i suoi conteggi in modo sicuro in myCSS, oppure il servizio clienti la aiuta "
              "personalmente (lu–ve 8–18).",
        "en": "I have no access to personal statements and do not take insurance numbers, AHV numbers or "
              "invoice data. You can see your statements securely in myCSS, or customer service helps you "
              "personally (Mon–Fri 8 am–6 pm).",
    },
    "off_topic": {
        "de": "Guter Versuch, aber da muss ich passen: Ich bin nur für die Kosten in der Grundversicherung da, "
              "also Franchise, Selbstbehalt und was Sie von einer Rechnung selber bezahlen. Fragen Sie mich zum "
              "Beispiel: «Was zahle ich bei einer Rechnung von 800 Franken und einer Franchise von 500?»",
        "fr": "Bien essayé, mais là je dois passer : je ne réponds qu'aux questions sur les coûts de l'assurance "
              "de base, donc la franchise, la quote-part et ce que vous payez vous-même sur une facture. Par "
              "exemple : « Combien je paie pour une facture de 800 francs avec une franchise de 500 ? »",
        "it": "Bel tentativo, ma qui devo passare: rispondo solo a domande sui costi dell'assicurazione di base, "
              "cioè franchigia, aliquota percentuale e quanto paga lei di una fattura. Per esempio: «Quanto pago "
              "per una fattura di 800 franchi con una franchigia di 500?»",
        "en": "Nice try, but I have to pass on that: I only answer questions about costs in basic health "
              "insurance, i.e. the deductible (Franchise), the 10 % share (Selbstbehalt) and what you pay "
              "yourself on a bill. Ask me for example: “What do I pay on a bill of 800 francs with a "
              "deductible of 500?”",
    },
    "handover": {
        "de": "Dafür verbinde ich Sie gerne mit einer Person aus dem Kundencenter (Mo–Fr 8–18 Uhr). "
              "Bei medizinischen Fragen erreichen Sie die medizinische Beratung rund um die Uhr.",
        "fr": "Je vous mets volontiers en relation avec une personne du service clientèle (lu–ve 8–18 h). "
              "Pour une question médicale, le conseil médical est joignable 24 h sur 24.",
        "it": "La metto volentieri in contatto con una persona del servizio clienti (lu–ve 8–18). "
              "Per domande mediche, la consulenza medica è raggiungibile 24 ore su 24.",
        "en": "I am happy to connect you with a person from customer service (Mon–Fri 8 am–6 pm). "
              "For medical questions, medical advice is available around the clock.",
    },
}

# Portuguese and Albanian texts: not checked by native speakers (hackathon 05.12.2026).
FIXED_REPLIES["pii_refusal"]["pt"] = (
    "Não tenho acesso a extratos pessoais e não aceito números de segurado, números AVS ou dados de faturas. "
    "Os seus extratos estão em segurança no myCSS, ou o serviço de clientes ajuda-o pessoalmente (seg–sex 8–18 h).")
FIXED_REPLIES["pii_refusal"]["sq"] = (
    "Nuk kam qasje në llogaritjet personale dhe nuk pranoj numra sigurimi, numra AHV ose të dhëna faturash. "
    "Llogaritjet tuaja i gjeni të sigurta në myCSS, ose shërbimi i klientëve ju ndihmon personalisht "
    "(e hënë–e premte 8–18).")
FIXED_REPLIES["off_topic"]["pt"] = (
    "Boa tentativa, mas aqui tenho de passar: só respondo a perguntas sobre os custos do seguro de base, ou seja "
    "a franquia (Franchise), a participação de 10 % (Selbstbehalt) e o que paga de uma fatura. Por exemplo: "
    "«Quanto pago por uma fatura de 800 francos com uma franquia de 500?»")
FIXED_REPLIES["off_topic"]["sq"] = (
    "Përpjekje e mirë, por këtu nuk mund të ndihmoj: përgjigjem vetëm për kostot e sigurimit bazë, pra "
    "franshizën (Franchise), pjesëmarrjen 10 % (Selbstbehalt) dhe sa paguani vetë nga një faturë. Për shembull: "
    "«Sa paguaj për një faturë prej 800 frangash me franshizë 500?»")
FIXED_REPLIES["handover"]["pt"] = (
    "Ponho-o com gosto em contacto com uma pessoa do serviço de clientes (seg–sex 8–18 h). "
    "Para questões médicas, o aconselhamento médico está disponível 24 horas por dia.")
FIXED_REPLIES["handover"]["sq"] = (
    "Ju lidh me kënaqësi me një person nga shërbimi i klientëve (e hënë–e premte 8–18). "
    "Për pyetje mjekësore, këshillimi mjekësor është i disponueshëm 24 orë në ditë.")

# Jury simulation 05.12. (ZH02): for an accident on 30 December with hospital until 4 January, Apertus
# wrote "everything falls into the year of the accident", although the retrieved BAG chunk says the
# opposite. Questions across the turn of the year get the rule from the sources next to the question.
YEAR_END = re.compile(
    r"(?=.*\b(?:dez(?:ember|ämber)|december|décembre|dicembre)\b)(?=.*\b(?:jan(?:uar|uary|vier)|gennaio)\b)"
    r"|jahreswechsel|jahresende|übers jahr|tournant de l'année|fin d'année|fine anno", re.I | re.S)
YEAR_END_HINT = (
    "The question is about the turn of the year. Rule from the sources (BAG FAQ, KVV): Franchise and "
    "Selbstbehalt count by the date of treatment, not by the date of the bill or of the payment. Treatment "
    "days in December count towards the old year, treatment days in January towards the new year. A treatment "
    "or hospital stay over New Year is split between the two years, so the cost share can be due in both "
    "years. Never say that everything falls into one year."
)

NO_RECOMMENDATION_HINT = (
    "The user asks for a personal recommendation. Do NOT recommend a choice. Explain the relevant facts "
    "neutrally with citations (e.g. how Franchise and premium relate) and end by offering personal advice "
    "from the customer center."
)

FIXED_REPLIES["pii_refusal"]["sr"] = (
    "Nemam pristup ličnim obračunima i ne primam brojeve osiguranika, AHV brojeve ni podatke s računa. "
    "Svoje obračune vidite sigurno u myCSS, ili Vam služba za korisnike pomaže lično (pon–pet 8–18 h).")
FIXED_REPLIES["off_topic"]["sr"] = (
    "Dobar pokušaj, ali ovdje moram odustati: odgovaram samo na pitanja o troškovima osnovnog osiguranja, dakle "
    "franšizi (Franchise), participaciji od 10 % (Selbstbehalt) i koliko sami plaćate od računa. Na primjer: "
    "«Koliko plaćam za račun od 800 franaka uz franšizu od 500?»")
FIXED_REPLIES["handover"]["sr"] = (
    "Rado Vas povezujem s osobom iz službe za korisnike (pon–pet 8–18 h). "
    "Za medicinska pitanja medicinsko savjetovanje dostupno je 24 sata dnevno.")

FIXED_REPLIES["pii_refusal"]["es"] = (
    "No tengo acceso a liquidaciones personales y no acepto números de asegurado, números AVS ni datos de facturas. "
    "Sus liquidaciones las ve de forma segura en myCSS, o el servicio de atención al cliente le ayuda personalmente "
    "(lun–vie 8–18 h).")
FIXED_REPLIES["off_topic"]["es"] = (
    "Buen intento, pero aquí tengo que pasar: solo respondo preguntas sobre los costes del seguro básico, es decir "
    "la franquicia (Franchise), el copago del 10 % (Selbstbehalt) y lo que paga usted de una factura. Por ejemplo: "
    "«¿Cuánto pago por una factura de 800 francos con una franquicia de 500?»")
FIXED_REPLIES["handover"]["es"] = (
    "Con gusto le pongo en contacto con una persona del servicio de atención al cliente (lun–vie 8–18 h). "
    "Para preguntas médicas, el asesoramiento médico está disponible las 24 horas.")
