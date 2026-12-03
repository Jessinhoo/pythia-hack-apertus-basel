"""Retrieval smoke test on the synthetic sample documents in data/docs/.

Usage: python -m eval.rag_smoke
Checks knowledge.store.search only (no LLM call): the expected file and
location (page and/or heading) must be among the top TOP_N hits; questions
without a source must return no hit. Covers German questions, cross-lingual
questions (FR/IT -> DE, DE -> FR) and a number lookup. Exit code 1 on failure.
Needs the vector index (python -m knowledge.ingest); the BM25 fallback has no
relevance gate, so the "no source" cases only hold for the vector backend.
"""

from __future__ import annotations

import sys

from knowledge import store

TOP_N = 3

# (case, question, expected file prefix or None for "no source", expected location fragment)
CASES = [
    ("DE, page 1", "Wie viel kostet ein 35-Liter-Kehrichtsack?", "abfall_merkblatt", "Seite 1 · Kehricht"),
    ("DE, page 2", "Wann wird Altöl angenommen?", "abfall_merkblatt", "Seite 2 · Sonderabfall"),
    ("DE, section", "Wie lange darf ich eine DVD behalten?", "bibliothek", "3.1"),
    ("FR -> DE source", "Combien de fois puis-je prolonger un prêt à la bibliothèque ?", "bibliothek", "3.2"),
    ("DE -> FR source", "Wie lange darf mein Velo im Veloparkplatz stehen?", "parking_velos", "Durée"),
    ("IT -> DE source", "Quanto costa la multa per un libro restituito in ritardo?", "bibliothek", "4.1"),
    ("number", "Was steht in Abschnitt 4.2?", "bibliothek", "4.2"),
    ("DE (HA07 sample)", "Wie hoch ist der Selbstbehalt bei Diebstahl?", "sample_de", "Selbstbehalt"),
    ("FR (HA07 sample)", "Quel est le délai pour la déclaration de sinistre ?", "sample_fr", ""),
    ("no source", "Wer hat die Fussball-WM 2010 gewonnen?", None, None),
    ("no source", "Wie funktioniert die Photosynthese bei Pflanzen?", None, None),
]


def main() -> int:
    if store.backend() != "vector":
        print("No vector index. Run: python -m knowledge.ingest")
        return 1
    failed = 0
    for name, question, file_prefix, where in CASES:
        hits = store.search(question, TOP_N)
        if file_prefix is None:
            ok = not hits
            got = "no source" if ok else f"{hits[0]['id']} (score {hits[0]['score']})"
        else:
            rank = next(
                (n for n, h in enumerate(hits, start=1) if h["id"].startswith(file_prefix) and where in h["location"]),
                None,
            )
            ok = rank is not None
            hit = hits[rank - 1] if ok else (hits[0] if hits else None)
            got = f"rank {rank or '-'} | {hit['id']} | {hit['location']} | score {hit['score']}" if hit else "no source"
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:17} {question[:52]:52} -> {got}")
    print(f"\n{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
