# Progress

## State (2026-12-08)
- Kit 1.0.0 built; installed in dst-syndicate (branch `claude/agent-kit`) and in agent-ops itself.
- `ao` CLI complete; observability stack smoke test passes end to end; runner image builds and its firewall
  and privilege drop are tested; Mac setup script tested with stand-ins.
- Telemetry labels: each repo's `.claude/settings.json` sets `project=`; `ao` adds `host.kind` via `--settings`;
  the collector marks sessions with `ccr.session.id` as cloud.

## Next up
- Create the GitHub repo and push; merge `claude/agent-kit` in each project.
- Create the routines (`ao routines` prints the sheet) and the cloud environment.

## Gotchas
- `gh issue`/`gh pr` (GraphQL) fail in cloud sessions: everything goes through `gh api` (REST).
- Claude Code ignores OTel *exporter* variables in repo settings, but honours `OTEL_RESOURCE_ATTRIBUTES` there.
  Settings env beats the process env, so labels for sessions `ao` starts go through `--settings`.
- The collector (0.166) always adds unit suffixes to metric names: dashboards match `claude_code_<name>.*`.
