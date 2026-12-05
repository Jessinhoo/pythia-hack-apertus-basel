"""Follow-up after the conversation: a written summary the caller takes along, and a human advisor.

Idea from the team (05.12.2026, deck slide 10 "One more thing"): after talking to the bot the
caller can get the whole conversation in writing by mail or WhatsApp, and book advice from a person.

Pythia itself sends nothing and stores nothing:
- the summary is built in the browser session from the answers already shown,
- "Mail" and "WhatsApp" open the caller's own mail program or WhatsApp with the text filled in
  (mailto: and wa.me links); the caller decides whether to send it and to whom,
- nothing is shown before the caller ticks the consent box.

No product or franchise recommendation: the advice is done by a person at the CSS (links to the
contact form and the agency finder), never by the bot. Texts in pt/sq/sr/es are not checked by
native speakers.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any, Callable
from urllib.parse import quote
from zoneinfo import ZoneInfo

from app import extras
from core import handover

MAX_HISTORY = 10  # questions kept per browser session
# mailto: links longer than about 2000 characters are cut by some mail programs (Outlook on Windows);
# wa.me works with more. Longer summaries go into the link in short form (latest answer only).
MAIL_LIMIT = 1900
WHATSAPP_LIMIT = 3500

CONTACT_FORM = handover.CONTACT["contact_form"]["url"]
AGENCIES = handover.CONTACT["agency_finder"]["url"]
PRIMINFO = handover.CONTACT["priminfo"]["url"]
PHONE = handover.CONTACT["customer_service"]["phone"]

TEXT: dict[str, dict[str, str]] = {
    "de": {
        "box": "Zusammenfassung mitnehmen und Beratung",
        "consent": "Ich möchte die Zusammenfassung selbst herunterladen oder per Mail oder WhatsApp verschicken.",
        "privacy": "Pythia speichert und verschickt nichts. Mail und WhatsApp öffnen sich bei Ihnen mit dem Text, "
                   "Sie entscheiden, ob und an wen Sie ihn senden. WhatsApp ist ein Dienst von Meta.",
        "download": "Als Text herunterladen", "mail": "Per Mail senden", "whatsapp": "Per WhatsApp senden",
        "advice_title": "Persönliche Beratung durch einen Menschen",
        "advice_text": "Pythia empfiehlt keine Franchise und kein Produkt. Das macht eine Beraterin oder ein Berater der CSS.",
        "contact": "Rückruf oder Kontakt", "agency": "Termin in einer Agentur",
        "title": "Pythia: Zusammenfassung Ihres Gesprächs", "subject": "Meine Fragen zu Franchise und Selbstbehalt",
        "question": "Ihre Frage", "answer": "Antwort", "calc": "Rechnung", "sources": "Quellen",
        "review": "Hinweis: Diese Antwort ist nicht bestätigt, bitte prüfen.",
        "next": "Nächste Schritte",
        "next_phone": "Fragen zu Ihrer Rechnung: Contact Center {phone} ({hours})",
        "next_advice": "Beratung zu Franchise und Versicherung durch einen Menschen: {contact} oder Agentur: {agency}",
        "next_compare": "Prämien vergleichen: {priminfo}",
        "short": "Kurzfassung (letzte Frage). Die ganze Zusammenfassung erhalten Sie mit «Als Text herunterladen».",
        "footer": "Prototyp von Team Pythia (Hack Apertus Basel 2026), kein offizielles Angebot der CSS. "
                  "Pythia gibt keine Produktempfehlung.",
    },
    "fr": {
        "box": "Emporter le résumé et conseil",
        "consent": "Je souhaite télécharger le résumé ou l'envoyer moi-même par e-mail ou WhatsApp.",
        "privacy": "Pythia n'enregistre et n'envoie rien. L'e-mail et WhatsApp s'ouvrent chez vous avec le texte, "
                   "vous décidez si et à qui vous l'envoyez. WhatsApp est un service de Meta.",
        "download": "Télécharger en texte", "mail": "Envoyer par e-mail", "whatsapp": "Envoyer par WhatsApp",
        "advice_title": "Conseil personnel par une personne",
        "advice_text": "Pythia ne recommande ni franchise ni produit. C'est le rôle d'une conseillère ou d'un conseiller de la CSS.",
        "contact": "Rappel ou contact", "agency": "Rendez-vous en agence",
        "title": "Pythia : résumé de votre conversation", "subject": "Mes questions sur la franchise et la quote-part",
        "question": "Votre question", "answer": "Réponse", "calc": "Calcul", "sources": "Sources",
        "review": "Remarque : cette réponse n'est pas confirmée, veuillez la vérifier.",
        "next": "Prochaines étapes",
        "next_phone": "Questions sur votre facture : Contact Center {phone} ({hours})",
        "next_advice": "Conseil sur la franchise et l'assurance par une personne : {contact} ou agence : {agency}",
        "next_compare": "Comparer les primes : {priminfo}",
        "short": "Version courte (dernière question). Le résumé complet : «Télécharger en texte».",
        "footer": "Prototype de l'équipe Pythia (Hack Apertus Bâle 2026), pas une offre officielle de la CSS. "
                  "Pythia ne recommande aucun produit.",
    },
    "it": {
        "box": "Portare con sé il riassunto e consulenza",
        "consent": "Desidero scaricare il riassunto o inviarlo io stesso per e-mail o WhatsApp.",
        "privacy": "Pythia non salva e non invia nulla. L'e-mail e WhatsApp si aprono da lei con il testo, "
                   "lei decide se e a chi inviarlo. WhatsApp è un servizio di Meta.",
        "download": "Scarica come testo", "mail": "Invia per e-mail", "whatsapp": "Invia con WhatsApp",
        "advice_title": "Consulenza personale da una persona",
        "advice_text": "Pythia non raccomanda franchigie né prodotti. Lo fa una consulente o un consulente della CSS.",
        "contact": "Richiamata o contatto", "agency": "Appuntamento in agenzia",
        "title": "Pythia: riassunto della sua conversazione", "subject": "Le mie domande su franchigia e aliquota",
        "question": "La sua domanda", "answer": "Risposta", "calc": "Calcolo", "sources": "Fonti",
        "review": "Nota: questa risposta non è confermata, la verifichi.",
        "next": "Prossimi passi",
        "next_phone": "Domande sulla sua fattura: Contact Center {phone} ({hours})",
        "next_advice": "Consulenza su franchigia e assicurazione da una persona: {contact} o agenzia: {agency}",
        "next_compare": "Confrontare i premi: {priminfo}",
        "short": "Versione breve (ultima domanda). Il riassunto completo: «Scarica come testo».",
        "footer": "Prototipo del team Pythia (Hack Apertus Basilea 2026), non un'offerta ufficiale della CSS. "
                  "Pythia non raccomanda prodotti.",
    },
    "en": {
        "box": "Take the summary along and get advice",
        "consent": "I want to download the summary or send it myself by mail or WhatsApp.",
        "privacy": "Pythia stores and sends nothing. Mail and WhatsApp open on your device with the text; "
                   "you decide whether and to whom you send it. WhatsApp is a service of Meta.",
        "download": "Download as text", "mail": "Send by mail", "whatsapp": "Send by WhatsApp",
        "advice_title": "Personal advice from a person",
        "advice_text": "Pythia does not recommend a deductible or a product. A CSS advisor does that.",
        "contact": "Callback or contact", "agency": "Appointment at an agency",
        "title": "Pythia: summary of your conversation", "subject": "My questions on deductible and co-payment",
        "question": "Your question", "answer": "Answer", "calc": "Calculation", "sources": "Sources",
        "review": "Note: this answer is not confirmed, please check it.",
        "next": "Next steps",
        "next_phone": "Questions about your bill: Contact Center {phone} ({hours})",
        "next_advice": "Advice on deductible and insurance from a person: {contact} or agency: {agency}",
        "next_compare": "Compare premiums: {priminfo}",
        "short": "Short version (latest question). For the full summary use «Download as text».",
        "footer": "Prototype by Team Pythia (Hack Apertus Basel 2026), not an official CSS offer. "
                  "Pythia gives no product recommendation.",
    },
    "pt": {
        "box": "Levar o resumo e aconselhamento",
        "consent": "Quero descarregar o resumo ou enviá-lo eu mesmo por e-mail ou WhatsApp.",
        "privacy": "O Pythia não guarda nem envia nada. O e-mail e o WhatsApp abrem no seu aparelho com o texto; "
                   "decide se e a quem o envia. O WhatsApp é um serviço da Meta.",
        "download": "Descarregar como texto", "mail": "Enviar por e-mail", "whatsapp": "Enviar por WhatsApp",
        "advice_title": "Aconselhamento pessoal por uma pessoa",
        "advice_text": "O Pythia não recomenda franquia nem produto. Isso é feito por um consultor da CSS.",
        "contact": "Pedido de contacto", "agency": "Marcação numa agência",
        "title": "Pythia: resumo da sua conversa", "subject": "As minhas perguntas sobre franquia e participação",
        "question": "A sua pergunta", "answer": "Resposta", "calc": "Cálculo", "sources": "Fontes",
        "review": "Nota: esta resposta não está confirmada, verifique-a.",
        "next": "Próximos passos",
        "next_phone": "Perguntas sobre a sua fatura: Contact Center {phone} ({hours})",
        "next_advice": "Aconselhamento sobre franquia e seguro por uma pessoa: {contact} ou agência: {agency}",
        "next_compare": "Comparar prémios: {priminfo}",
        "short": "Versão curta (última pergunta). O resumo completo: «Descarregar como texto».",
        "footer": "Protótipo da equipa Pythia (Hack Apertus Basel 2026), não é uma oferta oficial da CSS. "
                  "O Pythia não recomenda produtos.",
    },
    "sq": {
        "box": "Merrni përmbledhjen dhe këshillim",
        "consent": "Dua ta shkarkoj përmbledhjen ose ta dërgoj vetë me e-mail ose WhatsApp.",
        "privacy": "Pythia nuk ruan dhe nuk dërgon asgjë. E-maili dhe WhatsApp hapen te ju me tekstin; "
                   "ju vendosni nëse dhe kujt ia dërgoni. WhatsApp është shërbim i Meta.",
        "download": "Shkarko si tekst", "mail": "Dërgo me e-mail", "whatsapp": "Dërgo me WhatsApp",
        "advice_title": "Këshillim personal nga një person",
        "advice_text": "Pythia nuk rekomandon franshizë apo produkt. Këtë e bën një këshilltar i CSS.",
        "contact": "Kërkesë për kontakt", "agency": "Takim në agjenci",
        "title": "Pythia: përmbledhje e bisedës suaj", "subject": "Pyetjet e mia për franshizën dhe pjesëmarrjen",
        "question": "Pyetja juaj", "answer": "Përgjigja", "calc": "Llogaritja", "sources": "Burimet",
        "review": "Shënim: kjo përgjigje nuk është e konfirmuar, ju lutemi kontrollojeni.",
        "next": "Hapat e ardhshëm",
        "next_phone": "Pyetje për faturën: Contact Center {phone} ({hours})",
        "next_advice": "Këshillim për franshizën dhe sigurimin nga një person: {contact} ose agjenci: {agency}",
        "next_compare": "Krahasoni primet: {priminfo}",
        "short": "Version i shkurtër (pyetja e fundit). Përmbledhja e plotë: «Shkarko si tekst».",
        "footer": "Prototip i ekipit Pythia (Hack Apertus Basel 2026), jo ofertë zyrtare e CSS. "
                  "Pythia nuk rekomandon produkte.",
    },
    "sr": {
        "box": "Ponesite sažetak i savjetovanje",
        "consent": "Želim sam preuzeti sažetak ili ga poslati e-mailom ili WhatsAppom.",
        "privacy": "Pythia ništa ne sprema i ništa ne šalje. E-mail i WhatsApp otvaraju se kod vas s tekstom; "
                   "vi odlučujete hoćete li ga i kome poslati. WhatsApp je usluga kompanije Meta.",
        "download": "Preuzmi kao tekst", "mail": "Pošalji e-mailom", "whatsapp": "Pošalji WhatsAppom",
        "advice_title": "Lično savjetovanje s osobom",
        "advice_text": "Pythia ne preporučuje franšizu ni proizvod. To radi savjetnik ili savjetnica CSS-a.",
        "contact": "Povratni poziv ili kontakt", "agency": "Termin u agenciji",
        "title": "Pythia: sažetak vašeg razgovora", "subject": "Moja pitanja o franšizi i participaciji",
        "question": "Vaše pitanje", "answer": "Odgovor", "calc": "Izračun", "sources": "Izvori",
        "review": "Napomena: ovaj odgovor nije potvrđen, molimo provjerite ga.",
        "next": "Sljedeći koraci",
        "next_phone": "Pitanja o računu: Contact Center {phone} ({hours})",
        "next_advice": "Savjetovanje o franšizi i osiguranju s osobom: {contact} ili agencija: {agency}",
        "next_compare": "Usporedite premije: {priminfo}",
        "short": "Kratka verzija (posljednje pitanje). Cijeli sažetak: «Preuzmi kao tekst».",
        "footer": "Prototip tima Pythia (Hack Apertus Basel 2026), nije službena ponuda CSS-a. "
                  "Pythia ne preporučuje proizvode.",
    },
    "es": {
        "box": "Llevarse el resumen y asesoramiento",
        "consent": "Quiero descargar el resumen o enviarlo yo mismo por correo o WhatsApp.",
        "privacy": "Pythia no guarda ni envía nada. El correo y WhatsApp se abren en su dispositivo con el texto; "
                   "usted decide si lo envía y a quién. WhatsApp es un servicio de Meta.",
        "download": "Descargar como texto", "mail": "Enviar por correo", "whatsapp": "Enviar por WhatsApp",
        "advice_title": "Asesoramiento personal con una persona",
        "advice_text": "Pythia no recomienda franquicias ni productos. Eso lo hace un asesor o una asesora de la CSS.",
        "contact": "Solicitar llamada o contacto", "agency": "Cita en una agencia",
        "title": "Pythia: resumen de su conversación", "subject": "Mis preguntas sobre franquicia y copago",
        "question": "Su pregunta", "answer": "Respuesta", "calc": "Cálculo", "sources": "Fuentes",
        "review": "Nota: esta respuesta no está confirmada, por favor revísela.",
        "next": "Próximos pasos",
        "next_phone": "Preguntas sobre su factura: Contact Center {phone} ({hours})",
        "next_advice": "Asesoramiento sobre franquicia y seguro con una persona: {contact} o agencia: {agency}",
        "next_compare": "Comparar primas: {priminfo}",
        "short": "Versión corta (última pregunta). El resumen completo: «Descargar como texto».",
        "footer": "Prototipo del equipo Pythia (Hack Apertus Basel 2026), no es una oferta oficial de la CSS. "
                  "Pythia no recomienda productos.",
    },
}

Labeler = Callable[[dict[str, Any], str], tuple[str, str]]


def text(language: str) -> dict[str, str]:
    return TEXT.get(language, TEXT["de"])


def add(history: list[dict[str, Any]], question: str, result: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep a shown answer for the summary (answered and needs_review only), newest last."""
    if result.get("status") not in ("answered", "needs_review"):
        return history
    history.append({"question": question, "result": result})
    del history[:-MAX_HISTORY]
    return history


