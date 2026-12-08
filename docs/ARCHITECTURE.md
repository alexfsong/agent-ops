# Architecture

Four parts, each usable on its own: the **kit** that makes a repo agent-ready, the **queue** that says
what to work on, the **hosts** that run sessions, and the **views** that tell you what's going on. The default
setup runs agents in the cloud and needs nothing running on the Mac. Docker is optional: the Grafana stack and
the sandboxed runner.
Why each choice was made is in [docs/agents/DECISIONS.md](agents/DECISIONS.md).

## 1. The kit (per repo)

`ao bootstrap PATH --stack S` installs it; `ao sync` keeps every project on the current version
(`KIT_VERSION`). There are three kinds of files:

| Kind | Files | On sync |
|---|---|---|
| managed | `.claude/hooks/kit/*`, `.claude/skills/*`, `.claude/agents/*`, `scripts/agent/{agentkit.py,gh-agent,agent-events,secret-scan}`, `docs/agents/README.md`, `.github/workflows/{agent-verify,agent-events}.yml`, issue template | overwritten |
| seeded | `scripts/verify`, `scripts/agent/setup`, `.claude/guard-patterns`, `docs/agents/{PROGRESS,DECISIONS,ROADMAP}.md`, PR template | written once, then the project owns them |
| merged | `.claude/settings.json` (permissions are unioned, kit hooks replaced, `OTEL_RESOURCE_ATTRIBUTES=project=<name>` set), the `CLAUDE.md` block between `agent-kit:start/end`, `.gitignore` lines | updated in place |

Hooks (all Python, stdlib only):

- **SessionStart** runs `scripts/agent/setup` and prints the queue head, the current claim and the memory files.
- **PreToolUse guard** checks every Bash command and file path. It blocks pushes to protected or default
  branches, force pushes, `gh pr merge`, secrets (paths and env dumps), deploy commands, writes to the
  guardrail files, and each repo's own `.claude/guard-patterns`. It also looks inside `bash -c`, `eval`,
  `sudo` and `env` wrappers. Exit code 2 blocks the call and tells the agent why.
- **Stop gate** applies only while the session holds a claim. If the tree changed since the last
  `scripts/verify` stamp it runs verify. It asks for PROGRESS and journal updates, and requires a hand-off:
  a PR or a `block` question. A session gets 3 nudges (1 when someone is watching), then is let go.
- **Notification** sends "Claude needs you" to your phone through ntfy.

Per-project options live in `projects.json` under `kit_options`. `ao sync` writes them into
`.claude/agent-kit.json`, a guardrail file agents can't edit:
- `"session_start": "quiet"` makes the SessionStart hook print nothing unless the session holds a claim.
  This suits repos used mostly for something else, such as Montessori's tutoring sessions. `/next-task`
  reads the queue itself, so agent sessions lose nothing.
- `"allow_default_push": ["digests/**", ...]` lets a plain, fast-forward push to the default branch
  through when every file it changes matches a glob. This is for routines that commit generated output,
  like news-aggregator's daily digest. Code changes still need a PR, and anything the guard can't
  establish (no origin ref, not a fast-forward) is refused.

The verify stamp is a hash of the working tree (code only: `*.md` and `docs/**` are excluded), stored in
`.claude/state/verify.json`. A session that already ran verify on the same code isn't made to run it again.

## 2. The queue (GitHub issues + labels)

```mermaid
stateDiagram-v2
  [*] --> proposed: agent or /groom suggests
  proposed --> ready: you approve (agent:ready)
  [*] --> ready: you file it ready
  ready --> wip: session claims it
  wip --> review: PR opened (gh-agent pr)
  wip --> blocked: question asked (gh-agent block)
  blocked --> ready: you answer
  review --> fix: you request changes (agent:fix on the PR)
  fix --> review: agent pushes fixes
  review --> [*]: you merge
  wip --> ready: stale >24h, picked up again
```

The pick order is `agent:fix` PRs first, then `agent:now`, then `agent:ready`, then stale `agent:wip`.
Within each group items go by `prio:p0`–`p3`, then project weight, then age. `blocked`, `human-only`
and fresh `wip` items are never picked. Everything goes through `gh api` (REST), because GraphQL `gh`
commands fail in cloud sessions. `scripts/agent/gh-agent` is the only client agents use. Its comments
carry a session link, so you can jump from an issue to the session that worked on it.

## 3. Hosts

| Host | Started by | Permissions | Labelled |
|---|---|---|---|
| Cloud routine | schedule (claude.ai/code/routines), or one tap: `agent:now` → `agent-events` → the routine's API trigger | cloud sandbox; pushes only to `claude/*` | `host.kind=cloud` |
| Cloud, many at once | `/fleet run` in a session on agent-ops (session tools), or `ao fleet --run` (`claude --cloud` per item) | same | `cloud` |
| Cloud on demand | `ao launch P N --cloud`, or a session started in the Claude app | same | `cloud` |
| Mac, interactive | `ao launch P [N]` or plain `claude` | your usual prompts | `local` |
| Mac, headless | `ao loop P` | `acceptEdits` + the guard hook | `loop` |
| Firewalled runner | `ao loop P --docker` | `bypassPermissions`, but only inside a container with default-deny egress, no capabilities and no sudo | `runner` |

