# Repo rules

## Workflow
- One issue = one branch = one PR.
- Never commit directly to `main`.
- Never push without an explicit OK from the team.
- Every issue names its task ID from the sheet: `Sheet-Aufgabe: T5`.
- Every PR contains `Closes #<issue>`, the sheet task ID and a section "Decision & rejected alternative".
- Use the templates in `.github/`.

## Language
- Code, comments and documentation: English.
- Answers to the team: German, Swiss spelling (no "ß", use "ss").

## Code
- Model calls only via `core/model.py` (`chat(messages, tools=None)`). No direct API calls elsewhere.
- Config comes from `.env` (see `.env.example`). Never hard-code keys, URLs with tokens or model secrets.
- The demo starts with exactly one command: `./scripts/run_demo.sh`. Keep it working.
- Interfaces are defined in `docs/schnittstellen.md`; decisions go to `docs/adr/`.

## Data and secrets
- The repo is public.
- No secrets, tokens or personal data in code, commits, issues, test sets or logs.
- `data/` holds only public or synthetic data; raw data goes to `data/raw/` (gitignored).
- Check for secrets before every push (gitleaks if installed, otherwise grep).
