"""Fixed answer for "which Franchise should I take?" (no model, no evaluation of the person).

Jack's live test (04.12.): "Weli Franchise sött ich näh, ich bi 22 und fasch nie chrank?" got
"eine höhere Franchise kann sinnvoll sein" from Apertus - a recommendation, and no next step.
CSS asked for no personal advice. So this answer is a template: the facts that matter for the
choice, each backed by a quote from the knowledge base, then where to compare and who advises.
"""

from __future__ import annotations

from core.schemas import Answer, Citation

# Chunk ids and verbatim quotes from src/data/docs (the verifier checks them like any citation).
_SOURCES = {
    "de": (
        ("kvg_kostenbeteiligung_de.md#0", "Franchise",
         "Erwachsene können eine Franchise von CHF 300, 500, 1000, 1500, 2000 oder 2500 wählen."),
        ("kvg_kostenbeteiligung_de.md#0", "Franchise",
         "Wer eine höhere Franchise wählt, bezahlt eine tiefere Prämie, trägt aber im Krankheitsfall mehr Kosten selbst."),
        ("kvg_kostenbeteiligung_de.md#1", "Selbstbehalt",
         "Der Selbstbehalt beträgt höchstens CHF 700 pro Jahr für Erwachsene und CHF 350 für Kinder."),
    ),
    "fr": (
        ("kvg_participation_fr.md#0", "Franchise",
         "Les adultes peuvent choisir une franchise de 300, 500, 1000, 1500, 2000 ou 2500 francs."),
        ("kvg_participation_fr.md#0", "Franchise",
         "Une franchise plus élevée donne une prime plus basse, mais la personne assurée paie davantage de frais "
         "elle-même en cas de maladie."),
        ("kvg_participation_fr.md#1", "Quote-part",
         "La quote-part s'élève au maximum à 700 francs par an pour les adultes et à 350 francs pour les enfants."),
    ),
}

TEXT = {
    "de": (
        "Welche Franchise für Sie passt, kann ich nicht für Sie entscheiden. Diese Punkte helfen beim Entscheid:\n"
        "• Erwachsene wählen eine Franchise zwischen CHF 300 und CHF 2500.\n"
        "• Eine höhere Franchise senkt die Prämie, dafür bezahlen Sie im Krankheitsfall mehr selbst.\n"
        "• Nach der Franchise kommen 10 % Selbstbehalt dazu, höchstens CHF 700 pro Jahr.\n"
        "• Überlegen Sie, welche Arzt- und Medikamentenkosten Sie erwarten und welchen Betrag Sie bei einer "
        "unerwarteten Behandlung auf einmal bezahlen könnten.\n"
        "Nächster Schritt: Prämien für jede Franchise vergleichen auf priminfo.admin.ch (BAG). "
        "Persönlich berät Sie das CSS-Kundencenter unter 0844 277 277 (Mo–Fr 8–18 Uhr)."
    ),
    "fr": (
        "Je ne peux pas choisir la franchise à votre place. Ces points aident à décider :\n"
        "• Les adultes choisissent une franchise entre 300 et 2500 francs.\n"
        "• Une franchise plus élevée réduit la prime, mais vous payez davantage vous-même en cas de maladie.\n"
        "• Après la franchise s'ajoute une quote-part de 10 %, au maximum 700 francs par an.\n"
        "• Réfléchissez aux frais médicaux que vous attendez et au montant que vous pourriez payer d'un coup "
        "en cas de traitement imprévu.\n"
        "Prochaine étape : comparer les primes pour chaque franchise sur priminfo.admin.ch (OFSP). "
        "Le service clientèle de la CSS vous conseille personnellement au 0844 277 277 (lu–ve 8–18 h)."
    ),
    "it": (
        "Non posso scegliere la franchigia al posto suo. Questi punti aiutano a decidere:\n"
        "• Gli adulti scelgono una franchigia tra CHF 300 e CHF 2500.\n"
        "• Una franchigia più alta riduce il premio, ma in caso di malattia paga di più di tasca propria.\n"
        "• Dopo la franchigia si aggiunge un'aliquota del 10 %, al massimo CHF 700 all'anno.\n"
        "• Pensi alle spese mediche che si aspetta e a quanto potrebbe pagare in una volta per una cura imprevista.\n"
        "Prossimo passo: confrontare i premi per ogni franchigia su priminfo.admin.ch (UFSP). "
        "Il servizio clienti della CSS la consiglia personalmente allo 0844 277 277 (lu–ve 8–18)."
    ),
    "en": (
        "I cannot choose the deductible for you. These points help you decide:\n"
        "• Adults choose a deductible between CHF 300 and CHF 2500.\n"
        "• A higher deductible lowers the premium, but you pay more yourself when you are ill.\n"
        "• After the deductible, a 10 % share is added, at most CHF 700 per year.\n"
        "• Think about the medical costs you expect and how much you could pay at once for an unexpected treatment.\n"
        "Next step: compare the premiums for each deductible on priminfo.admin.ch (FOPH). "
        "CSS customer service advises you personally on 0844 277 277 (Mon–Fri 8–18)."
    ),
}

