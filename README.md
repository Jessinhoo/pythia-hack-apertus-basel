# pythia-hack-apertus-basel

Hackathon project built on [Apertus](https://www.swiss-ai.org/apertus), the open Swiss LLM.

## Team

| Name | Role |
|------|------|
| _TBD_ | _TBD_ |

## Status

Setup phase. **The case will be announced on 04.12.** Until then the repo contains the scaffold and a Streamlit demo frontend with mock data (design tokens applied, see `app/`).

## Quick start

```bash
git clone https://github.com/Jessinhoo/pythia-hack-apertus-basel.git && cd pythia-hack-apertus-basel
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your values
./scripts/run_demo.sh
```

`./scripts/run_demo.sh` alone also works: it creates the venv, installs requirements, copies `.env` if missing and serves the demo at http://127.0.0.1:8501.

Without a model in `.env`, the demo shows synthetic mock answers (tag "Mock"). `DEMO_MOCK=1` forces mock mode.

### Apertus locally on a Mac (MLX)

Runs the 8B model on Apple Silicon behind an OpenAI-compatible server (`mlx_lm.server`). One-time setup, in a separate venv (not the demo's `.venv`):

```bash
python3 -m venv ~/.venvs/apertus-mlx
~/.venvs/apertus-mlx/bin/pip install --upgrade pip mlx-lm
```

Then, in `.env`:

```
APERTUS_BASE_URL=http://localhost:8080/v1
APERTUS_MODEL_SMALL=m1rkocasu/Apertus-v1.5-8B-text-MLX-8bit
MLX_VENV=~/.venvs/apertus-mlx
```

From then on `./scripts/run_demo.sh` is all you need: if nothing listens on the local port, it starts `mlx_lm.server` (log in `logs/mlx_server.log`, first start downloads ~9 GB) and stops it again on Ctrl+C. A server you started yourself is reused and left running. With a remote `APERTUS_BASE_URL` no local server is started. If the local server cannot start, the demo falls back to mock mode and says so.

### Knowledge base (RAG)

Answers cite their sources (document, page or section). Put documents (`.pdf`, `.md`, `.txt`) into:

- `data/docs/` for public or synthetic documents (committed; contains three synthetic samples),
- `data/raw/` for case documents that must not go into the public repo (gitignored).

`./scripts/run_demo.sh` rebuilds the index when documents change (first build downloads the embedding model `BAAI/bge-m3`, ~2.1 GB). Manually:

```bash
python -m knowledge.ingest     # build the index (knowledge/index/, gitignored)
python -m eval.rag_smoke       # retrieval check on the synthetic samples
```

If no document passes the relevance threshold (`RAG_MIN_SCORE`), the demo answers "no source" instead of guessing. Design: `docs/adr/0002-rag-vector-search.md`.

## Architecture

_Placeholder, follows once the case is known._

```
app/        Streamlit frontend (streamlit_app.py), design tokens (tokens.css, theme.css), mock backend
core/       Pipeline and model adapter (core/model.py is the only place that calls the model)
tools/      Tools the model can call
knowledge/  Retrieval (RAG): ingest.py builds the index, search.py answers search(query, k, language)
eval/       Test set and results.csv
data/       Public or synthetic data only
docs/       Interfaces (schnittstellen.md) and ADRs (adr/)
scripts/    Helper scripts, incl. run_demo.sh
```

## License

[Apache License 2.0](LICENSE)
