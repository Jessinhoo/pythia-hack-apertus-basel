# ADR 0003: Local vector search (bge-m3) with exact-code boost for the knowledge base

- **Date:** 2026-12-03
- **Status:** proposed
- **Sheet task:** HA08 (builds on HA07, ADR 0002)

## Context

Answers must cite a source with page or section, and say so when there is no
source instead of guessing. Documents can be German, French or Italian, and a
question in one language must find a source in another. The case and its
documents are announced on 04.12, so the knowledge base has to work with any
PDF/Markdown dropped into a folder. Team rules: no external APIs in the
product, model calls only via `core/model.py`, public repo. The interface is
fixed by HA07 (`docs/schnittstellen.md`, section 3):
`knowledge.store.search(query, k) -> [{"id", "text", "location", "score"}]`;
HA08 may replace the implementation, not the format. The verifier checks
quotes against `text`, so `text` must be the exact chunk.

## Decision

- **Ingest** (`knowledge/ingest.py`): PDF to Markdown per page with
  `pymupdf4llm` (page number kept), Markdown/TXT as is. Chunks are cut at
  headings and paragraphs (~1800 characters, short last paragraph repeated as
  overlap). Ids are `<file>#<n>` as in HA07; `location` is page and/or
  heading ("Seite 2 · Sonderabfall"). The index also keeps `title`, `page`,
  `section` and `language` (langdetect per chunk).
- **Embeddings:** `BAAI/bge-m3`, run locally through `core.model.embed()`.
  Multilingual and cross-lingual (DE question finds a FR source).
  Replaceable via `EMBEDDING_MODEL`.
- **Index:** `chunks.jsonl` + `embeddings.npy` + `manifest.json` in
  `knowledge/index/` (gitignored, it holds document text). Brute-force cosine
  in NumPy; rebuilt by `run_demo.sh` only when documents change.
- **Search** (`knowledge/vector.py`, behind `knowledge.store.search`): rank by cosine similarity; a chunk whose
  text or section heading contains a number/code from the query verbatim
  ("4.2", "35") gets a boost of 0.2. A hit counts if its cosine similarity is
  at least `RAG_MIN_SCORE` (0.45) or it has such an exact match.
  Empty list = no source.
- **Fallback:** without an index (fresh clone, mock backend, tests on a
  machine without the model) `store.search` uses the HA07 BM25 index, built
  from the same chunks, so ids and locations do not change.
- **Pipeline:** unchanged HA07 agent pipeline; the model calls
  `search_knowledge`, an empty result makes it abstain, the verifier checks
  every quote against the returned chunks.

## Rejected alternative(s)

- **Hybrid search with BM25 (reciprocal rank fusion):** built and measured
  first (BM25 stays only as the no-index fallback). On the synthetic samples it passed 4 of 9 retrieval checks, against
  9 of 9 for vector search plus code boost (`python -m eval.rag_smoke`).
  BM25 matched function words of the query's language ("de", "la", "un") and
  pulled documents in that language to the top, which broke every
  cross-lingual case. The code boost keeps the one thing BM25 was meant for:
  exact numbers and section codes.
- **LangChain / LlamaIndex:** much abstraction for a pipeline of three steps;
  hard to debug under time pressure.
- **Vector database (Chroma, LanceDB, FAISS):** an extra dependency that only
  pays off with far more chunks than a hackathon case has. `search()` hides
  the storage, so it can be swapped in later without touching the pipeline.
- **Embeddings via an external API:** against the team rule and against the
  sovereignty story of Apertus.

## Consequences

- `requirements.txt` now pulls in `torch` via `sentence-transformers`
  (large install) and the first build downloads bge-m3 (~2.1 GB).
- `RAG_MIN_SCORE` is calibrated on the synthetic samples only: relevant hits
  scored 0.50–0.68, off-topic questions 0.22–0.44 ("Wie spät ist es?" 0.438,
  so the margin is small). Re-check it with the case documents; extend
  `eval/rag_smoke.py` with case questions.
- With many documents in the same language as the query, BM25 may become
  useful again; revisit if exact terms (product names, legal terms without
  digits) are missed.
- A full index rebuild is needed when chunking changes (`INDEX_FORMAT` in
  `knowledge/ingest.py`); `run_demo.sh` does it automatically.
- Case documents that may not be public go to `data/raw/` (gitignored); they
  are indexed but never committed.
