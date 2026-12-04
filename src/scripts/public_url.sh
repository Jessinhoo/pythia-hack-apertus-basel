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
# - Watchdog: every CHECK_S seconds (default 60) it checks the tunnel URL and the fixed link.
#   Three failed checks of the tunnel in a row (Cloudflare can drop a quick tunnel while
#   cloudflared keeps running) restart the tunnel; a fixed link that points elsewhere
#   (e.g. a deploy failed because the wrangler login had expired) is deployed again.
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
CHECK_S="${CHECK_S:-60}"
FIXED_LINK=""

mkdir -p logs
# Last known fixed link, so the watchdog can check it even if the first deploy fails.
FIXED_LINK=$(grep -oE 'https://[a-z0-9.-]+\.workers\.dev' "$WORKER_LOG" 2>/dev/null | tail -1)
say() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }

command -v cloudflared >/dev/null || { echo "cloudflared missing: brew install cloudflared"; exit 1; }
USE_WORKER=""
check_wrangler() {  # whoami also refreshes an expired OAuth token
  if command -v wrangler >/dev/null && wrangler whoami 2>/dev/null | grep -q "You are logged in"; then
    USE_WORKER=1
  else
    USE_WORKER=""
    say "wrangler not installed or not logged in: only the tunnel URL is printed (run 'wrangler login' once)"
  fi
}
check_wrangler

deploy_worker() {  # $1 = tunnel URL, or empty for the offline page
  check_wrangler
  [ -n "$USE_WORKER" ] || return 1
  if (cd "$WORKER_DIR" && wrangler deploy --var "TARGET:$1") >>"$WORKER_LOG" 2>&1; then
    link=$(grep -oE 'https://[a-z0-9.-]+\.workers\.dev' "$WORKER_LOG" | tail -1)
    [ -n "$link" ] && FIXED_LINK="$link"
    if [ -n "$1" ]; then say "fixed link: ${link:-<see $WORKER_LOG>} -> $1"; else say "worker switched to offline page"; fi
  else
    say "worker deploy failed, see $WORKER_LOG"
    return 1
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
  # Watchdog instead of a plain `wait`: the tunnel can die at Cloudflare while cloudflared runs on.
  fails=0
  while kill -0 "$TUNNEL_PID" 2>/dev/null; do
    sleep "$CHECK_S"
    if curl -s -m 15 -o /dev/null -f "$url/_stcore/health"; then
      fails=0
    else
      fails=$((fails + 1))
      say "watchdog: tunnel check failed ($fails/3)"
      if [ "$fails" -ge 3 ]; then
        say "watchdog: tunnel unreachable - restarting it"
        stop_tunnel
        break
      fi
      continue
    fi
    if [ -n "$USE_WORKER" ] && [ -n "$FIXED_LINK" ]; then
      target=$(curl -s -m 15 -o /dev/null -w '%{redirect_url}' "$FIXED_LINK")
      if [ "${target%/}" != "$url" ]; then
        say "watchdog: fixed link points to '${target:-nothing}' - deploying again"
        deploy_worker "$url"
      fi
    fi
  done
  wait "$TUNNEL_PID" 2>/dev/null
  say "tunnel exited - restart in 5 s"
  TUNNEL_PID=""
  sleep 5
done
