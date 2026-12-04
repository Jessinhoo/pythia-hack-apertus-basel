// Fixed link for the Streamlit app: pythia-css.<subdomain>.workers.dev redirects (302) to the
// current Cloudflare quick tunnel (https://<random>.trycloudflare.com). The tunnel URL changes on
// every restart, so src/scripts/public_url.sh redeploys this worker with TARGET set to the new URL.
// A redirect instead of a proxy: Streamlit needs a websocket straight to the tunnel.

const OFFLINE = `<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pythia</title>
<body style="font-family: system-ui, sans-serif; max-width: 32rem; margin: 4rem auto; padding: 0 1rem">
<h1>Pythia ist gerade offline</h1>
<p>Der Prototyp läuft auf einem Rechner des Teams und ist im Moment nicht erreichbar.
Bitte später noch einmal versuchen.</p>
</body></html>`;

export default {
  async fetch(request, env) {
    const target = (env.TARGET || "").trim();
    if (!/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(target)) {
      return new Response(OFFLINE, {
        status: 503,
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
      });
    }
    const url = new URL(request.url);
    return new Response(null, {
      status: 302,
      headers: { location: target + url.pathname + url.search, "cache-control": "no-store" },
    });
  },
};
