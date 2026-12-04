"""Phone numbers and web addresses in answers are clickable (tel:, https:), amounts are not."""

from app.links import linkify


def test_customer_service_number_becomes_tel_link():
    out = linkify("Persönlich berät Sie das CSS-Kundencenter unter 0844 277 277 (Mo–Fr 8–18 Uhr).")
    assert '<a class="py-link" href="tel:+41844277277">0844 277 277</a>' in out


def test_international_medical_line():
    out = linkify("Die CSS ist rund um die Uhr unter +41 58 277 77 77 erreichbar.")
    assert 'href="tel:+41582777777"' in out


def test_emergency_144_in_all_languages():
    for text in ("Bitte rufen Sie sofort die Notrufnummer 144 an.", "Appelez immédiatement le 144.",
                 "Chiami subito il 144.", "Please call the emergency number 144 right away.",
                 "Im Notfall wählen Sie 144."):
        assert 'href="tel:144"' in linkify(text), text


def test_amounts_are_never_links():
    for text in ("Sie zahlen CHF 144.", "Rechnung 1'000 Franken, Franchise 300 Franken.",
                 "Selbstbehalt höchstens CHF 700, Kinder 350.", "Total 0844277277000 Punkte"):
        assert "<a " not in linkify(text), text


def test_urls_and_domains_open_in_new_tab():
    out = linkify("Prämien vergleicht der Bund auf https://www.priminfo.admin.ch, Ihre Prämie auf css.ch.")
    assert 'href="https://www.priminfo.admin.ch" target="_blank"' in out
    assert 'href="https://www.css.ch" target="_blank"' in out
    assert out.endswith("</a>.")  # trailing full stop stays outside the link


def test_text_is_escaped():
    out = linkify('<script>alert(1)</script> 0844 277 277')
    assert "<script>" not in out and "&lt;script&gt;" in out
