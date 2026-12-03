# pythia-hack-apertus-basel

Hackathon project built on [Apertus](https://www.swiss-ai.org/apertus), the open Swiss LLM.

## Team

| Name | Role |
|------|------|
| _TBD_ | _TBD_ |

## Status

Setup phase. **The case will be announced on 04.12.** The agent core (HA07) is ready as a case-independent template: fixed pipeline on Apertus, tool calling, standard JSON output and a code verifier. It runs without any key (mock backend).

## Quick start

```bash
git clone https://github.com/Jessinhoo/pythia-hack-apertus-basel.git && cd pythia-hack-apertus-basel
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your values
./scripts/run_demo.sh
```

`./scripts/run_demo.sh` alone also works: it creates the venv, installs requirements and copies `.env` if missing.

## Architecture

```
question -> [Apertus <-> tools]* -> standard JSON output -> verifier (code) -> result + audit log
```

- `core/model.py`: the only place that calls a model. `APERTUS_MODE=remote|local|mock`.
- `core/pipeline.py`: at most 4 tool steps, then one JSON answer; one retry on invalid JSON.
- `core/verifier.py`: every quote must appear verbatim in a retrieved chunk, else `needs_review`.
- Interfaces: [`docs/schnittstellen.md`](docs/schnittstellen.md), decision: [`docs/adr/0002-agent-core-pipeline.md`](docs/adr/0002-agent-core-pipeline.md).

Run the tests (offline): `.venv/bin/python -m unittest -v`

```
app/        Frontend
core/       Pipeline and model adapter (core/model.py is the only place that calls the model)
tools/      Tools the model can call
knowledge/  Retrieval (RAG)
eval/       Test set and results.csv
data/       Public or synthetic data only
docs/       Interfaces (schnittstellen.md) and ADRs (adr/)
scripts/    Helper scripts, incl. run_demo.sh
```

## License

[Apache License 2.0](LICENSE)
