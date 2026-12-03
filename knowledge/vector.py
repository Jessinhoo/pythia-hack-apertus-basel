"""Vector search over the index built by knowledge/ingest.py.

Called through knowledge.store.search (docs/schnittstellen.md, section 3);
returns the same format: [{"id", "text", "location", "score"}], best first.

Ranking: cosine similarity of local bge-m3 embeddings, plus CODE_BOOST if the
chunk (text or heading) contains a number/code from the query verbatim, e.g.
"4.2" or "35"; embeddings tend to miss those. Relevance gate: a chunk counts if
its similarity is at least RAG_MIN_SCORE or it has such an exact match, so an
empty list means "no source" and the pipeline abstains.

BM25 fusion was measured and dropped: on a small multilingual corpus it ranks
documents in the query's language first (function words) and broke
cross-lingual retrieval (ADR 0003).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from knowledge import config

TOKEN = re.compile(r"\w+(?:[.,/-]\w+)*", re.UNICODE)
CODE_BOOST = 0.2
FILES = ("chunks.jsonl", "embeddings.npy", "manifest.json")


def codes(text: str) -> set[str]:
    """Tokens with a digit: section numbers, amounts, article numbers."""
    return {t.lower() for t in TOKEN.findall(text) if any(ch.isdigit() for ch in t)}


def is_ready() -> bool:
    """True if an index has been built (python -m knowledge.ingest)."""
    return all((config.INDEX_DIR / name).exists() for name in FILES)


@lru_cache(maxsize=1)
def load() -> tuple[list[dict[str, Any]], Any, list[set[str]]]:
    """Chunks (with metadata), embedding matrix, number/code tokens per chunk."""
    import numpy as np

    with (config.INDEX_DIR / "chunks.jsonl").open(encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    vectors = np.load(config.INDEX_DIR / "embeddings.npy")
    chunk_codes = [codes(f"{c.get('section') or ''} {c['text']}") for c in chunks]
    return chunks, vectors, chunk_codes


def search(query: str, k: int = 3, language: str | None = None) -> list[dict[str, Any]]:
    """Up to k relevant chunks for `query`, best first; [] if none passes the gate."""
    if not query.strip() or not is_ready():
        return []
    chunks, vectors, chunk_codes = load()
    if not chunks:
        return []

    from core.model import embed

    similarity = vectors @ embed([query], query=True)[0]
    query_codes = codes(query)

    ranked = []
    for i, chunk in enumerate(chunks):
        if language is not None and chunk.get("language") != language:
            continue
        exact = bool(query_codes & chunk_codes[i])
        if similarity[i] >= config.MIN_SCORE or exact:
            ranked.append((float(similarity[i]) + (CODE_BOOST if exact else 0.0), i))
    ranked.sort(reverse=True)

    return [
        {
            "id": chunks[i]["id"],
            "text": chunks[i]["text"],
            "location": chunks[i]["location"],
            "score": round(score, 3),
        }
        for score, i in ranked[: max(1, k)]
    ]
