# ADR 0001: Streamlit for the demo frontend

- **Date:** 2026-11-23
- **Status:** accepted
- **Sheet task:** HA09 (branding input from HA18)

## Context

The sheet only says "Frontend with mock on the standard output" (HA09, JE3) and
"flow in the browser". No technology was fixed. The frontend is owned by Jessey.
It must start with one command (`./scripts/run_demo.sh`), run in a mock mode
first, then talk to the real pipeline. Branding comes from the shared design
tokens (tab "Branding", `app/tokens.css`).

## Decision

Use Streamlit. The pipeline in `core/` is Python, so the frontend can call it
in-process without a separate API. `app/tokens.css` is injected once;
`app/theme.css` maps the `--py-*` tokens onto Streamlit's widgets. Mock data
lives in `app/mock.py` behind one function, `ask()`.

## Rejected alternative(s)

Static HTML/JS served from a small Python server, calling the pipeline over a
JSON API. It matches the tokens one to one (no CSS overrides on third-party
markup), but needs an API layer, CORS/serving code and hand-built states. That
cost is too high for a 27 h event.

## Consequences

- `theme.css` depends on Streamlit's `data-testid` markup, so Streamlit is
  pinned to one minor version in `requirements.txt`. After an upgrade, check
  the focus ring on the text area and the buttons.
- `st.html` strips inline SVG; icons are drawn with CSS masks.
- The request/response shape in `app/mock.py` is a placeholder until Tim
  decides `docs/schnittstellen.md` (sections 1 and 2).
- UI texts are German (Swiss spelling), per the branding guide; they live in
  one block at the top of `app/streamlit_app.py`.
