#!/usr/bin/env bash
# Hosting (stage 2): keep the app running unattended for the jury.
# Usage: ./scripts/serve.sh            (port from PORT, default 8501)
#
# - Starts Streamlit directly (no pip install, no index rebuild: run
#   ./scripts/run_demo.sh once before, so .venv, .env and the index exist).
# - Restarts the app when it exits or when /_stcore/health stops answering
#   (3 failed checks in a row, one every 20 s).
# - Logs restarts to logs/serve.log, app output to logs/app.log. The tunnel (e.g. cloudflared) points at
#   http://127.0.0.1:$PORT; the API keys stay on this machine.
# Stop with Ctrl+C (or kill the script's PID; it stops the app as well).
# Note: on start it stops whatever already listens on $PORT (a leftover app).
set -uo pipefail

cd "$(dirname "$0")/.."
PY=../.venv/bin/python
PORT="${PORT:-8501}"
LOG=logs/serve.log      # restarts and health checks
APP_LOG=logs/app.log    # Streamlit output (own file: two writers on one file broke the app)
CHECK_EVERY_S=20
MAX_FAILS=3
APP_PID=""

mkdir -p logs
say() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

# The venv python may be a launcher that starts the real interpreter as a child
# (Homebrew framework build), so stop the whole tree and whatever still holds the port.
pids_to_stop() {
  { [ -n "$APP_PID" ] && echo "$APP_PID" && pgrep -P "$APP_PID"
    lsof -ti "tcp:$PORT" -sTCP:LISTEN; } 2>/dev/null | sort -u
}

stop_app() {
  local pids
  pids=$(pids_to_stop)
  if [ -n "$pids" ]; then
    kill $pids 2>/dev/null
    for _ in 1 2 3 4 5; do
      sleep 1
      alive=""
      for pid in $(pids_to_stop); do kill -0 "$pid" 2>/dev/null && alive=1; done
      [ -z "$alive" ] && break
    done
    pids=$(pids_to_stop)
    [ -n "$pids" ] && kill -9 $pids 2>/dev/null
  fi
  APP_PID=""
}
trap 'say "serve.sh stopping"; stop_app; exit 0' INT TERM

[ -x "$PY" ] || { echo "No .venv - run ./scripts/run_demo.sh once first."; exit 1; }

stop_app   # a leftover app from an earlier run would block the port
while true; do
  say "starting app on port $PORT"
  "$PY" -m streamlit run app/streamlit_app.py --server.port "$PORT" >>"$APP_LOG" 2>&1 &
  APP_PID=$!
  sleep 15   # first start loads the app; health only counts after that
  fails=0
  while kill -0 "$APP_PID" 2>/dev/null; do
    if curl -s -m 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/_stcore/health" | grep -q 200; then
      fails=0
    else
      fails=$((fails + 1))
      say "health check failed ($fails/$MAX_FAILS)"
      if [ "$fails" -ge "$MAX_FAILS" ]; then
        say "app not healthy - restarting"
        stop_app
        break
      fi
    fi
    sleep "$CHECK_EVERY_S"
  done
  code=0
  [ -n "$APP_PID" ] && { wait "$APP_PID" 2>/dev/null; code=$?; }
  say "app exited (code $code) - restart in 5 s"
  APP_PID=""
  sleep 5
done
