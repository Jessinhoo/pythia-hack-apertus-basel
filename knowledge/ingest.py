"""Build the knowledge index from the documents in RAG_DOCS_DIRS.

Usage:
    python -m knowledge.ingest              # always rebuild
    python -m knowledge.ingest --if-stale   # rebuild only if documents changed

Steps: PDF -> text per page (page number kept), Markdown/TXT as is; split at
headings and paragraphs into chunks of ~CHUNK_CHARS; detect the language per
chunk; embed with the local embedding model (core.model.embed); write
chunks.jsonl, embeddings.npy and manifest.json to INDEX_DIR.

Chunk ids follow docs/schnittstellen.md, section 3: "<file>#<n>", the file
path relative to its document folder (just the name for top-level files).
`location` is the page and/or heading, e.g. "Seite 2 · Sonderabfall".
The same chunking feeds the BM25 fallback in knowledge/store.py.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from knowledge import config

INDEX_FORMAT = 2  # bump when the chunk fields change, forces a rebuild
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


# --- Reading -------------------------------------------------------------------
def find_documents() -> list[Path]:
    files: list[Path] = []
    for folder in config.DOCS_DIRS:
        if folder.is_dir():
            files += [
                p
                for p in folder.rglob("*")
                if p.is_file() and p.suffix.lower() in config.SUFFIXES and not p.name.startswith(".")
            ]
    return sorted(files)


def file_id(path: Path) -> str:
    """Path relative to its document folder, e.g. "sample_de.md"."""
    for folder in config.DOCS_DIRS:
        if path.is_relative_to(folder):
            return path.relative_to(folder).as_posix()
    return path.name


def location(page: int | None, section: str | None, title: str) -> str:
    """Human-readable place in the document: page and/or heading."""
    parts = [f"Seite {page}" if page else "", section or ""]
    return " · ".join(p for p in parts if p) or title


def read_pages(path: Path) -> list[tuple[int | None, str]]:
    """Return (page number, markdown text) pairs. Text files have page None."""
    if path.suffix.lower() != ".pdf":
        return [(None, path.read_text(encoding="utf-8", errors="replace"))]
    try:
        import pymupdf4llm

        pages = pymupdf4llm.to_markdown(str(path), page_chunks=True, show_progress=False)
        return [(i + 1, page.get("text", "")) for i, page in enumerate(pages)]
    except Exception:  # noqa: BLE001 - fall back to plain text extraction
        import pymupdf

        with pymupdf.open(path) as doc:
            return [(i + 1, page.get_text()) for i, page in enumerate(doc)]


def doc_title(path: Path, pages: list[tuple[int | None, str]]) -> str:
    """First level-1 heading, else the file name."""
    for _, text in pages:
        for line in text.splitlines():
            match = HEADING.match(line.strip())
            if match and len(match.group(1)) == 1:
                return clean_inline(match.group(2))
    return path.stem.replace("_", " ")


def clean_inline(text: str) -> str:
    """Drop Markdown emphasis markers that PDF conversion adds to headings."""
    return re.sub(r"[*_`]+", "", text).strip()


# --- Chunking --------------------------------------------------------------------
def sections(text: str, current: str | None) -> Iterator[tuple[str | None, list[str]]]:
    """Yield (section heading, paragraphs). The section carries over pages."""
    paragraphs: list[str] = []
    buffer: list[str] = []

    def flush_paragraph() -> None:
        if buffer:
            paragraphs.append("\n".join(buffer).strip())
            buffer.clear()

    for line in text.splitlines():
        match = HEADING.match(line.strip())
        if match:
            flush_paragraph()
            if paragraphs:
                yield current, paragraphs
                paragraphs = []
            current = clean_inline(match.group(2))
        elif line.strip():
            buffer.append(line.rstrip())
        else:
            flush_paragraph()
    flush_paragraph()
    if paragraphs:
        yield current, paragraphs
    else:
        yield current, []  # keeps the last heading for the next page


def split_long(paragraph: str) -> list[str]:
    """Split a paragraph longer than CHUNK_CHARS at sentence ends."""
    if len(paragraph) <= config.CHUNK_CHARS:
        return [paragraph]
    parts, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        if current and len(current) + len(sentence) + 1 > config.CHUNK_CHARS:
            parts.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    # A single sentence can still be too long: cut hard.
    return [p[i : i + config.CHUNK_CHARS] for p in parts for i in range(0, len(p), config.CHUNK_CHARS)]


def pack(paragraphs: list[str]) -> list[str]:
    """Pack paragraphs into chunks; repeat a short last paragraph as overlap."""
    chunks: list[str] = []
    current: list[str] = []
    for paragraph in (p for para in paragraphs for p in split_long(para)):
        if current and len("\n\n".join([*current, paragraph])) > config.CHUNK_CHARS:
            chunks.append("\n\n".join(current))
            tail = current[-1]
            current = [tail] if len(tail) <= config.OVERLAP_CHARS else []
        current.append(paragraph)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def detect_language(text: str) -> str:
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0  # deterministic results
        return detect(text)
    except Exception:  # noqa: BLE001 - too short or no letters
        return "unknown"


def chunk_document(path: Path) -> list[dict[str, Any]]:
    pages = read_pages(path)
    title = doc_title(path, pages)
    doc_id = file_id(path)
    chunks: list[dict[str, Any]] = []
    section: str | None = None
    for page, text in pages:
        for section, paragraphs in sections(text, section):
            for body in pack(paragraphs):
                if len(body.strip()) < 20:  # page numbers, stray headers
                    continue
                heading = section if section != title else None
                chunks.append(
                    {
                        "id": f"{doc_id}#{len(chunks)}",
                        "text": body,
                        "location": location(page, heading, title),
                        "title": title,
                        "page": page,
                        "section": heading,
                        "language": detect_language(body),
                    }
                )
    return chunks


def embedding_text(chunk: dict[str, Any]) -> str:
    """Title and section give the embedding context the chunk text lacks."""
    head = " – ".join(x for x in (chunk["title"], chunk["section"]) if x)
    return f"{head}\n\n{chunk['text']}"


# --- Index -------------------------------------------------------------------------
def manifest(files: list[Path]) -> dict[str, Any]:
    from core.model import embedding_model_name

    return {
        "format": INDEX_FORMAT,
        "embedding_model": embedding_model_name(),
        "chunk_chars": config.CHUNK_CHARS,
        "files": {str(p): [p.stat().st_size, int(p.stat().st_mtime)] for p in files},
    }


def is_stale(files: list[Path]) -> bool:
    path = config.INDEX_DIR / "manifest.json"
    if not path.exists():
        return True
    try:
        return json.loads(path.read_text(encoding="utf-8")) != manifest(files)
    except (OSError, ValueError):
        return True


def build(files: list[Path]) -> int:
    import numpy as np

    from core.model import embed

    chunks = [c for path in files for c in chunk_document(path)]
    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if chunks:
        vectors = embed([embedding_text(c) for c in chunks]).astype("float32")
    else:
        vectors = np.zeros((0, 0), dtype="float32")
    with (config.INDEX_DIR / "chunks.jsonl").open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    np.save(config.INDEX_DIR / "embeddings.npy", vectors)
    # Written last: a crash before this point leaves the index marked stale.
    (config.INDEX_DIR / "manifest.json").write_text(json.dumps(manifest(files), indent=2), encoding="utf-8")
    return len(chunks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--if-stale", action="store_true", help="only rebuild when documents changed")
    args = parser.parse_args(argv)

    files = find_documents()
    if args.if_stale and not is_stale(files):
        print(f"Knowledge index up to date ({len(files)} documents).")
        return 0
    folders = ", ".join(str(d.relative_to(config.REPO_ROOT)) if d.is_relative_to(config.REPO_ROOT) else str(d) for d in config.DOCS_DIRS)
    print(f"Building knowledge index from {len(files)} documents in {folders} ...")
    count = build(files)
    print(f"Knowledge index ready: {count} chunks in {config.INDEX_DIR}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
