# 2026-12-08 · Initial build

**Goal:** a control plane for running agents across projects, with a queue, guardrails, routines,
dashboards and alerts.

**Done**
- Kit 1.0.0, `ao` CLI, observability stack (smoke test passes end to end), firewalled runner (firewall,
  privilege drop and fail-closed behaviour tested), Mac setup script (tested with stand-ins), docs.
- dst-syndicate on the kit (`claude/agent-kit`); agent-ops on its own kit.

**Learned**
- Repo settings may set `OTEL_RESOURCE_ATTRIBUTES` (only exporter variables are ignored there), and settings
  env beats the process env. So: `project=` in repo settings, `host.kind` via `--settings`, cloud detected
  by the collector from `ccr.session.id`.
- In cloud sessions the OTLP exporter goes through the egress proxy, so a public collector works once its
  host is allowed (a network secret does that).
- This sandbox's egress allows Ubuntu mirrors but not Debian's: the runner image is Ubuntu-based.

**Later the same day**
- Kit 1.1.0 adds per-project options: `session_start: quiet` and `allow_default_push`.
- news-aggregator and montessori got the kit on `claude/agent-kit` branches. The worry that the guard would
  break the digest routine was wrong: its push happens inside the CLI, where the guard doesn't look.
