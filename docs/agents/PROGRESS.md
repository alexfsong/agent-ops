# Progress

## State (2026-12-08)
- Kit 1.0.0 built; installed in dst-syndicate (branch `claude/agent-kit`) and in agent-ops itself.
- `ao` CLI complete; observability stack smoke test passes end to end; runner image builds and its firewall
  and privilege drop are tested; Mac setup script tested with stand-ins.
- Telemetry labels: each repo's `.claude/settings.json` sets `project=`; `ao` adds `host.kind` via `--settings`;
  the collector marks sessions with `ccr.session.id` as cloud.

## Projects
- dst-syndicate: kit 1.1.0 on branch `claude/agent-kit` (not merged yet). Worker routine Mon/Thu.
- news-aggregator: kit 1.1.0 on `claude/agent-kit` (not merged). `allow_default_push: digests/**, state/**`.
  Its digest routine pushes from inside the CLI (the guard never sees it), so the kit doesn't change it.
  Worker routine Tue/Fri in Default (no Resend key there, so issue work can't send email).
- montessori: kit 1.1.0 on `claude/agent-kit` (not merged). `session_start: quiet` keeps lessons free of
  queue context. No worker schedule: agents only take issues you file.
- agent-ops: on its own kit; pushed to GitHub.
- Soma: empty on GitHub; bootstrap when it has code.

## Next up
- Merge `claude/agent-kit` in dst-syndicate, news-aggregator and montessori.
- Create the routines (`ao routines` prints the sheet). Routines use Default unless a project names its own
  environment in projects.json.

## Gotchas
- `gh issue`/`gh pr` (GraphQL) fail in cloud sessions: everything goes through `gh api` (REST).
- Claude Code ignores OTel *exporter* variables in repo settings, but honours `OTEL_RESOURCE_ATTRIBUTES` there.
  Settings env beats the process env, so labels for sessions `ao` starts go through `--settings`.
- The collector (0.166) always adds unit suffixes to metric names: dashboards match `claude_code_<name>.*`.