def language_of(history: list[dict[str, Any]]) -> str:
    """Language of the latest answer (the caller's language), German if unknown."""
    if not history:
        return "de"
    language = str(history[-1]["result"].get("language") or "de")
    return language if language in TEXT else "de"


def _entry(item: dict[str, Any], language: str, label: Labeler | None) -> list[str]:
    t = text(language)
    result = item["result"]
    lines = [f"{t['question']}: {item['question'].strip()}", f"{t['answer']}: {str(result.get('answer', '')).strip()}"]
    if result.get("status") == "needs_review":
        lines.append(t["review"])
    calc = extras.calculation(result)
    if calc is not None:
        lines.append(f"{t['calc']}:")
        lines += [f"  - {step}" for step in extras.steps(calc, language)]
    citations = result.get("citations") or []
    if citations and label is not None:
        names = list(dict.fromkeys(", ".join(p for p in label(c, language) if p) for c in citations))
        lines.append(f"{t['sources']}: " + "; ".join(names))
    return lines


def summary(history: list[dict[str, Any]], language: str | None = None, label: Labeler | None = None,
            short: bool = False, now: datetime | None = None) -> str:
    """Plain-text summary of the conversation with next steps (no HTML, ready for mail and WhatsApp)."""
    language = language or language_of(history)
    t = text(language)
    now = now or datetime.now(ZoneInfo("Europe/Zurich"))
    items = history[-1:] if short else history
    lines = [t["title"], now.strftime("%d.%m.%Y %H:%M"), ""]
    if short and len(history) > 1:
        lines += [t["short"], ""]
    for number, item in enumerate(items, 1):
        if len(items) > 1:
            lines.append(f"{number}.")
        lines += _entry(item, language, label)
        lines.append("")
    hours = handover.CONTACT["customer_service"]["hours"].get(language, handover.CONTACT["customer_service"]["hours"]["de"])
    lines += [
        f"{t['next']}:",
        "- " + t["next_phone"].format(phone=PHONE, hours=hours),
        "- " + t["next_advice"].format(contact=CONTACT_FORM, agency=AGENCIES),
        "- " + t["next_compare"].format(priminfo=PRIMINFO),
        "",
        t["footer"],
    ]
    return "\n".join(lines)


