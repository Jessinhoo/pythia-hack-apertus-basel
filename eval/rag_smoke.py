"""Retrieval smoke test on the synthetic sample documents in data/docs/.

Usage: python -m eval.rag_smoke
Checks retrieval only (no LLM call): the expected document and page/section
must be among the top TOP_N hits (the model sees RAG_TOP_K of them); questions
without a source must return no hit. Covers German questions, cross-lingual
questions (FR/IT -> DE, DE -> FR) and a number lookup. Exit code 1 on failure.
"""

from __future__ import annotations

import sys

from knowledge.search import is_ready, search

TOP_N = 3

# (case, question, expected title fragment or None for "no source", expected page, expected section fragment)
CASES = [
    ("DE, page", "Wie viel kostet ein 35-Liter-Kehrichtsack?", "Abfall", 1, "Kehricht"),
    ("DE, page 2", "Wann wird Altöl angenommen?", "Abfall", 2, "Sonderabfall"),
    ("DE, section", "Wie lange darf ich eine DVD behalten?", "Ausleihreglement", None, "3.1"),
    ("FR -> DE source", "Combien de fois puis-je prolonger un prêt à la bibliothèque ?", "Ausleihreglement", None, "3.2"),
    ("DE -> FR source", "Wie lange darf mein Velo im Veloparkplatz stehen?", "parking", None, "Durée"),
    ("IT -> DE source", "Quanto costa la multa per un libro restituito in ritardo?", "Ausleihreglement", None, "4.1"),
    ("number", "Was steht in Abschnitt 4.2?", "Ausleihreglement", None, "4.2"),
    ("no source", "Wer hat die Fussball-WM 2010 gewonnen?", None, None, None),
    ("no source", "Wie funktioniert die Photosynthese bei Pflanzen?", None, None, None),
]


def main() -> int:
    if not is_ready():
        print("No knowledge index. Run: python -m knowledge.ingest")
        return 1
    failed = 0
    for name, question, title, page, section in CASES:
        hits = search(question, k=TOP_N)
        if title is None:
            ok = not hits
            got = "no source" if ok else f"{hits[0]['title']} (score {hits[0]['score']})"
        else:
            rank = next(
                (
                    n
                    for n, hit in enumerate(hits, start=1)
                    if title.lower() in hit["title"].lower()
                    and (page is None or hit["page"] == page)
                    and (section is None or section.lower() in (hit["section"] or "").lower())
                ),
                None,
            )
            ok = rank is not None
            hit = hits[rank - 1] if ok else (hits[0] if hits else None)
            got = (
                f"rank {rank or '-'} | {hit['title'][:32]} | p={hit['page']} | {hit['section']} | score {hit['score']}"
                if hit
                else "no source"
            )
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:16} {question[:55]:55} -> {got}")
    print(f"\n{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