## 4. Views: what's going on

```mermaid
flowchart LR
  s[cloud sessions] -- "gh-agent: labels + comments with a session link" --> gh[(GitHub)]
  gh -- "label / CI events" --> ev[agent-events workflow on GitHub's runners]
  ev -- push with Session / GitHub buttons --> ntfy([ntfy → phone])
  ev -- "agent:now / agent:fix → API trigger" --> r[worker routine] --> s
  gh -- "ao cockpit --json: items + session links" --> fleet[/fleet session/]
  fleet -- "list / create / message sessions" --> s
  fleet -- "refresh: ao board → snapshot file" --> dash[(Agent sessions dashboard)]
  pane[Agents pane: agent-cockpit mod] -- "every 20 s: list_sessions · replies: send_message" --> s
  app([Claude app · claude.ai/code · desktop]) <-- "watch, answer, steer" --> s
```

- **Sessions are the unit you watch.** Every agent is a cloud session in the Claude app, where you see its
  transcript live and reply to it.
- **The trail on each item:** `gh-agent` signs every comment with the session's link. `agentkit.agent_trail` reads the
  newest link and the open question back. `ao cockpit` (and `--json`) shows them, so you can go from an issue to
  the session that's working on it.
- **Pushes:** `.github/workflows/agent-events.yml` runs on `issues`/`pull_request_target` label events and on
  failed `agent-verify` runs for `claude/*` branches. A job runs only for the labels that matter; skipped jobs
  cost no Actions minutes. It sends ntfy pushes with buttons to the session and the issue or PR. For blocked
  items, the push includes the question.
- **One-tap dispatch:** the same workflow posts to the worker routine's `/fire` endpoint when an issue gets
  `agent:now` (or a PR `agent:fix`). The payload carries the item number. The worker prompt treats it as data,
  checks the item's labels, and runs `/next-task <n>`.
- **`/fleet`** (agent-ops only) combines GitHub (`ao cockpit --json`, `ao fleet --json`) with the session tools
  of a cloud session (`list_sessions`, `create_session`, `send_message`…). It starts, watches and steers agents
  from one conversation, and approvals stay with you.
- **The Agent sessions dashboard** is a Claude artifact (the Data type) that reads one JSON file. To refresh it, a
  session reads `list_sessions` and `get_session`. `ao board` then joins them with GitHub: it finds the item each
  session works on (by the item's trail link, a `<project>#<n>` title or a `claude/issue-<n>` branch), plus the PR
  on that branch and its CI. It sorts every session into needs-you, stopped, working, review, up next or done.
  The session uploads the file and points the dashboard at it. It's a snapshot because the session list is only
  reachable through a session's tools, not from a page.
- **The Agents pane** is the live view: a Claude Code mod (`plugins/agent-cockpit`) loaded into a cloud session on
  agent-ops by `/fleet cockpit`. Its hooks call the session tools from code (`$.mcp.call`): `list_sessions` every
  20 s while the pane is on screen, `send_message` for a reply. So it costs no model turns. It draws the pane on
  each surface that shows the session (desktop and phone apps), keeps its cards in the session's `$.state`, and turns
  `@n …` typed by the person into a reply to card n.

## 5. Observability (optional, Docker)

```mermaid
flowchart LR
  cc[Claude Code sessions] -- OTLP :4318 local / :443 via Caddy for cloud --> col[OTel collector]
  col -- metrics --> prom[(Prometheus, 400d)]
  col -- events --> loki[(Loki)]
  gh[(GitHub)] -- REST, every 5 min --> bridge[bridge.py]
  bridge -- agent_* metrics --> prom
  bridge -- state changes --> ntfy([ntfy])
  prom & loki --> graf[Grafana: Agent cockpit, Claude Code usage]
  graf -- alerts webhook --> bridge
```

- Labels come from settings. Each repo's settings set `project=`; Claude Code honours
  `OTEL_RESOURCE_ATTRIBUTES` from repo settings, though not the exporter variables. Sessions started by
  `ao` add `host.kind` through `--settings`, because settings env beats the process environment. The
  collector marks sessions that carry `ccr.session.id` as `cloud` and everything else as `local`.
- The collector drops session ids from metrics (cardinality) along with personal identifiers (email,
  account and organization ids). Loki keeps session ids, for drill-down.
- The bridge exports queue depth, items by state, stale work, PRs and CI state as `agent_*` metrics. It
  pushes a phone notification when something changes state (blocked, ready for review, CI failing,
  merged…) and relays Grafana alerts (token burn spike, bridge down) to ntfy.
- `ops/observability/smoke_test.py` sends synthetic telemetry and checks every dashboard query, the
  provisioning, the label rules and the alert path end to end.
