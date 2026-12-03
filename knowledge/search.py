"""Vector search over the knowledge index, with a boost for exact numbers/codes.

Interface (proposal for docs/schnittstellen.md, section 3):

    search(query, k=5, language=None) -> list[dict]

Each hit: {"text", "score", "doc_id", "title", "page", "section", "language",
"source_path"}, best first. `score` is the cosine similarity of the vector
search (0..1). An empty list means "no source": nothing passed the relevance
gate, and the caller must not answer as if it had a source.

Ranking: cosine similarity, plus CODE_BOOST if the chunk (text or section
heading) contains a number/code from the query verbatim, e.g. "4.2" or "35".
Embeddings tend to miss those. BM25 was tried and dropped: on a small,
multilingual corpus it ranks documents in the query's language first because
of function words, and so broke cross-lingual retrieval (see ADR 0002).

Relevance gate: a chunk counts if its cosine similarity is at least
RAG_MIN_SCORE, or if it contains such a number/code.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any

from knowledge import config

TOKEN = re.compile(r"\w+(?:[.,/-]\w+)*", re.UNICODE)
CODE_BOOST = 0.2


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN.findall(text)]


def codes(text: str) -> set[str]:
    """Tokens with a digit: section numbers, amounts, article numbers."""
    return {t for t in tokenize(text) if any(ch.isdigit() for ch in t)}


def is_ready() -> bool:
    """True if an index has been built (python -m knowledge.ingest)."""
    return all(
        (config.INDEX_DIR / name).exists() for name in ("chunks.jsonl", "embeddings.npy", "manifest.json")
    )


@lru_cache(maxsize=1)
def _load() -> tuple[list[dict[str, Any]], Any, list[set[str]]]:
    import numpy as np

    with (config.INDEX_DIR / "chunks.jsonl").open(encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    vectors = np.load(config.INDEX_DIR / "embeddings.npy")
    chunk_codes = [codes(f"{c['section'] or ''} {c['text']}") for c in chunks]
    return chunks, vectors, chunk_codes


def reload() -> None:
    """Forget the cached index (after a rebuild)."""
    _load.cache_clear()


def search(query: str, k: int = 5, language: str | None = None) -> list[dict[str, Any]]:
    """Return up to k relevant chunks for `query`, best first; [] if none."""
    if not query.strip() or not is_ready():
        return []
    chunks, vectors, chunk_codes = _load()
    if not chunks:
        return []

    from core.model import embed

    dense = vectors @ embed([query], query=True)[0]
    query_codes = codes(query)

    ranked = []
    for i, chunk in enumerate(chunks):
        if language is not None and chunk["language"] != language:
            continue
        exact = bool(query_codes & chunk_codes[i])
        if dense[i] >= config.MIN_SCORE or exact:
            ranked.append((float(dense[i]) + (CODE_BOOST if exact else 0.0), i))
    ranked.sort(reverse=True)

    return [
        {
            "text": chunks[i]["text"],
            "score": round(float(dense[i]), 3),
            "doc_id": chunks[i]["doc_id"],
            "title": chunks[i]["title"],
            "page": chunks[i]["page"],
            "section": chunks[i]["section"],
            "language": chunks[i]["language"],
            "source_path": chunks[i]["source_path"],
        }
        for _, i in ranked[:k]
    ]
