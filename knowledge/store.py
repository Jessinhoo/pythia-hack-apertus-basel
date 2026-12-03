"""Minimal keyword retrieval (BM25) over Markdown files in `knowledge/docs/`.

Placeholder until HA08 (RAG with embeddings) lands. The interface is what the
rest of the code depends on, see docs/schnittstellen.md, section 3:

    search(query, k) -> list[{"id", "text", "location", "score"}]

Chunks are paragraphs; `location` is the nearest Markdown heading.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent / "docs"
_TOKEN = re.compile(r"\w+", flags=re.UNICODE)


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    location: str


def tokenize(text: str) -> list[str]:
    return [token for token in _TOKEN.findall(text.lower()) if len(token) > 1]


def load_chunks(docs_dir: Path = DOCS_DIR) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.glob("*.md")):
        heading = path.stem
        index = 0
        for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
            block = block.strip()
            if not block:
                continue
            if block.startswith("#"):
                first, _, rest = block.partition("\n")
                heading = first.lstrip("#").strip()
                block = rest.strip()
                if not block:
                    continue
            chunks.append(Chunk(id=f"{path.name}#{index}", text=block, location=heading))
            index += 1
    return chunks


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


def search(query: str, k: int = 3) -> list[dict]:
    return default_index().search(query, k)
