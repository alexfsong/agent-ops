# Observability

Grafana (dashboards *Agent cockpit* and *Claude Code usage*, plus alerts), Prometheus (400 days), Loki,
an OpenTelemetry collector for Claude Code, and `bridge/bridge.py`. The bridge turns the GitHub queue into
metrics and phone notifications, and relays Grafana alerts to ntfy.

- Start: `ao dashboard up` (reads `.env`; `ops/mac/setup.sh` creates it from `.env.example`). Open: `ao dashboard open`.
- Check end to end: `ao dashboard smoke`, which sends synthetic telemetry and checks every panel query and the alert path.
- Dashboards are generated: edit `grafana/build_dashboards.py`, then run it. Don't hand-edit the JSON.
- Profiles (set `COMPOSE_PROFILES` in `.env`): `public` adds Caddy (TLS for Grafana, authenticated OTLP on :443,
  for cloud sessions); `ntfy` adds a self-hosted ntfy server.
- How the pieces fit: [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md#4-observability).
