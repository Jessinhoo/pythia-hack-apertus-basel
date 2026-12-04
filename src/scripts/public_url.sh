#!/usr/bin/env bash
# Public URL for the Streamlit app (ADR 0009). Run next to serve.sh:
#   PORT=8501 ./src/scripts/serve.sh        # terminal 1: the app
#   PORT=8501 ./src/scripts/public_url.sh   # terminal 2: tunnel + fixed link
#
# - Starts a Cloudflare quick tunnel (no account) to http://127.0.0.1:$PORT and waits for its
#   https://<random>.trycloudflare.com address.
# - If wrangler is logged in (`wrangler login`, once, in the browser), deploys the worker in
#   src/hosting/redirect with TARGET=<tunnel URL>, so https://pythia-css.<subdomain>.workers.dev always
#   redirects to the current tunnel. Without wrangler it only prints the tunnel URL.
# - Restarts the tunnel when it exits and redeploys the worker with the new URL.
# - On Ctrl+C it stops the tunnel and switches the worker to its "offline" page.
# Logs go to logs/tunnel.log and logs/worker.log (gitignored). No token is written anywhere:
# wrangler keeps its own login in the user's home directory.
set -uo pipefail

cd "$(dirname "$0")/.."
PORT="${PORT:-8501}"
LOG=logs/tunnel.log
WORKER_LOG=logs/worker.log
WORKER_DIR=hosting/redirect
TUNNEL_PID=""

mkdir -p logs
say() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

command -v cloudflared >/dev/null || { echo "cloudflared missing: brew install cloudflared"; exit 1; }
USE_WORKER=""
if command -v wrangler >/dev/null && wrangler whoami 2>/dev/null | grep -q "You are logged in"; then
  USE_WORKER=1
else
  say "wrangler not installed or not logged in: only the tunnel URL is printed (run 'wrangler login' once)"
fi

deploy_worker() {  # $1 = tunnel URL, or empty for the offline page
  [ -n "$USE_WORKER" ] || return 0
  if (cd "$WORKER_DIR" && wrangler deploy --var "TARGET:$1") >>"$WORKER_LOG" 2>&1; then
    link=$(grep -oE 'https://[a-z0-9.-]+\.workers\.dev' "$WORKER_LOG" | tail -1)
    if [ -n "$1" ]; then say "fixed link: ${link:-<see $WORKER_LOG>} -> $1"; else say "worker switched to offline page"; fi
  else
    say "worker deploy failed, see $WORKER_LOG"
  fi
}

stop_tunnel() {
  [ -n "$TUNNEL_PID" ] && kill "$TUNNEL_PID" 2>/dev/null && wait "$TUNNEL_PID" 2>/dev/null
  TUNNEL_PID=""
}
trap 'say "public_url.sh stopping"; stop_tunnel; deploy_worker ""; exit 0' INT TERM

while true; do
  : >logs/tunnel.out
  cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" >logs/tunnel.out 2>&1 &
  TUNNEL_PID=$!
  url=""
  for _ in $(seq 1 30); do
    url=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' logs/tunnel.out | head -1)
    [ -n "$url" ] && break
    sleep 2
  done
  if [ -z "$url" ]; then
    say "no tunnel URL after 60 s - retry"
    stop_tunnel; sleep 5; continue
  fi
  # The new hostname needs a few seconds before it answers.
  for _ in $(seq 1 15); do
    curl -s -m 5 -o /dev/null "$url/_stcore/health" && break
    sleep 2
  done
  say "tunnel: $url"
  deploy_worker "$url"
  wait "$TUNNEL_PID"
  say "tunnel exited - restart in 5 s"
  TUNNEL_PID=""
  sleep 5
done
