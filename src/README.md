# pythia-hack-apertus-basel

Hackathon project built on [Apertus](https://www.swiss-ai.org/apertus), the open Swiss LLM.

## Team

| Name | Role |
|------|------|
| _TBD_ | _TBD_ |

## Status

Setup phase. **The case will be announced on 04.12.** Ready as a case-independent template:

- agent core (HA07): fixed pipeline on Apertus, tool calling, standard JSON output and a code verifier; runs without any key (mock backend),
- knowledge base (HA08): multilingual vector search with page/section sources,
- Streamlit frontend (HA09), styled after the public css.ch website (tokens in app/tokens.css, prototype, no CSS logo).

## Quick start

```bash
git clone https://github.com/Jessinhoo/pythia-hack-apertus-basel.git && cd pythia-hack-apertus-basel
python3 -m venv .venv && source .venv/bin/activate
pip install -r src/requirements.txt
cp .env.example .env   # then fill in your values
./src/scripts/run_demo.sh
```

`./src/scripts/run_demo.sh` alone also works: it creates the venv, installs requirements, copies `.env` if missing and serves the demo at http://127.0.0.1:8501.

Without a model in `.env`, the demo uses the offline mock backend (tag "Mock"); `LLM_MODE=mock` forces it. Without a browser: `.venv/bin/python -m app.demo "your question"`.

### Chat widget (JE3, mock)

`./src/scripts/run_demo.sh --widget` serves the chat widget in a customer-portal look at http://127.0.0.1:8000 (port: `WIDGET_PORT`). It runs without a model: push-to-talk, chat, bill upload (PDF), cost bar and handover card answer from `widget/mock.py` (real routing and calculator, mocked speech-to-text, bill reading and contacts). The microphone works on `localhost` or over HTTPS only. API: [`docs/schnittstellen.md`](../docs/schnittstellen.md), section 6; decision: ADR 0008.

### Apertus locally on a Mac (MLX)

Runs the 8B model on Apple Silicon behind an OpenAI-compatible server (`mlx_lm.server`). One-time setup, in a separate venv (not the demo's `.venv`):

```bash
python3 -m venv ~/.venvs/apertus-mlx
~/.venvs/apertus-mlx/bin/pip install --upgrade pip mlx-lm
```

Then, in `.env`:

```
LLM_MODE=local
LLM_TOOL_MODE=json
LOCAL_BASE_URL=http://localhost:8080/v1
LOCAL_MODEL=m1rkocasu/Apertus-v1.5-8B-text-MLX-8bit
MLX_VENV=~/.venvs/apertus-mlx
```

From then on `./src/scripts/run_demo.sh` is all you need: if nothing listens on the local port, it starts `mlx_lm.server` (log in `logs/mlx_server.log`, first start downloads ~9 GB) and stops it again on Ctrl+C. A server you started yourself (or LM Studio) is reused and left running. If the local server cannot start, the demo falls back to the mock backend and says so. For local servers `core/model.py` turns Apertus' thinking mode off (otherwise reasoning can use up the token limit and tool calling fails). `LLM_TOOL_MODE=json` is needed with MLX: `mlx_lm.server` does not parse Apertus' native tool calls (tested 03.12.: the model answered without searching and invented a source, which the verifier flagged).

### Knowledge base (RAG)

Answers cite their sources (document, page or section). Put documents (`.pdf`, `.md`, `.txt`) into:

- `data/docs/` for public or synthetic documents (committed; placeholder KVG summaries DE/FR until the BAG sources are in),
- `data/raw/` for case documents that must not go into the public repo (gitignored).

`./src/scripts/run_demo.sh` rebuilds the index when documents change (first build downloads the embedding model `BAAI/bge-m3`, ~2.1 GB). Manually:

```bash
python -m knowledge.ingest     # build the index (knowledge/index/, gitignored)
python -m eval.rag_smoke       # retrieval check on the synthetic samples
```

Entry point for code: `knowledge.store.search(query, k)` (`docs/schnittstellen.md`, section 3). With an index it uses vector search; if nothing passes the relevance threshold (`RAG_MIN_SCORE`) it returns no hit and the pipeline abstains instead of guessing. Without an index (fresh clone, mock backend) it falls back to BM25. Design: `docs/adr/0003-rag-vector-search.md`.

## Architecture

```
question -> [Apertus <-> tools]* -> standard JSON output -> verifier (code) -> result + audit log
```

- `core/model.py`: the only place that calls a model. `LLM_MODE=remote|local|mock`.
- `core/pipeline.py`: at most 4 tool steps, then one JSON answer; one retry on invalid JSON.
- `core/verifier.py`: every quote must appear verbatim in a retrieved chunk, else `needs_review`.
- `knowledge/store.py`: `search(query, k)` for the `search_knowledge` tool; vector search (HA08), BM25 fallback.
- Interfaces: [`docs/schnittstellen.md`](docs/schnittstellen.md), decisions: [`docs/adr/`](docs/adr/) (0001 frontend, 0002 agent core, 0003 RAG).

Run the tests (offline): `.venv/bin/python -m unittest -v`

```
app/        Streamlit frontend (streamlit_app.py), design tokens (tokens.css, theme.css), CLI demo (demo.py)
widget/     Chat widget (static/ HTML, CSS, JS), JSON server (server.py, standard library), mock backend (mock.py)
core/       Agent pipeline, verifier, schemas, model adapter (model.py is the only place that calls a model)
tools/      Tools the model can call
knowledge/  Retrieval (RAG): store.search(query, k) is the entry point; ingest.py builds the vector index
eval/       Test set, results.csv, rag_smoke.py (retrieval check)
data/       docs/: public or synthetic documents; raw/: case data (gitignored)
docs/       Interfaces (schnittstellen.md) and ADRs (adr/)
scripts/    run_demo.sh, make_sample_pdf.py
tests/      Offline unit tests (python -m unittest)
```

## License

[Apache License 2.0](LICENSE)

## Speech input (STT)

Apertus does not take audio, so questions are transcribed first with an open-weights Whisper model
(`deepdml/faster-whisper-large-v3-turbo-ct2`, MIT, ~1.6 GB, downloaded once into the Hugging Face cache, runs on CPU).
Language is detected and restricted to `STT_LANGUAGES` (default `de,fr,it,en`); Swiss German comes out as Standard German.
Optional, for German and Swiss German: `STT_MODEL_DE` points to a local CTranslate2 conversion of
`Flix-AI/flix-swissgerman-full` (Whisper large-v3 fine-tuned on Swiss German, Apache-2.0, ~3 GB). The turbo model still
detects the language and handles fr/it/en. Conversion (once):
`ct2-transformers-converter --model <download dir> --output_dir flix-swissgerman-full-ct2 --copy_files tokenizer.json preprocessor_config.json --quantization float16`
(the repo ships `processor_config.json`; its `feature_extractor` block is the `preprocessor_config.json`).
On the CSS audios it fixed "3,5 Franken" -> "300 Franken" (Basel) and "schon recht" -> "schon erreicht" (Bern), at about
14 s instead of 9 s per question.
`run_demo.sh` installs faster-whisper and downloads the model before the app starts (`python -m speech.prefetch`,
retries on a broken connection). If that fails, the demo still starts, without speech input. `STT_PREFETCH=0` skips it.

```bash
cd src
../.venv/bin/python -m app.demo ../data/01_basel_frage01.wav   # audio -> transcript -> pipeline
../.venv/bin/python -m eval.stt_testset                        # all 10 CSS audios -> eval/stt_results.jsonl
```

In the app, the microphone next to "Fragen" takes a live recording (`st.audio_input`, needs HTTPS on a
phone); there is no file upload, speech is the input. The audio goes to a temporary file that is
deleted right after decoding (`speech.stt.transcribe_bytes`); the transcript is shown as "Verstanden: ...".

## Hosting (stage 2)

```bash
./src/scripts/run_demo.sh          # once: venv, requirements, .env, knowledge index
PORT=8501 ./src/scripts/serve.sh   # then: app with auto-restart, behind the HTTPS tunnel
```

`serve.sh` restarts the app when it exits or when `/_stcore/health` fails three times in a row
(checked every 20 s); events go to `src/logs/serve.log`, app output to `src/logs/app.log`.
Measured 04.12. on a MacBook (CPU Whisper, Apertus 70B on CSCS): one spoken question takes about
8 s for Whisper plus 4-11 s for the answer; four people at once wait about 31-33 s for Whisper
(the CPU is shared) and at most 44 s in total. The model API was not the bottleneck.
