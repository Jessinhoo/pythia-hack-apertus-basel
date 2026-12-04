# ADR 0009: Public URL for the Streamlit app through a Cloudflare quick tunnel

- **Date:** 2026-12-04
- **Status:** proposed
- **Sheet task:** JE2 (web part; hosting overall is JE5)

## Context

The Streamlit app only ran on `localhost`. The jury and the team should open it on a laptop or a phone
without installing anything. The app needs the local Swiss German STT model (Flix, about 3 GB, CPU),
the vector index and the API keys in `.env`; none of these should leave the machine.
JE5 plans to tunnel the chat widget (ADR 0008, port 8000); this ADR only covers the Streamlit app.

## Decision

- `src/scripts/serve.sh` keeps Streamlit running on `$PORT` (restart on exit or failed health check).
- A Cloudflare quick tunnel points a public HTTPS URL at it, without an account:

  ```bash
  PORT=8501 ./src/scripts/serve.sh
  cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8501
  ```

  The URL (`https://<random>.trycloudflare.com`) is printed in the cloudflared output.
- HTTPS from the tunnel also lets phone browsers use the microphone (`getUserMedia` needs a secure origin).
- Keys, models and logs stay on the machine; the tunnel only forwards HTTP and the Streamlit websocket.

## Rejected alternative(s)

- **Streamlit Community Cloud / a small VM:** the Flix model and the index would have to be uploaded,
  CPU latency would be worse, and the keys would sit on a third-party host.
- **Named Cloudflare tunnel with a fixed domain:** stable URL, but needs a Cloudflare account and a
  domain; open for the team to decide.
- **ngrok:** needs an account; no advantage over the quick tunnel here.

## Consequences

- The app is only reachable while this Mac is awake and both processes run.
- The URL changes every time cloudflared restarts; quick tunnels have no uptime guarantee.
- Anyone with the URL can use the app and spends API quota; do not post the URL publicly.
