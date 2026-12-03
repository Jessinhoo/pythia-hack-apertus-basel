#!/usr/bin/env bash
# One command to start the demo. Safe to run repeatedly.
# Usage: ./scripts/run_demo.sh
#
# If APERTUS_BASE_URL in .env points to localhost and nothing listens there yet,
# this script also starts a local Apertus server (mlx_lm.server from MLX_VENV)
# and stops it again on exit. Remote endpoints are used as they are.
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv ..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing requirements ..."
python -m pip install --quiet --disable-pip-version-check -r requirements.txt

if [ ! -f .env ]; then
  echo "No .env found - copying .env.example to .env (fill in your values)."
  cp .env.example .env
fi

# --- Local model server (optional) ---------------------------------------------
MLX_LOG=logs/mlx_server.log
MLX_START_TIMEOUT_S=600   # first start may download the model (~9 GB)
MLX_PID=""

# Read one setting without sourcing .env (no code from .env is executed).
# Like python-dotenv, a variable already set in the environment wins over .env.
env_get() {
  local value
  if [ -n "${!1+x}" ]; then
    printf '%s' "${!1}"
    return
  fi
  value=$(grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- || true)
  value="${value%\"}"; value="${value#\"}"
  value="${value%\'}"; value="${value#\'}"
  printf '%s' "$value"
}

cleanup() {
  if [ -n "$MLX_PID" ] && kill -0 "$MLX_PID" 2>/dev/null; then
    echo "Stopping local Apertus server ..."
    kill "$MLX_PID" 2>/dev/null || true
    wait "$MLX_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

use_mock() {
  echo "WARNING: $1"
  echo "         The demo starts in mock mode (synthetic answers, tag \"Mock\")."
  export DEMO_MOCK=1
}

start_local_model() {
  local base_url port model mlx_venv server
  base_url=$(env_get APERTUS_BASE_URL)

  # Only localhost endpoints are started here; anything else is used as is.
  local local_re='^https?://(localhost|127\.0\.0\.1):([0-9]+)'
  if [[ ! "$base_url" =~ $local_re ]]; then
    return 0
  fi
  port="${BASH_REMATCH[2]}"

  if curl -s -m 2 -o /dev/null "http://127.0.0.1:${port}/v1/models"; then
    echo "Local Apertus server already running on port ${port} - using it."
    return 0
  fi

  model=$(env_get APERTUS_MODEL)
  [ -n "$model" ] || model=$(env_get APERTUS_MODEL_SMALL)
  mlx_venv=$(env_get MLX_VENV)
  mlx_venv="${mlx_venv/#\~/$HOME}"
  server="${mlx_venv}/bin/mlx_lm.server"

  if [ -z "$model" ]; then
    use_mock "APERTUS_BASE_URL is local, but no APERTUS_MODEL(_SMALL) is set in .env."
    return 0
  fi
  if [ -z "$mlx_venv" ] || [ ! -x "$server" ]; then
    use_mock "No server on port ${port} and no mlx_lm.server found (set MLX_VENV in .env, see README)."
    return 0
  fi

  mkdir -p "$(dirname "$MLX_LOG")"
  echo "Starting local Apertus server on port ${port} (log: ${MLX_LOG}) ..."
  "$server" --model "$model" --host 127.0.0.1 --port "$port" >"$MLX_LOG" 2>&1 &
  MLX_PID=$!

  local waited=0
  until curl -s -m 2 -o /dev/null "http://127.0.0.1:${port}/v1/models"; do
    if ! kill -0 "$MLX_PID" 2>/dev/null; then
      MLX_PID=""
      tail -n 5 "$MLX_LOG" || true
      use_mock "Local Apertus server stopped during start (see ${MLX_LOG})."
      return 0
    fi
    if [ "$waited" -ge "$MLX_START_TIMEOUT_S" ]; then
      use_mock "Local Apertus server not ready after ${MLX_START_TIMEOUT_S}s (see ${MLX_LOG})."
      return 0
    fi
    sleep 2
    waited=$((waited + 2))
  done
  echo "Local Apertus server ready."
}

if [ "$(env_get DEMO_MOCK)" = "1" ]; then
  export DEMO_MOCK=1
elif [ -z "$(env_get APERTUS_BASE_URL)" ]; then
  echo "NOTE: No model configured (APERTUS_BASE_URL in .env is empty)."
  echo "      The demo starts in mock mode. For Apertus on a Mac, put this into .env"
  echo "      (one-time MLX setup: README, section \"Apertus locally on a Mac\"):"
  echo "        APERTUS_BASE_URL=http://localhost:8080/v1"
  echo "        APERTUS_MODEL_SMALL=m1rkocasu/Apertus-v1.5-8B-text-MLX-8bit"
  echo "        MLX_VENV=~/.venvs/apertus-mlx"
  export DEMO_MOCK=1
else
  start_local_model
fi

# --- Knowledge index (RAG) ------------------------------------------------------
# Rebuilds only when documents in RAG_DOCS_DIRS changed. The first build
# downloads the embedding model (~2.1 GB). Skipped in mock mode (not used).
# A failure is not fatal: the demo then answers without sources.
if [ "${DEMO_MOCK:-}" != "1" ]; then
  if ! python -m knowledge.ingest --if-stale; then
    echo "WARNING: Knowledge index could not be built - answers come without sources."
  fi
fi

# --- App -------------------------------------------------------------------------
# `python -m` puts the repo root on sys.path, so `app` and `core` import cleanly.
# Address, port and theme come from .streamlit/config.toml (http://127.0.0.1:8501).
# Not `exec`: the EXIT trap must still stop the local model server afterwards.
echo "Starting demo at http://127.0.0.1:8501 (Ctrl+C to stop) ..."
python -m streamlit run app/streamlit_app.py
