#!/usr/bin/env bash
# One command to start the demo. Safe to run repeatedly.
# Usage: ./scripts/run_demo.sh
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv ..."
  python3 -m venv .venv
fi

# Call the venv's python directly instead of `source activate`: activate and the
# pip wrapper hard-code the path the venv was created in and break when the
# folder is moved or synced (e.g. OneDrive).
PY=.venv/bin/python

echo "Installing requirements ..."
"$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt

if [ ! -f .env ]; then
  echo "No .env found - copying .env.example to .env (fill in your values)."
  cp .env.example .env
fi

"$PY" -m app.demo "$@"
