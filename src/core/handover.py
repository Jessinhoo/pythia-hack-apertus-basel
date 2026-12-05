"""Handover by case (Tech-Bauplan T5, wish of CSS at the workshop on 04.12.).

The voicebot only explains Franchise and Selbstbehalt. Everything else goes to the
right channel, decided by a rule table in code (no model call), in this order:

| reason      | trigger (examples)                                   | channel                                  |
|-------------|------------------------------------------------------|------------------------------------------|
| emergency   | chest pain, cannot breathe, unconscious, "Notfall"   | emergency number 144 + 24/7 medical line |
| medical     | symptom + "soll ich ...?", asks for medical advice   | 24/7 medical line                        |
| written     | complaint, "schriftlich", send documents             | contact form on css.ch                   |
| contract    | cancel, contract, address, my premium, supplementary | customer service or own agency           |
| advisor     | wants a person, an advisor, a call back              | customer service or own agency           |
| source      | compare premiums, premium calculator                 | priminfo.admin.ch (BAG) and css.ch       |
| personal_data | (set by the PII guard, see core.intents)           | myCSS or customer service                |

Contact data as published on css.ch (read 04.12.2026):
- Kundenservice-Center 0844 277 277, Mo–Fr 8–18 Uhr (/de/privatkunden/schnell-erledigt/kontakt.html)
- 24h medizinischer Rat +41 58 277 77 77 (/de/privatkunden/meine-gesundheit/beratung/medizinischer-rat-24h.html)
- contact form (/de/privatkunden/schnell-erledigt/hilfe-erhalten.html); no general e-mail address is published
- agency finder (/de/privatkunden/schnell-erledigt/agenturen.html)
The emergency number 144 and priminfo.admin.ch (premium comparison of the BAG) are
public Swiss services, not taken from css.ch.

`uebergabe(grund, zusammenfassung, language)` returns the reply for the caller and a
summary for the human who takes over. The summary never contains personal data: PII
patterns and long digit runs are removed, and for `personal_data` only the topic is kept.
"""

from __future__ import annotations

import re
from typing import Any

from core import intents

CSS = "https://www.css.ch"
CONTACT = {
    "customer_service": {"phone": "0844 277 277", "hours": {"de": "Mo–Fr 8–18 Uhr", "fr": "lu–ve 8–18 h",
                                                             "it": "lu–ve 8–18", "en": "Mon–Fri 8 am–6 pm",
                                                             "pt": "seg–sex 8–18 h", "sq": "e hënë–e premte 8–18",
                                                             "sr": "pon–pet 8–18 h", "es": "lun–vie 8–18 h"}},
    "medical_24h": {"phone": "+41 58 277 77 77"},
    "emergency": {"phone": "144"},
    "contact_form": {"url": f"{CSS}/de/privatkunden/schnell-erledigt/hilfe-erhalten.html"},
    "agency_finder": {"url": f"{CSS}/de/privatkunden/schnell-erledigt/agenturen.html"},
    "priminfo": {"url": "https://www.priminfo.admin.ch"},
}

