"""Knowledge retrieval: the one entry point is `search` (docs/schnittstellen.md, section 3).

    search(query, k) -> list[{"id", "text", "location", "score"}], best first

Two backends, same chunks, same ids and locations (chunking: knowledge/ingest.py):

- ``vector`` (HA08): local bge-m3 embeddings, see knowledge/vector.py. Used as
  soon as an index exists (`python -m knowledge.ingest`, run_demo.sh builds it).
  Returns [] when nothing is relevant enough, so the pipeline abstains.
- ``bm25`` (HA07 placeholder): keyword search, no model download. Fallback
  while no index is built, e.g. in a fresh clone or in mock mode.

Documents: RAG_DOCS_DIRS (default data/docs, data/raw); PDF, Markdown, TXT.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from knowledge import ingest, vector

_TOKEN = re.compile(r"\w+", flags=re.UNICODE)


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    location: str
    title: str = ""


def tokenize(text: str) -> list[str]:
    return [token for token in _TOKEN.findall(text.lower()) if len(token) > 1]


def load_chunks() -> list[Chunk]:
    """All chunks of all documents, chunked exactly like the vector index."""
    return [
        Chunk(id=c["id"], text=c["text"], location=c["location"], title=c["title"])
        for path in ingest.find_documents()
        for c in ingest.chunk_document(path)
    ]


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(f"{c.location} {c.text}")) for c in chunks]
        self.lengths = [sum(doc.values()) for doc in self.docs]
        self.avg_len = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df: Counter[str] = Counter()
        for doc in self.docs:
            df.update(doc.keys())
        n = len(self.docs)
        self.idf = {term: math.log(1 + (n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    def search(self, query: str, k: int = 3) -> list[dict]:
        terms = tokenize(query)
        scored = []
        for chunk, doc, length in zip(self.chunks, self.docs, self.lengths):
            score = 0.0
            for term in terms:
                tf = doc.get(term, 0)
                if not tf:
                    continue
                norm = tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / self.avg_len))
                score += self.idf.get(term, 0.0) * norm
            if score > 0:
                scored.append((score, chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {"id": c.id, "text": c.text, "location": c.location, "score": round(s, 3)}
            for s, c in scored[: max(1, k)]
        ]


@lru_cache(maxsize=1)
def default_index() -> BM25Index:
    return BM25Index(load_chunks())


def backend() -> str:
    """Active search backend: 'vector' if an index is built, else 'bm25'."""
    return "vector" if vector.is_ready() else "bm25"


def search(query: str, k: int = 3) -> list[dict]:
    if backend() == "vector":
        return vector.search(query, k)
    return default_index().search(query, k)


def _chunk_titles() -> list[dict[str, str]]:
    """{"id", "title"} of every chunk in the active backend."""
    if vector.is_ready():
        return vector.load()[0]
    return [{"id": c.id, "title": c.title} for c in default_index().chunks]


def document_title(source_id: str) -> str:
    """Title of the document a chunk id belongs to (for display), else the file name."""
    for chunk in _chunk_titles():
        if chunk["id"] == source_id:
            return chunk["title"]
    return source_id.split("#", 1)[0]


def document_titles() -> list[str]:
    """Titles of all searchable documents, once each, in index order (for display)."""
    return list(dict.fromkeys(c["title"] or c["id"].split("#", 1)[0] for c in _chunk_titles()))
