# Progress

## State (2026-12-08)
- **Cloud-first** (branch `claude/cloud-first`, kit 1.2.0). Agents run as cloud sessions; nothing heavy runs on
  the Mac (8 GB). You watch and answer agents in the Claude app. `/fleet` in a session on agent-ops starts and
  steers many of them. The `agent-events` workflow in each repo pushes to ntfy and fires the worker routine on
  `agent:now`.
- `ao cockpit` shows each item's agent session link (`--json` for `/fleet`). `ao fleet` plans and starts
  agents within `fleet` limits. `ao secrets` sets the Actions secrets. `ao links` gives GitHub searches for the
  phone.
- **Agents pane (live cockpit)**: `plugins/agent-cockpit`, a Claude Code mod. `/fleet cockpit` loads it into a cloud
  session on agent-ops. It lists every session by what it needs and refreshes every 20 s while on screen. It has a
  reply box and an Open link per card, and `@n …` in the chat replies too. All of it runs from code, with no model
  turns. Tests: `claude plugin test plugins/agent-cockpit` (8). `tests/test_cockpit_mod.py` runs them when `claude`
  is installed.
- **Agent sessions dashboard**: a private Claude artifact (`dashboard` in `projects.json`) with every session
  from the past week: status, question, progress, issue/PR/CI and a link. It's a snapshot now, not the live view:
  `/fleet refresh` updates it through `ao board`. An optional refresh routine is in `ao routines`.
- `ops/mac/setup.sh` is light by default. `--with-docker` adds the Grafana stack and the runner. Both still
  work and are tested.
- Telemetry labels: each repo's `.claude/settings.json` sets `project=`; `ao` adds `host.kind` via `--settings`;
  the collector marks sessions with `ccr.session.id` as cloud.

## Projects
- dst-syndicate, news-aggregator, montessori: kit 1.1.0 merged; 1.2.0 on `claude/agent-kit-1.2.0` (not merged).
- news-aggregator: `allow_default_push: digests/**, state/**`. Its digest routine pushes from inside the CLI (the
  guard never sees it). Worker routine Tue/Fri in Default (no Resend key there, so issue work can't send email).
- montessori: `session_start: quiet`. No worker schedule: agents only take issues you file or `/fleet run`.
- agent-ops: on its own kit. Soma: empty on GitHub; bootstrap when it has code.

## Next up
- Merge `claude/cloud-first` here, then each project's `claude/agent-kit-1.2.0`.
- On the Mac: `ops/mac/setup.sh` again (it offers to turn off telemetry pointing at a local dashboard, and runs
  `ao secrets`). Then `ao secrets --check`.
- Create the worker routines (`ao routines`). Optionally add an API trigger and run `ao secrets <p> --routine`.
- First live run of `/fleet run` (not yet exercised against real sessions: it needs a person's go-ahead to spend quota).
- Try the Agents pane on the phone app: whether it draws the reply boxes there (else `@n` in the chat), and how
  long an idle cockpit session runs before it sleeps (one slept within about 4 hours).
- First `/fleet refresh` from a fresh session on agent-ops. The first snapshot was taken by hand with the same tools
  and `ao board`, not through the skill. Optional: the *dashboard refresh* routine (`ao routines`).

## Gotchas
- The Agents pane mod lives in the session's machine (`~/.claude/dev-mods/<session>/`), not in the repo's plugin
  settings. When an idle session restarts, the files survive but the engine doesn't load them until the
  plugin-authoring skill loads again. That's what `/fleet cockpit` does. A mod's `atom` needs literal
  `{ plugin, key }` references: validate refuses a helper that builds them.
- `list_sessions` has no repo, branch, model or cost: `/fleet refresh` calls `get_session` for each session. A
  session can't report its own final state, so `ao board` leaves the refreshing one out
  (`CLAUDE_CODE_REMOTE_SESSION_ID` is `cse_<id>` for session `session_<id>`).
- `gh issue`/`gh pr` (GraphQL) fail in cloud sessions: everything goes through `gh api` (REST).
- Routine GitHub *issue* triggers can't filter by label (only PR triggers have filters): use the API trigger
  through `agent-events` for `agent:now`.
- Session links in gh-agent footers sit inside `_italics_`: session ids are `session_[A-Za-z0-9]+`, so never let
  the pattern swallow `_`.
- Claude Code ignores OTel *exporter* variables in repo settings, but honours `OTEL_RESOURCE_ATTRIBUTES` there.
  Settings env beats the process env, so labels for sessions `ao` starts go through `--settings`.
- The collector (0.166) always adds unit suffixes to metric names: dashboards match `claude_code_<name>.*`.
