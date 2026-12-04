#!/usr/bin/env bash
# One command to start the demo. Safe to run repeatedly.
# Usage: ./scripts/run_demo.sh            Streamlit demo at http://127.0.0.1:8501
#        ./scripts/run_demo.sh --widget   chat widget with the mock backend at http://127.0.0.1:8000 (JE3)
#
# Backend from .env (LLM_MODE, see core/model.py):
#   local  - if nothing listens on LOCAL_BASE_URL (localhost) yet, this script
#            starts mlx_lm.server from MLX_VENV and stops it again on exit
#   remote - the endpoint in LLM_BASE_URL is used as is
#   mock   - offline stand-in, no model; also the fallback if nothing is set
# Then it refreshes the knowledge index (RAG) and starts the Streamlit app.
# CLI alternative without browser (from src/): ../.venv/bin/python -m app.demo "question"
set -euo pipefail

# Code lives in src/ (Hack Apertus template); .venv and .env stay at the repo root.
cd "$(dirname "$0")/.."
ROOT=..

if [ ! -d "$ROOT/.venv" ]; then
  echo "Creating virtual environment in .venv ..."
  python3 -m venv "$ROOT/.venv"
fi

# Call the venv's python directly instead of `source activate`: activate and the
# pip wrapper hard-code the path the venv was created in and break when the
# folder is moved or synced (e.g. OneDrive).
PY="$ROOT/.venv/bin/python"

echo "Installing requirements ..."
"$PY" -m pip install --quiet --disable-pip-version-check -r requirements.txt
# faster-whisper without deps: its onnxruntime (VAD only) has no wheel for every Python.
"$PY" -m pip install --quiet --disable-pip-version-check --no-deps "faster-whisper==1.2.1"

if [ ! -f "$ROOT/.env" ]; then
  echo "No .env found - copying .env.example to .env (fill in your values)."
  cp "$ROOT/.env.example" "$ROOT/.env"
fi

# --- Chat widget (JE3): mock backend, no model, no index, no Whisper ---------------
if [ "${1:-}" = "--widget" ]; then
  echo "Starting chat widget (mock backend) at http://127.0.0.1:${WIDGET_PORT:-8000} (Ctrl+C to stop) ..."
  exec "$PY" -m widget.server
fi

# --- Settings ------------------------------------------------------------------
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
  value=$(grep -E "^$1=" "$ROOT/.env" | tail -n 1 | cut -d= -f2- || true)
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
  echo "         The demo starts with the mock backend (no model, tag \"Mock\")."
  export LLM_MODE=mock
}

# --- Local model server (LLM_MODE=local) ------------------------------------
start_local_model() {
  local base_url port model mlx_venv server
  base_url=$(env_get LOCAL_BASE_URL)
  [ -n "$base_url" ] || base_url="http://localhost:1234/v1"
  model=$(env_get LOCAL_MODEL)

  if [ -z "$model" ]; then
    use_mock "LLM_MODE=local, but LOCAL_MODEL is empty in .env."
    return 0
  fi

  # Only localhost servers are started here; anything else is used as is.
  local local_re='^https?://(localhost|127\.0\.0\.1):([0-9]+)'
  if [[ ! "$base_url" =~ $local_re ]]; then
    return 0
  fi
  port="${BASH_REMATCH[2]}"

  if curl -s -m 2 -o /dev/null "http://127.0.0.1:${port}/v1/models"; then
    echo "Local model server already running on port ${port} - using it."
    return 0
  fi

  mlx_venv=$(env_get MLX_VENV)
  mlx_venv="${mlx_venv/#\~/$HOME}"
  server="${mlx_venv}/bin/mlx_lm.server"
  if [ -z "$mlx_venv" ] || [ ! -x "$server" ]; then
    use_mock "No server on port ${port} and no mlx_lm.server found (start LM Studio, or set MLX_VENV in .env, see README)."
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

remote_configured() {
  [ -n "$(env_get LLM_BASE_URL)" ] && [ -n "$(env_get LLM_API_KEY)" ] && [ -n "$(env_get LLM_NAME)" ]
}

MODE=$(env_get LLM_MODE | tr '[:upper:]' '[:lower:]')
case "$MODE" in
  local) start_local_model ;;
  mock) export LLM_MODE=mock ;;
  remote) ;;
  "")
    if ! remote_configured; then
      echo "NOTE: No model configured in .env - the demo uses the mock backend."
      echo "      For Apertus on a Mac via MLX (one-time setup: README), set in .env:"
      echo "        LLM_MODE=local"
      echo "        LLM_TOOL_MODE=json"
      echo "        LOCAL_BASE_URL=http://localhost:8080/v1"
      echo "        LOCAL_MODEL=m1rkocasu/Apertus-v1.5-8B-text-MLX-8bit"
      echo "        MLX_VENV=~/.venvs/apertus-mlx"
      export LLM_MODE=mock
    fi
    ;;
  *) echo "WARNING: unknown LLM_MODE='${MODE}' (remote | local | mock)." ;;
esac

# --- Knowledge index (RAG) ------------------------------------------------------
# Rebuilds only when documents in RAG_DOCS_DIRS changed. The first build
# downloads the embedding model (~2.1 GB). Skipped with the mock backend: search
# then uses the BM25 fallback in knowledge/store.py. A failure is not fatal.
if [ "${LLM_MODE:-}" != "mock" ]; then
  if ! "$PY" -m knowledge.ingest --if-stale; then
    echo "WARNING: Knowledge index could not be built - search falls back to BM25."
  fi
fi

# --- Speech-to-text (Whisper) ----------------------------------------------------
# Installs faster-whisper (without onnxruntime, see requirements.txt) and downloads the
# Whisper model once, before the app starts, so the first spoken question is not slow.
# Skip with STT_PREFETCH=0. A failure is not fatal: the demo then runs with text input.
if [ "$(env_get STT_PREFETCH)" != "0" ]; then
  if ! "$PY" -c "import faster_whisper" 2>/dev/null; then
    echo "Installing faster-whisper ..."
    "$PY" -m pip install --quiet --disable-pip-version-check --no-deps faster-whisper==1.2.1 || true
  fi
  echo "Preparing Whisper (first run downloads ~1.6 GB) ..."
  if ! "$PY" -m speech.prefetch; then
    echo "WARNING: Whisper is not ready - the demo starts without speech input."
  fi
fi

# --- App -------------------------------------------------------------------------
# `python -m` puts the repo root on sys.path, so `app` and `core` import cleanly.
# Address, port and theme come from .streamlit/config.toml (http://127.0.0.1:8501).
# Not `exec`: the EXIT trap must still stop the local model server afterwards.
echo "Starting demo at http://127.0.0.1:8501 (Ctrl+C to stop) ..."
"$PY" -m streamlit run app/streamlit_app.py
