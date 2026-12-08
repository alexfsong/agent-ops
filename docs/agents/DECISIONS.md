# Decisions

Why things are the way they are. Newest first. One entry per decision: date, decision, why, alternatives.

- 2026-12-08 · **Work queue = GitHub issues + `agent:*` labels, REST only.** Visible from the phone, works in
  cloud sessions (where GraphQL `gh` commands fail), no extra service. Alternatives: Beads, Linear, a local DB.
- 2026-12-08 · **Guardrails are hooks, not prompts.** A PreToolUse guard blocks pushes to default branches,
  force pushes, secrets, deploys and guardrail edits; a Stop gate makes sessions verify and hand off.
  Prompts alone are not enforcement.
- 2026-12-08 · **Unattended local runs only in the firewalled runner.** `bypassPermissions` is used only
  inside a container with default-deny egress, no capabilities and no sudo for the agent user.
- 2026-12-08 · **Telemetry labelled per repo.** `project=` lives in each repo's settings (the one OTel variable
  repo settings may set); `host.kind` comes from `ao --settings` or the collector (cloud sessions).
- 2026-12-08 · **Self-hosted Grafana stack, not a SaaS.** Free, keeps prompts/code off third-party services,
  and 400 days of history on a laptop or small VPS.