_I = re.I
RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("emergency", re.compile(
        r"brustschmerz|schmerz\w* in der brust|atemnot|keine luft|bewusstlos|ohnmächtig|starke blutung|"
        # "Notfallstation/-aufnahme" in a cost question is a bill, not an emergency (05.12.).
        r"herzinfarkt|schlaganfall|lebensgefährlich|notfall(?!station|aufnahme|zentrum|praxis|rechnung|behandlung)|"
        # Swiss German and what speech recognition makes of it (Jack's live test 04.12.: "Bruschtschmärze"
        # was transcribed as "Brusteinziehung"); "schnuufe" = breathe.
        r"brus(?:ch)?t\w*schm[eä]rz|schm[eä]rz\w* (?:i|in) de(?:r)? brus(?:ch)?t|brus(?:ch)?t\w*weh|brusteinzieh|"
        r"(?:tuet|tut|macht)\s+(?:mir\s+)?(?:d|die|mini|meine)\s+brus(?:ch)?t\s+(?:so\s+|sehr\s+|extrem\s+)?weh|"
        r"(?:cha|chan|chann|ka|kann)(?:\s+\w+){0,2}\s+(?:nid|nöd|nüt|nicht|chuum|kaum|fasch nid|fast nicht|nümm|nüm|nüme|nümme|nimm|nimme|nicht mehr)\s+(?:meh\s+)?(?:schnuufe|schnaufe|atme|atmen)|"
        r"(?:chume|bechume|überchume|krieg\w*|bekomm\w*) (?:fasch |fast |chuum |kaum )?(?:kei|keine) luft|"
        r"(?:chume|bechume|überchume|krieg\w*|bekomm\w*) (?:fasch |fast )?(?:chuum|kaum) (?:no |noch )?luft|"
        r"h[äe]rzinfarkt|herzinfarkt|hirnschlag|schlaganfall|"
        r"ohnmächtig|umkippt|zämebroche|"
        r"douleur\w* (?:à|dans) la poitrine|du mal à respirer|inconscient|crise cardiaque|urgence\b|"  # "aux urgences" = emergency department
        r"dolor\w* al petto|non riesco a respirare|svenut|incosciente|infarto|urgenza|"
        r"dor no peito|dores no peito|não consigo respirar|falta de ar|inconsciente|ataque cardíaco|emergência|"
        r"dhimbj\w* (?:në|ne) gjoks|nuk (?:mund të|mundem të|mund te) marr frymë|s['’]marr frymë|pa ndjenja|infarkt|urgjenc|emergjenc|"
        r"bol u grudima|bolovi u grudima|ne mogu (?:da )?di[sš]\w*|gu[sš]im se|bez svijesti|bez svesti|hitn\w* pomo|"
        r"dolor en el pecho|no puedo respirar|ataque al coraz[oó]n|emergencia|"
        # English (05.12.): "chest pain" was off_topic before. "emergency room/department" in a cost
        # question is not an emergency.
        r"chest pains?|pain in (?:my|his|her|the) chest|can(?:no|')t breathe|can not breathe|"
        r"(?:trouble|difficulty) breathing|short of breath|unconscious|passed out|heart attack|"
        r"\bstroke\b|(?:severe|heavy) bleeding|bleeding heavily|"
        r"\bemergency\b(?!\s+(?:room|department|ward|unit|visit|treatment|bill|care))", _I)),
    ("medical", re.compile(
        r"medizinische\w* (?:rat|beratung)|mit einem arzt sprechen|conseil médical|consulenza medica|"
        r"(?:schmerz|fieber|husten|ausschlag|übelkeit|schwindel|verletz|entzünd|symptom|medikament|tablette|\bkrank\b|erkältet)"
        r".{0,80}(?:soll ich|muss ich (?:zum|zu)|was kann ich|was soll ich|ist das (?:gefährlich|schlimm)|welches medikament)|"
        r"(?:soll ich|was soll ich|was kann ich).{0,80}(?:schmerz|fieber|husten|medikament|tablette)|"
        r"(?:douleur|fièvre|toux|malade|médicament|blessure|symptôme).{0,80}(?:dois-je|que faire|est-ce grave|faut-il)|"
        r"(?:dolore|febbre|tosse|malat|medicin|ferit|sintom).{0,80}(?:devo|cosa faccio|cosa devo fare|è grave)", _I)),
    ("written", re.compile(
        r"beschwerde|reklamation|schriftlich|per (?:e-?)?mail|brief schicken|dokument\w* (?:senden|schicken|einreichen)|"
        r"réclamation|plainte|par écrit|par (?:e-?)?mail|reclamo|per iscritto|per (?:e-?)?mail", _I)),
    ("contract", re.compile(
        r"kündig|vertrag|police\b|adresse (?:ändern|wechseln)|adressänderung|umzug|zügle|meine prämie|"
        r"prämienrechnung|zusatzversicherung|versicherungsmodell|"
        r"résili|contrat|changement d'adresse|déménag|ma prime|assurance complémentaire|"
        r"disdir|disdett|contratto|trasloc|il mio premio|assicurazione complementare|"
        r"cancelar o (?:meu )?(?:seguro|contrato)|contrato|anul\w* (?:sigurim|kontrat)|kontrat|"
        # Jack's Wallis audio VS03 ("d Chrankchassa chindu" = cancel): speech recognition writes "Kindu"/"Kinder".
        r"(?:krankenkass\w*|chrankchass\w*)\W+(?:\w+\W+)?(?:kindu|chindu|chündu|kündu|chünde|chündige)\b|"
        r"(?:krankenkass\w*|chrankchass\w*)\W+kinder\W.{0,40}?\b(?:für|fer) (?:mich|mi)\s+(?:mach\w*|gemacht)", _I)),
    ("advisor", re.compile(
        r"mitarbeiter|mensch sprechen|mit einem menschen|person sprechen|berater|jemanden sprechen|rückruf|"
        r"conseiller|parler à quelqu|une personne|rappel\b|parlare con|una persona|consulente|richiamat|"
        r"falar com|uma pessoa|consultor|flas me|një person|këshilltar|"
        r"razgovarati s|razgovarala s|razgovarao s|sa osobom|s osobom|savjetnik|savetnik|sa čovjekom|s čovjekom|"
        r"hablar con|una persona|asesor", _I)),
    ("source", re.compile(
        r"prämien vergleichen|günstigste\w* (?:krankenkasse|prämie)|prämienrechner|prämie berechnen|"
        r"comparer les primes|calculateur de primes|calculer (?:la|ma) prime|"
        r"confrontare i premi|calcolatore dei premi|calcolare il premio", _I)),
)

