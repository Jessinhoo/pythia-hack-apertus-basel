# ADR 0009: Public URL for the Streamlit app: quick tunnel plus a workers.dev redirect

- **Date:** 2026-12-04
- **Status:** accepted (04.12.2026, with a Tailscale Funnel backup, see the update below)
- **Sheet task:** JE2 (web part; hosting overall is JE5)

## Context

The Streamlit app only ran on `localhost`. The jury and the team should open it on a laptop or a phone
without installing anything, under one link that does not change. The app needs the local Swiss German
STT model (Flix, about 3 GB, CPU), the vector index and the API keys in `.env`; none of these should
leave the machine. The team has a free Cloudflare account and no own domain, and does not buy one.
JE5 plans to tunnel the chat widget (ADR 0008, port 8000); this ADR only covers the Streamlit app.

## Decision

- `src/scripts/serve.sh` keeps Streamlit running on `$PORT` (restart on exit or failed health check).
- `src/scripts/public_url.sh` starts a Cloudflare quick tunnel (no account) to `http://127.0.0.1:$PORT`
  and gets an `https://<random>.trycloudflare.com` address, which changes on every restart.
- The fixed link is a Cloudflare Worker on the free `workers.dev` subdomain
  (`https://pythia-css.<subdomain>.workers.dev`, code in `src/hosting/redirect/`). It answers every
  request with a 302 redirect to the current tunnel, path and query included. `public_url.sh` redeploys
  it with `wrangler deploy --var TARGET:<tunnel URL>` whenever the tunnel (re)starts, and switches it to an
  "offline" page on Ctrl+C. Without a wrangler login the script only prints the tunnel URL.

  ```bash
  wrangler login                           # once, in the browser
  PORT=8501 ./src/scripts/serve.sh         # terminal 1
  PORT=8501 ./src/scripts/public_url.sh    # terminal 2
  ```

- Redirect, not proxy: Streamlit keeps a websocket open; after the redirect the browser talks to the
  tunnel directly, so the worker never handles the websocket.
- The worker only redirects to `https://*.trycloudflare.com` (anything else gives the offline page).
- HTTPS also lets phone browsers use the microphone (`getUserMedia` needs a secure origin).
- Keys, models and logs stay on the machine. wrangler keeps its login in the user's home directory;
  no token is in the repo or in the logs.

## Rejected alternative(s)

- **Named Cloudflare tunnel with a fixed hostname:** needs a domain on Cloudflare; the team does not buy one.
- **Worker as reverse proxy:** would also keep the address bar on workers.dev, but every websocket frame
  would pass through the worker (free-plan request limits, more to go wrong); the redirect is enough.
- **Streamlit Community Cloud / a small VM:** the Flix model and the index would have to be uploaded,
  CPU latency would be worse, and the keys would sit on a third-party host.
- **ngrok:** needs an account; no advantage over the quick tunnel here.

## Consequences

- The app is only reachable while this Mac is awake and `serve.sh` and `public_url.sh` run.
- After the redirect the address bar shows the trycloudflare address; share and bookmark the workers.dev link.
- Quick tunnels have no uptime guarantee; `public_url.sh` restarts the tunnel and updates the worker.
- Anyone with the link can use the app and spends API quota; do not post the link publicly.

## Update 04.12.2026, 23:30: hosting decision for the event, backup via Tailscale Funnel

Decision (Tim, with Jack): the quick tunnel and the `workers.dev` link stay the main way for the jury test
and the finals on Sa 05.12. No rebuild before the freeze at 10:30. The quick tunnel already dropped once
on 04.12. (21:36), so there is a second, independent way in:

- **Tailscale Funnel** on the same Mac: `tailscale funnel --bg 8501` gives a fixed
  `https://<machine>.<tailnet>.ts.net` address without a domain and without a quick tunnel. Tested on
  04.12.: page 200, static files 200, Streamlit websocket upgrade 101 (like the quick tunnel and localhost).
  The setting survives restarts as long as the Tailscale app runs.
- The Funnel address is not in this public repo; the team has it in the chat. Share the `workers.dev`
  link first; give the Funnel address only if the `workers.dev` link fails.
- The Mac goes to the event in Basel. Checklist: `docs/event_hosting.md`.

Rejected: switching the main way to Funnel tonight (new and only tested once, the `workers.dev` link is
already in the slides and with the jury); Streamlit Community Cloud or a VM (see above).

Consequence: Funnel traffic passes Tailscale's relays (US company), like the quick tunnel passes Cloudflare.
Models, keys and logs stay on the Mac.
