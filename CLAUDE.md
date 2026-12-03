# Repo rules

## Workflow
- One issue = one branch = one PR.
- Never commit directly to `main`.
- Never push without an explicit OK from the team.
- Every issue names its task ID from the sheet: `Sheet-Aufgabe: T5`.
- Every PR contains `Closes #<issue>`, the sheet task ID and a section "Decision & rejected alternative".
- Use the templates in `.github/`.

## Work log (Arbeitslog)
- As soon as part of a sheet task (`HA<xx>`) is solved (tested and committed), add an entry to the tab "Arbeitslog" in the project sheet. Do this without being asked, at the end of that piece of work.
- Read the tab's header row first and fill its columns. If there is no fixed layout: date, task ID, what was done, branch/commit, test result, open points.
- One entry per solved part; facts only (what works, what was tested, what is open). No secrets or personal data.
- The sheet link is not in the repo (public): it is in the local `.env` as `PROJECT_SHEET_URL`. If it is missing or there is no access, ask the user for it and put the drafted entry into the answer instead.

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
