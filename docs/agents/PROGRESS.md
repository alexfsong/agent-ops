# Progress

## State (2026-12-09)
- **Redesign under way: GitHub is the board, ntfy the alarm** (ROADMAP). Agents run as cloud sessions; nothing runs
  on the Mac. `/fleet` in a session on agent-ops starts and steers many of them. The `agent-events` workflow in each
  repo pushes to ntfy and fires the worker routine on `agent:now`.
- `ao cockpit` shows each item's agent session link (`--json` for `/fleet`). `ao fleet` plans and starts agents
  within `fleet` limits (2 at once, 1 per project: paced for Pro). `ao secrets` sets the Actions secrets. `ao links`
  gives GitHub searches for the phone. `ao launch P [N] [--cloud]` starts one by hand.
- **Agents pane**: `plugins/agent-cockpit`, a mod loaded by `/fleet cockpit`. Desktop app only: the phone app
  doesn't draw mod panes. Tests: `claude plugin test plugins/agent-cockpit` (8), run by `tests/test_cockpit_mod.py`
  when `claude` is installed.
- Retired 2026-12-09: Grafana/OTel (`ops/observability`), the Docker runner, `ao loop/telemetry/dashboard/board`,
  the snapshot sessions dashboard and `/fleet refresh`. `setup.sh` offers to turn off a leftover localhost telemetry
  export; `ao doctor` flags one.

## Projects
- dst-syndicate, news-aggregator, montessori: kit 1.1.0 merged; 1.2.0 on `claude/agent-kit-1.2.0` (not merged).
- news-aggregator: `allow_default_push: digests/**, state/**`. Its digest routine pushes from inside the CLI (the
  guard never sees it). Worker routine Tue/Fri in Default (no Resend key there, so issue work can't send email).
- montessori: `session_start: quiet`. No worker schedule: agents only take issues you file or `/fleet run`.
- agent-ops: on its own kit. Soma: empty on GitHub; bootstrap when it has code.

## Next up
- Phase 0 (needs you): create the worker routines and API triggers (`ao routines`, `ao secrets <p> --routine`),
  re-run `ops/mac/setup.sh` on the Mac, then run one real item end to end.
- Phase 1: the board Action and stuck rules (ROADMAP).

## Gotchas
- The Agents pane mod lives in the session's machine (`~/.claude/dev-mods/<session>/`), not in the repo's plugin
  settings. When an idle session restarts, the files survive but the engine doesn't load them until the
  plugin-authoring skill loads again. That's what `/fleet cockpit` does. A mod's `atom` needs literal
  `{ plugin, key }` references: validate refuses a helper that builds them.
- `list_sessions` has no repo, branch, model or cost; `get_session` does. `CLAUDE_CODE_REMOTE_SESSION_ID` is
  `cse_<id>` for session `session_<id>`.
- `gh issue`/`gh pr` (GraphQL) fail in cloud sessions: everything goes through `gh api` (REST).
- Routine GitHub *issue* triggers can't filter by label (only PR triggers have filters): use the API trigger
  through `agent-events` for `agent:now`.
- Session links in gh-agent footers sit inside `_italics_`: session ids are `session_[A-Za-z0-9]+`, so never let
  the pattern swallow `_`.