# Portuguese and Albanian texts: not checked by native speakers (hackathon 05.12.2026).
TEXT["pt"] = (
    "Não posso escolher a franquia por si. Estes pontos ajudam a decidir:\n"
    "• Os adultos escolhem uma franquia entre CHF 300 e CHF 2500.\n"
    "• Uma franquia mais alta reduz o prémio, mas em caso de doença paga mais do seu bolso.\n"
    "• Depois da franquia acresce uma participação de 10 %, no máximo CHF 700 por ano.\n"
    "• Pense nos custos médicos que espera e em quanto poderia pagar de uma vez num tratamento imprevisto.\n"
    "Próximo passo: comparar os prémios de cada franquia em priminfo.admin.ch (BAG). "
    "O serviço de clientes da CSS aconselha-o pessoalmente pelo 0844 277 277 (seg–sex 8–18 h)."
)
TEXT["sq"] = (
    "Nuk mund ta zgjedh franshizën në vendin tuaj. Këto pika ndihmojnë për të vendosur:\n"
    "• Të rriturit zgjedhin një franshizë midis CHF 300 dhe CHF 2500.\n"
    "• Një franshizë më e lartë ul primin, por në rast sëmundjeje paguani më shumë vetë.\n"
    "• Pas franshizës shtohet një pjesëmarrje prej 10 %, maksimumi CHF 700 në vit.\n"
    "• Mendoni për kostot mjekësore që prisni dhe sa mund të paguani menjëherë për një trajtim të papritur.\n"
    "Hapi tjetër: krahasoni primet për çdo franshizë në priminfo.admin.ch (BAG). "
    "Shërbimi i klientëve i CSS ju këshillon personalisht në 0844 277 277 (e hënë–e premte 8–18)."
)


def answer(language: str) -> tuple[Answer, dict[str, str]]:
    """The fixed answer in `language` and the source texts it cites (for the verifier)."""
    from knowledge import store  # local import: keeps core importable without the index

    language = language if language in TEXT else "de"
    quotes = _SOURCES["fr" if language == "fr" else "de"]  # IT/EN cite the German text, like the pipeline
    chunks = {c.id: c.text for c in store.load_chunks()}
    sources = {chunk_id: chunks[chunk_id] for chunk_id, _, _ in quotes if chunk_id in chunks}
    citations = [Citation(source=chunk_id, quote=quote, location=location) for chunk_id, location, quote in quotes]
    return Answer(status="answered", answer=TEXT[language], citations=citations, language=language), sources

TEXT["sr"] = (
    "Ne mogu umjesto Vas izabrati franšizu. Ove tačke pomažu pri odluci:\n"
    "• Odrasli biraju franšizu između CHF 300 i CHF 2500.\n"
    "• Viša franšiza snižava premiju, ali u slučaju bolesti sami plaćate više.\n"
    "• Nakon franšize dolazi participacija od 10 %, najviše CHF 700 godišnje.\n"
    "• Razmislite o očekivanim troškovima liječenja i koliko odmah možete platiti za neočekivano liječenje.\n"
    "Sljedeći korak: uporedite premije za svaku franšizu na priminfo.admin.ch (BAG). "
    "Služba za korisnike CSS savjetuje Vas lično na 0844 277 277 (pon–pet 8–18 h)."
)

TEXT["es"] = (
    "No puedo elegir la franquicia por usted. Estos puntos le ayudan a decidir:\n"
    "• Los adultos eligen una franquicia entre CHF 300 y CHF 2500.\n"
    "• Una franquicia más alta reduce la prima, pero en caso de enfermedad usted paga más.\n"
    "• Después de la franquicia se añade un copago del 10 %, como máximo CHF 700 al año.\n"
    "• Piense en los gastos médicos que espera y en cuánto podría pagar de inmediato por un tratamiento imprevisto.\n"
    "Siguiente paso: compare las primas de cada franquicia en priminfo.admin.ch (BAG). "
    "El servicio de atención al cliente de CSS le asesora personalmente en el 0844 277 277 (lun–vie 8–18 h)."
)