REASONS = tuple(name for name, _ in RULES) + ("personal_data",)

_REPLIES: dict[str, dict[str, str]] = {
    "emergency": {
        "de": "Das klingt nach einem Notfall. Bitte rufen Sie sofort die Notrufnummer 144 an. Für medizinischen "
              "Rat ist die CSS rund um die Uhr erreichbar: {medical}. Ich selbst kann keine medizinische "
              "Einschätzung geben.",
        "fr": "Cela ressemble à une urgence. Appelez immédiatement le 144. Pour un conseil médical, la CSS est "
              "joignable 24 h sur 24 au {medical}. Je ne peux pas donner d'avis médical moi-même.",
        "it": "Sembra un'emergenza. Chiami subito il 144. Per un consiglio medico la CSS è raggiungibile "
              "24 ore su 24 al {medical}. Io non posso dare una valutazione medica.",
        "en": "This sounds like an emergency. Please call the emergency number 144 right away. For medical "
              "advice, CSS is available around the clock: {medical}. I cannot give a medical assessment myself.",
    },
    "medical": {
        "de": "Medizinische Fragen kann ich nicht beurteilen. Fachpersonen der CSS beraten Sie rund um die Uhr "
              "unter {medical}. Im Notfall wählen Sie 144.",
        "fr": "Je ne peux pas évaluer les questions médicales. Des professionnels de la CSS vous conseillent "
              "24 h sur 24 au {medical}. En cas d'urgence, composez le 144.",
        "it": "Non posso valutare domande mediche. Gli specialisti della CSS la consigliano 24 ore su 24 al "
              "{medical}. In caso di emergenza chiami il 144.",
        "en": "I cannot assess medical questions. CSS specialists advise you around the clock at {medical}. "
              "In an emergency, call 144.",
    },
    "written": {
        "de": "Ihr Anliegen nimmt die CSS am besten schriftlich über das Kontaktformular entgegen: {form}. "
              "Telefonisch hilft das Kundenservice-Center unter {phone} ({hours}).",
        "fr": "La CSS reçoit votre demande de préférence par écrit via le formulaire de contact : {form}. "
              "Par téléphone, le service clientèle répond au {phone} ({hours}).",
        "it": "La CSS riceve la sua richiesta preferibilmente per iscritto tramite il modulo di contatto: {form}. "
              "Per telefono il servizio clienti risponde al {phone} ({hours}).",
        "en": "CSS handles your request best in writing via the contact form: {form}. "
              "By phone, customer service answers at {phone} ({hours}).",
    },
    "contract": {
        "de": "Fragen zu Ihrem Vertrag oder Ihrer Prämie klärt das Kundenservice-Center unter {phone} ({hours}) "
              "oder Ihre CSS-Agentur: {agency}.",
        "fr": "Pour votre contrat ou votre prime, adressez-vous au service clientèle au {phone} ({hours}) "
              "ou à votre agence CSS : {agency}.",
        "it": "Per il suo contratto o il suo premio si rivolga al servizio clienti al {phone} ({hours}) "
              "o alla sua agenzia CSS: {agency}.",
        "en": "Questions about your contract or premium are handled by customer service at {phone} ({hours}) "
              "or by your CSS agency: {agency}.",
    },
    "advisor": {
        "de": "Gerne verbinde ich Sie mit einer Person: Das Kundenservice-Center erreichen Sie unter {phone} "
              "({hours}), eine Beratung vor Ort finden Sie hier: {agency}.",
        "fr": "Je vous mets volontiers en relation avec une personne : le service clientèle est joignable au "
              "{phone} ({hours}), un conseil en agence ici : {agency}.",
        "it": "La metto volentieri in contatto con una persona: il servizio clienti risponde al {phone} "
              "({hours}), una consulenza in agenzia qui: {agency}.",
        "en": "I am happy to connect you with a person: customer service answers at {phone} ({hours}), "
              "advice in person is available here: {agency}.",
    },
    "source": {
        "de": "Prämien vergleicht der Bund neutral auf {priminfo}, Ihre CSS-Prämie berechnen Sie auf css.ch unter "
              "«Prämie berechnen». Zu Franchise und Selbstbehalt helfe ich Ihnen gerne direkt.",
        "fr": "La Confédération compare les primes de façon neutre sur {priminfo}; votre prime CSS se calcule "
              "sur css.ch. Pour la franchise et la quote-part, je vous aide volontiers directement.",
        "it": "La Confederazione confronta i premi in modo neutrale su {priminfo}; il premio CSS si calcola su "
              "css.ch. Per franchigia e aliquota percentuale la aiuto volentieri direttamente.",
        "en": "The federal government compares premiums neutrally at {priminfo}; your CSS premium can be "
              "calculated on css.ch. With the deductible and the 10 % share I am happy to help you directly.",
    },
    "personal_data": intents.FIXED_REPLIES["pii_refusal"],
}

