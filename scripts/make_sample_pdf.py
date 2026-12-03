"""Generate the synthetic two-page sample PDF in data/docs/ (for RAG page tests).

Usage: python scripts/make_sample_pdf.py
The content is invented; it exists to check that answers cite the right page.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

OUT = Path(__file__).resolve().parent.parent / "data" / "docs" / "abfall_merkblatt_de.pdf"

TITLE = "Merkblatt Abfall Gemeinde Musterhausen (synthetisch)"
PAGES = [
    [
        ("h1", TITLE),
        ("p", "Synthetisches Beispieldokument für die Demo. Musterhausen und alle Angaben sind erfunden."),
        ("h2", "Kehricht"),
        (
            "p",
            "Kehricht gehört in den offiziellen Gebührensack. Der 35-Liter-Sack kostet CHF 2.50, "
            "der 60-Liter-Sack CHF 4.20. Die Säcke gibt es in allen Lebensmittelgeschäften der Gemeinde.",
        ),
        (
            "p",
            "Die Kehrichtabfuhr ist jeden Dienstag. Die Säcke müssen bis 7 Uhr am Strassenrand stehen, "
            "nicht am Vorabend, damit Tiere sie nicht aufreissen.",
        ),
    ],
    [
        ("h2", "Grüngut"),
        (
            "p",
            "Grüngut wird von April bis November jeden Mittwoch abgeholt, von Dezember bis März jeden "
            "zweiten Mittwoch. Der Container braucht eine Jahresvignette für CHF 80.",
        ),
        ("h2", "Sonderabfall"),
        (
            "p",
            "Altöl, Farben, Batterien und Chemikalien gehören nicht in den Kehricht. Sie werden am "
            "Sammeltag im Werkhof gratis angenommen, jeweils am ersten Samstag im Monat von 9 bis 12 Uhr.",
        ),
    ],
]
SIZES = {"h1": 16, "h2": 13, "p": 11}


def main() -> None:
    doc = pymupdf.open()
    for blocks in PAGES:
        page = doc.new_page()
        html = "".join(f"<{kind}>{text}</{kind}>" for kind, text in blocks)
        css = " ".join(f"{k} {{ font-size: {v}pt; font-family: sans-serif; }}" for k, v in SIZES.items())
        page.insert_htmlbox(pymupdf.Rect(56, 56, 540, 790), html, css=css)
    doc.set_metadata({"title": TITLE, "author": "Team Pythia (synthetic sample)"})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
