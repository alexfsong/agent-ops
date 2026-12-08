# agent-ops

A small control plane for running Claude Code agents on all of my projects without babysitting them,
and still knowing what's going on. It works from a phone or a laptop. Agents run in the cloud, so
nothing heavy runs on the Mac.

- **A queue I control from my phone.** Work is GitHub issues. An issue becomes agent work when it gets
  the `agent:ready` label (or `agent:now`). Agents only pick up what I've approved, and they end every
  session with a PR or a specific question.
- **Cloud agents I can watch and talk to.** Every agent is a Claude Code cloud session. I watch it live and
  answer it in the Claude app (Code tab), on claude.ai/code or in the desktop app.
- **One session to run them all.** `/fleet` in a session on this repo shows what every agent is doing and
  what needs me. It starts agents on the approved queue and relays my answers.
- **A live cockpit.** `/fleet cockpit` in a session on agent-ops opens the *Agents* pane beside it. It lists every
  session grouped by what it needs from you, updates itself every 20 seconds, and has a reply box and an Open link
  on each card. Typing `@2 your answer` in the chat answers card 2. The *Agent sessions* dashboard (a private Claude
  artifact; `ao links` prints its link) is a snapshot of the same list, with issues, PRs and CI, for sharing.
- **Pushes, and one-tap starts.** Each repo's GitHub Actions push to my phone (ntfy) when an agent starts,
  asks a question, opens a PR or breaks CI. Labeling an issue `agent:now` in the GitHub app starts an agent
  on it.
- **Guardrails that are enforced, not requested.** Hooks in every repo block pushes to the default branch,
  force pushes, secrets, deploys and edits to the guardrails themselves. A stop gate makes agents verify
  their work and hand off before they finish.

```mermaid
flowchart LR
  me([me: Claude app / GitHub app / Mac]) -- "label agent:ready / agent:now, or /fleet run" --> gh[(GitHub issues + PRs)]
  gh -- "/next-task picks the item" --> agents
  subgraph agents [Claude Code cloud sessions]
    routine[scheduled routines] ~~~ fleet[started by /fleet or ao fleet] ~~~ tap[one tap: agent:now]
  end
  agents -- "branch claude/issue-N, PR, or a blocking question" --> gh
  gh -- "agent-events workflow" --> ntfy([ntfy push → phone])
  me <-- "watch, answer, steer" --> agents
```

## Where to look

| | On the phone | On the Mac |
|---|---|---|
| Watch an agent, answer it | Claude app → Code | Claude desktop app or claude.ai/code |
| What needs me, across everything | ntfy pushes · `/fleet` in a session on agent-ops | `ao cockpit` (with session links) · `/fleet` |
| Every session, live, with reply boxes | the Agents pane: `/fleet cockpit` in a session on agent-ops | same, in the desktop app |
| A snapshot to share | the Agent sessions dashboard (`/fleet refresh`) | same |
| Start agents | label `agent:now` · `/fleet run` | `ao fleet --run` · `/fleet run` |
| PRs, approvals | GitHub app · `ao links` searches | GitHub · `ao dispatch` |
| Usage | claude.ai → Settings → Usage | same |

## Quick start (Mac, any RAM)

1. Run `ops/mac/setup.sh`. It installs the CLI tools, signs in to GitHub, puts `ao` on your PATH and clones
   your projects. It also creates a private ntfy topic and stores it as each repo's `AGENT_NTFY_URL` secret.
   It's light by default: no Docker. Every step asks first, and re-running it is safe.
2. Phone: install the **Claude** app, the **GitHub** app and **ntfy** (subscribe to the topic `setup.sh` printed).
3. Merge each project's `claude/agent-kit-*` branch. The kit adds the hooks, skills, queue client, CI check,
   the agent-events workflow and the memory files.
4. Optional: set up schedules and one-tap dispatch. `ao routines` prints the sheet (about 2 minutes per routine).
5. File work, then start it: `ao new dst-syndicate "Add a leaderboard task" --ready`, or label any issue
   `agent:ready` from the GitHub app. Then `ao fleet --run`, or `/fleet run` in a session on agent-ops.

Details are in [docs/RUNBOOK.md](docs/RUNBOOK.md), including the optional Grafana dashboard
(`setup.sh --with-docker`, or on a VPS).

## Daily use

| You want to… | Do this |
|---|---|
| See what needs you | the Agents pane (`/fleet cockpit`), ntfy pushes, `/fleet`, `ao cockpit` (or `--watch 60`), `ao links` |
| Give agents work | `ao new <project> "title" --ready`, or label an issue `agent:ready` (`agent:now` = start now) |
| Start several agents | `/fleet run 3`, or `ao fleet --run` on the Mac (limits: `fleet` in `projects.json`) |
| Answer a blocked agent | Type in its card in the Agents pane (or `@N …` in that chat). Or tap the push to open its session and reply there, or `/fleet answer <project>#N …` |
| Ask for changes on a PR | Review on GitHub, then label the PR `agent:fix` (or reply in its session) |
| Work on something yourself | `ao launch <project> [N]` (add `--cloud` to run it in the cloud) |
| Check costs and activity | claude.ai usage page. The Grafana *Claude Code usage* dashboard if you run it |

## Commands

`ao doctor` · `bootstrap PATH` · `sync [--check]` · `labels` · `queue` · `cockpit` · `fleet` · `board` · `links` · `new` ·
`dispatch` · `launch` · `loop` · `routines` · `secrets` · `telemetry` · `dashboard` · `report`. Run `ao -h` for
the details.

## Layout

| Path | What |
|---|---|
| `bin/ao` | the CLI (stdlib Python) |
| `projects.json` | registered projects: repo, stack, weight, worker schedule, environment; `fleet` limits |
| `.claude/skills/fleet/` | `/fleet`: run and steer agents across every project from one session |
| `kit/` | the per-repo agent kit: `managed/` (kept in sync), `seed/` (written once), settings, CLAUDE.md block |
| `stacks/` | setup/verify/guard rules per toolchain: hardhat, node, python, generic |
| `routines/` | prompts for the scheduled cloud sessions |
| `ops/observability/` | optional: collector, Prometheus, Loki, Grafana, GitHub bridge (Docker; a VPS or a Mac with RAM to spare) |
| `ops/runner/` | optional: the firewalled container for unattended local runs |
| `ops/mac/` | one-time Mac setup |
| `docs/` | [architecture](docs/ARCHITECTURE.md), [runbook](docs/RUNBOOK.md), [security](docs/SECURITY.md) |

agent-ops runs on its own kit too: agents can take issues here, under the same rules (see `CLAUDE.md`).
