#!/usr/bin/env bash
# One command to start the demo. Safe to run repeatedly.
# Usage: ./scripts/run_demo.sh
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv ..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing requirements ..."
pip install --quiet --disable-pip-version-check -r requirements.txt

if [ ! -f .env ]; then
  echo "No .env found - copying .env.example to .env (fill in your values)."
  cp .env.example .env
fi

# `python -m` puts the repo root on sys.path, so `app` and `core` import cleanly.
# Address, port and theme come from .streamlit/config.toml (http://127.0.0.1:8501).
echo "Starting demo at http://127.0.0.1:8501 (Ctrl+C to stop) ..."
exec python -m streamlit run app/streamlit_app.py