def _fit(history: list[dict[str, Any]], language: str, label: Labeler | None, limit: int, encode) -> str:
    """Full summary if its link stays under the limit, else the short form, cut if still too long."""
    full = summary(history, language, label)
    if len(encode(full)) <= limit:
        return full
    short = summary(history, language, label, short=True)
    while len(encode(short)) > limit and len(short) > 200:
        short = short[: int(len(short) * 0.9)].rstrip() + " …"
    return short


def mail_link(history: list[dict[str, Any]], language: str | None = None, label: Labeler | None = None) -> str:
    """mailto: link with subject and body; no recipient, the caller chooses it."""
    language = language or language_of(history)
    body = _fit(history, language, label, MAIL_LIMIT, lambda s: quote(s, safe=""))
    return f"mailto:?subject={quote(text(language)['subject'], safe='')}&body={quote(body, safe='')}"


def whatsapp_link(history: list[dict[str, Any]], language: str | None = None, label: Labeler | None = None) -> str:
    """wa.me link that opens WhatsApp with the text; the caller picks the chat and sends."""
    language = language or language_of(history)
    body = _fit(history, language, label, WHATSAPP_LIMIT, lambda s: quote(s, safe=""))
    return f"https://wa.me/?text={quote(body, safe='')}"


# --- Printable page (PDF via the browser's "Save as PDF") and a requested appointment ---------------
# The live server has no PDF library; a self-contained HTML page with a print button gives the same
# result on laptop and phone without a new dependency (05.12.2026, Tim/Jack: "Zusammenfassung als PDF").
# The appointment is a request, not a booking: Pythia has no access to the CSS calendar. The caller
# copies the prepared text into the CSS contact form (or sends it by own mail); the CSS confirms.