_CHANNEL = {
    "emergency": "emergency", "medical": "medical_24h", "written": "contact_form", "contract": "customer_service",
    "advisor": "customer_service", "source": "priminfo", "personal_data": "customer_service",
}
_TOPIC = {
    "emergency": "possible medical emergency", "medical": "medical question",
    "written": "written request or complaint", "contract": "contract or premium",
    "advisor": "wants a person", "source": "general question outside Franchise/Selbstbehalt",
    "personal_data": "personal data or own invoice (not taken by the bot)",
}
_DIGITS = re.compile(r"\d[\d .'/-]{5,}\d")

AI_NOTICE = {
    "de": "Hinweis: Sie sprechen mit einem KI-Assistenten (Prototyp). Er gibt allgemeine Auskünfte zu Franchise "
          "und Selbstbehalt, keine persönliche Beratung.",
    "fr": "Remarque : vous parlez avec un assistant d'IA (prototype). Il donne des informations générales sur la "
          "franchise et la quote-part, pas de conseil personnel.",
    "it": "Nota: sta parlando con un assistente IA (prototipo). Fornisce informazioni generali su franchigia e "
          "aliquota percentuale, nessuna consulenza personale.",
    "en": "Note: you are talking to an AI assistant (prototype). It gives general information on the deductible "
          "and the 10 % share, no personal advice.",
}

# Portuguese and Albanian texts: not checked by native speakers (hackathon 05.12.2026).
AI_NOTICE["pt"] = ("Nota: está a falar com um assistente de IA (protótipo). Dá informações gerais sobre a franquia "
                   "e a participação de 10 %, sem aconselhamento pessoal.")
