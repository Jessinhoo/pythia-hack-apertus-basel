# Hosting at the event (Sa 05.12.2026)

The app runs on Tim's Mac, which goes to the event in Basel. Decision and alternatives: ADR 0009.

## Two ways in

| | Address | When |
|---|---|---|
| Main | `https://pythia-css.<subdomain>.workers.dev` (redirect to the quick tunnel) | always share this one |
| Backup | `https://<machine>.<tailnet>.ts.net` (Tailscale Funnel) | only if the main link fails |

Both addresses are in the team chat, not in this public repo.

## Before leaving home

1. Mac on power until departure; all three background services run (app, tunnel, keep-awake):
   `launchctl list | grep ch.timrusch.pythia`.
2. Tailscale app running, `tailscale funnel status` shows "Funnel on".
3. Charger and a phone with a hotspot in the bag.

## At the venue

1. Mac on power, lid **open** (macOS sleeps with the lid closed without an external screen;
   the keep-awake service only prevents idle sleep).
2. Join the venue Wi-Fi (or the phone hotspot). cloudflared and Tailscale reconnect on their own; if the
   quick tunnel dies, `public_url.sh` starts a new one and points the `workers.dev` link to it.
3. Check from a phone on mobile data (not the venue Wi-Fi): open the main link, ask one text question,
   then the backup link.
4. If the main link shows the offline page or does not load after 2 minutes: share the backup link.
5. From 10:30 no code changes and no restarts unless the app is down.

## If both links fail

Run the app locally (`./src/scripts/run_demo.sh`) and demo on the Mac itself; the jury can watch on the
screen. Spoken questions still work through the Mac's microphone.