EXTRA: dict[str, dict[str, str]] = {
    "de": {"pdf": "Als PDF speichern (Druckansicht)", "print": "Drucken / als PDF speichern",
           "appt_title": "Wunschtermin für eine Beratung", "appt_day": "Wunschtag", "appt_slot": "Zeitfenster",
           "am": "Vormittag", "pm": "Nachmittag", "appt_channel": "Wie?", "callback": "Rückruf",
           "visit": "Gespräch in einer Agentur", "appt_text": "Ihr vorbereiteter Text (kopieren und ins Kontaktformular einfügen):",
           "appt_form": "Kontaktformular der CSS öffnen", "appt_mail": "Per eigener Mail senden",
           "appt_note": "Das ist eine Anfrage, keine Buchung: Der Termin gilt erst, wenn die CSS ihn bestätigt. Pythia speichert und sendet nichts.",
           "appt_subject": "Anfrage Beratungstermin", "appt_line": "Ich wünsche eine Beratung zu Franchise und Selbstbehalt: {channel}, am {day}, {slot}."},
    "fr": {"pdf": "Enregistrer en PDF (aperçu)", "print": "Imprimer / enregistrer en PDF",
           "appt_title": "Rendez-vous souhaité pour un conseil", "appt_day": "Jour souhaité", "appt_slot": "Plage horaire",
           "am": "Matin", "pm": "Après-midi", "appt_channel": "Comment ?", "callback": "Rappel téléphonique",
           "visit": "Entretien en agence", "appt_text": "Votre texte préparé (à copier dans le formulaire de contact) :",
           "appt_form": "Ouvrir le formulaire de contact CSS", "appt_mail": "Envoyer par mon e-mail",
           "appt_note": "Ceci est une demande, pas une réservation : le rendez-vous n'est valable qu'après confirmation par la CSS. Pythia n'enregistre et n'envoie rien.",
           "appt_subject": "Demande de rendez-vous conseil", "appt_line": "Je souhaite un conseil sur la franchise et la quote-part : {channel}, le {day}, {slot}."},
    "it": {"pdf": "Salva come PDF (anteprima)", "print": "Stampa / salva come PDF",
           "appt_title": "Appuntamento desiderato per una consulenza", "appt_day": "Giorno desiderato", "appt_slot": "Fascia oraria",
           "am": "Mattina", "pm": "Pomeriggio", "appt_channel": "Come?", "callback": "Richiamata",
           "visit": "Colloquio in agenzia", "appt_text": "Il testo preparato (da copiare nel modulo di contatto):",
           "appt_form": "Apri il modulo di contatto CSS", "appt_mail": "Invia con la mia e-mail",
           "appt_note": "È una richiesta, non una prenotazione: l'appuntamento vale solo dopo la conferma della CSS. Pythia non salva e non invia nulla.",
           "appt_subject": "Richiesta appuntamento consulenza", "appt_line": "Desidero una consulenza su franchigia e aliquota percentuale: {channel}, il {day}, {slot}."},
    "en": {"pdf": "Save as PDF (print view)", "print": "Print / save as PDF",
           "appt_title": "Preferred appointment for advice", "appt_day": "Preferred day", "appt_slot": "Time window",
           "am": "Morning", "pm": "Afternoon", "appt_channel": "How?", "callback": "Call back",
           "visit": "Meeting at an agency", "appt_text": "Your prepared text (copy it into the contact form):",
           "appt_form": "Open the CSS contact form", "appt_mail": "Send by my own e-mail",
           "appt_note": "This is a request, not a booking: the appointment only stands once the CSS confirms it. Pythia stores and sends nothing.",
           "appt_subject": "Request for an advice appointment", "appt_line": "I would like advice on the deductible and co-payment: {channel}, on {day}, {slot}."},
    "pt": {"pdf": "Guardar como PDF (pré-visualização)", "print": "Imprimir / guardar como PDF",
           "appt_title": "Marcação desejada para aconselhamento", "appt_day": "Dia desejado", "appt_slot": "Período",
           "am": "Manhã", "pm": "Tarde", "appt_channel": "Como?", "callback": "Chamada de volta",
           "visit": "Conversa numa agência", "appt_text": "O seu texto preparado (copie para o formulário de contacto):",
           "appt_form": "Abrir o formulário de contacto da CSS", "appt_mail": "Enviar pelo meu e-mail",
           "appt_note": "É um pedido, não uma marcação: só fica válido depois de a CSS confirmar. A Pythia não guarda nem envia nada.",
           "appt_subject": "Pedido de marcação de aconselhamento", "appt_line": "Gostaria de aconselhamento sobre a franquia e a participação: {channel}, no dia {day}, {slot}."},
    "sq": {"pdf": "Ruaj si PDF (pamje printimi)", "print": "Printo / ruaj si PDF",
           "appt_title": "Termin i dëshiruar për këshillim", "appt_day": "Dita e dëshiruar", "appt_slot": "Orari",
           "am": "Paradite", "pm": "Pasdite", "appt_channel": "Si?", "callback": "Të më telefonojnë",
           "visit": "Takim në një agjenci", "appt_text": "Teksti juaj i përgatitur (kopjojeni në formularin e kontaktit):",
           "appt_form": "Hap formularin e kontaktit të CSS", "appt_mail": "Dërgo me emailin tim",
           "appt_note": "Kjo është një kërkesë, jo rezervim: termini vlen vetëm pasi ta konfirmojë CSS. Pythia nuk ruan dhe nuk dërgon asgjë.",
           "appt_subject": "Kërkesë për termin këshillimi", "appt_line": "Dëshiroj këshillim për franshizën dhe pjesëmarrjen: {channel}, më {day}, {slot}."},
    "sr": {"pdf": "Sačuvaj kao PDF (pregled za štampu)", "print": "Štampaj / sačuvaj kao PDF",
           "appt_title": "Željeni termin za savjetovanje", "appt_day": "Željeni dan", "appt_slot": "Vrijeme",
           "am": "Prijepodne", "pm": "Poslijepodne", "appt_channel": "Kako?", "callback": "Povratni poziv",
           "visit": "Razgovor u agenciji", "appt_text": "Vaš pripremljeni tekst (kopirajte ga u kontakt formular):",
           "appt_form": "Otvori kontakt formular CSS-a", "appt_mail": "Pošalji svojim e-mailom",
           "appt_note": "Ovo je zahtjev, ne rezervacija: termin važi tek kada ga CSS potvrdi. Pythia ništa ne čuva i ne šalje.",
           "appt_subject": "Zahtjev za termin savjetovanja", "appt_line": "Želim savjet o franšizi i učešću: {channel}, dana {day}, {slot}."},
    "es": {"pdf": "Guardar como PDF (vista de impresión)", "print": "Imprimir / guardar como PDF",
           "appt_title": "Cita deseada para asesoramiento", "appt_day": "Día deseado", "appt_slot": "Franja horaria",
           "am": "Mañana", "pm": "Tarde", "appt_channel": "¿Cómo?", "callback": "Que me llamen",
           "visit": "Reunión en una agencia", "appt_text": "Su texto preparado (cópielo en el formulario de contacto):",
           "appt_form": "Abrir el formulario de contacto de la CSS", "appt_mail": "Enviar con mi e-mail",
           "appt_note": "Es una solicitud, no una reserva: la cita solo vale cuando la CSS la confirma. Pythia no guarda ni envía nada.",
           "appt_subject": "Solicitud de cita de asesoramiento", "appt_line": "Deseo asesoramiento sobre la franquicia y la participación: {channel}, el {day}, {slot}."},
}
for _language, _texts in EXTRA.items():
    TEXT[_language].update(_texts)


