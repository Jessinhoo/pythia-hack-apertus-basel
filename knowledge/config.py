"""Settings for the knowledge base (RAG). Values come from .env, see .env.example."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Empty values in .env (e.g. "RAG_TOP_K=") count as "not set": `or default`.

REPO_ROOT = Path(__file__).resolve().parent.parent


def _path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


# Folders with source documents (.pdf, .md, .txt). data/docs holds public or
# synthetic samples (committed); data/raw is gitignored for case data.
DOCS_DIRS = [
    _path(p.strip())
    for p in (os.getenv("RAG_DOCS_DIRS") or "data/docs,data/raw").split(",")
    if p.strip()
]
# Generated index (gitignored): it contains the text of the documents.
INDEX_DIR = _path(os.getenv("RAG_INDEX_DIR") or "knowledge/index")

SUFFIXES = {".pdf", ".md", ".txt"}

# Chunking, in characters (~4 characters per token: 1800 chars ~ 450 tokens).
CHUNK_CHARS = 1800
OVERLAP_CHARS = 300

# Retrieval.
TOP_K = int(os.getenv("RAG_TOP_K") or 4)
# Minimum cosine similarity for a hit. Below it a chunk counts as "no source".
MIN_SCORE = float(os.getenv("RAG_MIN_SCORE") or 0.45)
