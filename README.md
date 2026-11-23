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

## Architecture

_Placeholder, follows once the case is known._

```
app/        Streamlit frontend (streamlit_app.py), design tokens (tokens.css, theme.css), mock backend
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