def _esc(value: str) -> str:
    return html.escape(value, quote=True)


def html_page(history: list[dict[str, Any]], language: str | None = None, label: Labeler | None = None,
              now: datetime | None = None) -> str:
    """Self-contained printable page of the summary; the browser saves it as PDF ("Print" > "Save as PDF")."""
    language = language or language_of(history)
    t = text(language)
    lines = summary(history, language, label, now=now).split("\n")
    title, stamp, body = lines[0], lines[1], lines[2:]
    parts: list[str] = []
    in_list = False
    for line in body:
        is_item = line.startswith("  - ") or line.startswith("- ")
        if in_list and not is_item:
            parts.append("</ul>")
            in_list = False
        if not line.strip():
            continue
        if is_item:
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{_esc(line.lstrip(' -'))}</li>")
        elif line.rstrip(".").isdigit():
            parts.append(f"<h2>{_esc(line)}</h2>")
        elif line.rstrip().endswith(":") and len(line) < 60:
            parts.append(f"<h3>{_esc(line.rstrip(':'))}</h3>")
        else:
            parts.append(f"<p>{_esc(line)}</p>")
    if in_list:
        parts.append("</ul>")
    content = "\n".join(parts)
    return f"""<!DOCTYPE html>
<html lang="{_esc(language)}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
 body{{font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color:#1d1d1b;max-width:760px;margin:24px auto;padding:0 20px;line-height:1.5}}
 header{{border-bottom:3px solid #003c71;margin-bottom:16px;padding-bottom:8px}}
 h1{{color:#003c71;font-size:1.4em;margin:0}} .stamp{{color:#666;font-size:.9em}}
 h2{{color:#003c71;font-size:1.1em;margin-top:20px}} h3{{font-size:1em;margin:12px 0 4px}}
 p{{margin:4px 0}} ul{{margin:4px 0 8px 20px;padding:0}}
 button{{background:#003c71;color:#fff;border:0;border-radius:6px;padding:10px 16px;font-size:1em;cursor:pointer;margin:8px 0 16px}}
 @media print{{button{{display:none}} body{{margin:0}}}}
</style></head><body>
<header><h1>{_esc(title)}</h1><div class="stamp">{_esc(stamp)}</div></header>
<button onclick="window.print()">{_esc(t["print"])}</button>
{content}
</body></html>"""


def appointment_text(history: list[dict[str, Any]], day: str, slot: str, channel: str,
                     language: str | None = None, label: Labeler | None = None) -> str:
    """Prepared request for a CSS advisor: preferred day, time window, channel, short summary.
    No name, phone or address: the caller adds them in the CSS form."""
    language = language or language_of(history)
    t = text(language)
    request = t["appt_line"].format(channel=t[channel], day=day, slot=t[slot])
    return request + "\n\n" + summary(history, language, label, short=True)


def appointment_mail(history: list[dict[str, Any]], day: str, slot: str, channel: str,
                     language: str | None = None, label: Labeler | None = None) -> str:
    """mailto: link with the request; no recipient, the caller chooses it."""
    language = language or language_of(history)
    body = appointment_text(history, day, slot, channel, language, label)
    while len(quote(body, safe="")) > MAIL_LIMIT and len(body) > 200:
        body = body[: int(len(body) * 0.9)].rstrip() + " …"
    return f"mailto:?subject={quote(text(language)['appt_subject'], safe='')}&body={quote(body, safe='')}"