AI_NOTICE["sq"] = ("Shënim: po flisni me një asistent IA (prototip). Jep informacione të përgjithshme për franshizën "
                   "dhe pjesëmarrjen 10 %, jo këshillim personal.")
_REPLIES["emergency"]["pt"] = ("Isto parece uma emergência. Ligue imediatamente para o número de emergência 144. "
                               "Para aconselhamento médico, a CSS está disponível 24 horas por dia: {medical}. "
                               "Eu não posso fazer uma avaliação médica.")
_REPLIES["emergency"]["sq"] = ("Kjo duket si urgjencë. Ju lutem telefononi menjëherë numrin e urgjencës 144. "
                               "Për këshillë mjekësore, CSS është e arritshme 24 orë në ditë: {medical}. "
                               "Unë nuk mund të jap vlerësim mjekësor.")
_REPLIES["medical"]["pt"] = ("Não posso avaliar questões médicas. Especialistas da CSS aconselham-no 24 horas por dia "
                             "pelo {medical}. Em caso de emergência, ligue 144.")
_REPLIES["medical"]["sq"] = ("Nuk mund të vlerësoj pyetje mjekësore. Specialistët e CSS ju këshillojnë 24 orë në ditë "
                             "në {medical}. Në rast urgjence, telefononi 144.")
_REPLIES["written"]["pt"] = ("A CSS recebe o seu pedido de preferência por escrito através do formulário de contacto: "
                             "{form}. Por telefone, o serviço de clientes atende pelo {phone} ({hours}).")
_REPLIES["written"]["sq"] = ("CSS e pranon kërkesën tuaj më mirë me shkrim përmes formularit të kontaktit: {form}. "
                             "Me telefon, shërbimi i klientëve përgjigjet në {phone} ({hours}).")
_REPLIES["contract"]["pt"] = ("Questões sobre o seu contrato ou prémio são tratadas pelo serviço de clientes pelo "
                              "{phone} ({hours}) ou pela sua agência CSS: {agency}.")
_REPLIES["contract"]["sq"] = ("Për kontratën ose primin tuaj drejtohuni te shërbimi i klientëve në {phone} ({hours}) "
                              "ose te agjencia juaj CSS: {agency}.")
_REPLIES["advisor"]["pt"] = ("Ponho-o com gosto em contacto com uma pessoa: o serviço de clientes atende pelo {phone} "
                             "({hours}), aconselhamento presencial aqui: {agency}.")
_REPLIES["advisor"]["sq"] = ("Ju lidh me kënaqësi me një person: shërbimi i klientëve përgjigjet në {phone} "
                             "({hours}), këshillim personal këtu: {agency}.")
_REPLIES["source"]["pt"] = ("A Confederação compara os prémios de forma neutra em {priminfo}; o seu prémio CSS "
                            "calcula-se em css.ch. Com a franquia e a participação de 10 % ajudo-o diretamente.")
_REPLIES["source"]["sq"] = ("Konfederata i krahason primet në mënyrë neutrale në {priminfo}; primin tuaj CSS e "
                            "llogaritni në css.ch. Për franshizën dhe pjesëmarrjen 10 % ju ndihmoj drejtpërdrejt.")


def reason(question: str) -> str | None:
    """First matching rule of the table, or None (no handover)."""
    for name, pattern in RULES:
        if pattern.search(question):
            return name
    return None


def scrub(text: str) -> str:
    """Remove personal data from a text for the summary (PII patterns, long digit runs)."""
    for pattern in intents._PII_PATTERNS:  # noqa: SLF001 - same patterns as the guard
        text = pattern.sub("[entfernt]", text)
    return _DIGITS.sub("[entfernt]", text)


def uebergabe(grund: str, zusammenfassung: str = "", language: str = "de") -> dict[str, Any]:
    """Reply for the caller and handover data for the human (interface: uebergabe(grund, zusammenfassung)).

    Args:
        grund: one of REASONS.
        zusammenfassung: what the caller wants, usually the question; scrubbed before use.
        language: 'de', 'fr', 'it' or 'en'.
    """
    if grund not in REASONS:
        raise ValueError(f"unknown handover reason {grund!r}; allowed: {list(REASONS)}")
    language = language if language in AI_NOTICE else "de"
    service = CONTACT["customer_service"]
    reply = _REPLIES[grund][language].format(
        phone=service["phone"], hours=service["hours"][language], medical=CONTACT["medical_24h"]["phone"],
        form=CONTACT["contact_form"]["url"], agency=CONTACT["agency_finder"]["url"], priminfo=CONTACT["priminfo"]["url"],
    )
    request = "" if grund == "personal_data" else " ".join(scrub(zusammenfassung).split())[:300]
    summary = f"Reason: {_TOPIC[grund]}. Language: {language}." + (f" Request: {request}" if request else "")
    channel = _CHANNEL[grund]
    return {"reason": grund, "channel": channel, "contact": CONTACT[channel], "reply": reply, "summary": summary}

AI_NOTICE["sr"] = ("Napomena: razgovarate s KI asistentom (prototip). Daje opće informacije o franšizi "
                   "i participaciji od 10 %, bez ličnog savjetovanja.")
_REPLIES["emergency"]["sr"] = ("Ovo zvuči kao hitan slučaj. Molim odmah nazovite broj za hitne slučajeve 144. "
                               "Za medicinski savjet CSS je dostupna 24 sata dnevno: {medical}. "
                               "Ja ne mogu dati medicinsku procjenu.")
_REPLIES["medical"]["sr"] = ("Ne mogu procijeniti medicinska pitanja. Stručnjaci CSS savjetuju Vas 24 sata dnevno "
                             "na {medical}. U hitnom slučaju nazovite 144.")
_REPLIES["written"]["sr"] = ("CSS Vaš zahtjev najradije prima pismeno putem kontakt formulara: {form}. "
                             "Telefonom služba za korisnike odgovara na {phone} ({hours}).")
_REPLIES["contract"]["sr"] = ("Za pitanja o ugovoru ili premiji obratite se službi za korisnike na {phone} ({hours}) "
                              "ili svojoj CSS agenciji: {agency}.")
_REPLIES["advisor"]["sr"] = ("Rado Vas povezujem s osobom: služba za korisnike odgovara na {phone} "
                             "({hours}), lično savjetovanje ovdje: {agency}.")
_REPLIES["source"]["sr"] = ("Savez neutralno uspoređuje premije na {priminfo}; svoju CSS premiju "
                            "izračunajte na css.ch. Kod franšize i participacije od 10 % pomažem Vam direktno.")

AI_NOTICE["es"] = ("Nota: está hablando con un asistente de IA (prototipo). Da información general sobre la franquicia "
                   "y el copago del 10 %, no asesoramiento personal.")
_REPLIES["emergency"]["es"] = ("Esto parece una emergencia. Llame inmediatamente al número de emergencias 144. "
                               "Para asesoramiento médico, CSS está disponible las 24 horas: {medical}. "
                               "Yo no puedo hacer una valoración médica.")
_REPLIES["medical"]["es"] = ("No puedo valorar preguntas médicas. Especialistas de CSS le asesoran las 24 horas "
                             "en el {medical}. En caso de emergencia, llame al 144.")
_REPLIES["written"]["es"] = ("CSS recibe su solicitud preferiblemente por escrito a través del formulario de contacto: "
                             "{form}. Por teléfono, el servicio de atención al cliente responde en el {phone} ({hours}).")
_REPLIES["contract"]["es"] = ("Las preguntas sobre su contrato o prima las resuelve el servicio de atención al cliente "
                              "en el {phone} ({hours}) o su agencia CSS: {agency}.")
_REPLIES["advisor"]["es"] = ("Con gusto le pongo en contacto con una persona: el servicio de atención al cliente responde "
                             "en el {phone} ({hours}), asesoramiento personal aquí: {agency}.")
_REPLIES["source"]["es"] = ("La Confederación compara las primas de forma neutral en {priminfo}; su prima CSS "
                            "la calcula en css.ch. Con la franquicia y el copago del 10 % le ayudo directamente.")
