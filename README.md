# agent-ops

A small control plane for running Claude Code agents on all of my projects without babysitting them,
and still knowing what's going on.

- **A queue I control from my phone.** Work is GitHub issues. An issue becomes agent work when it gets
  the `agent:ready` label (or `agent:now`). Agents only pick up what I've approved, and they end every
  session with a PR or a specific question.
- **Guardrails that are enforced, not requested.** Hooks in every repo block pushes to the default branch,
  force pushes, secrets, deploys and edits to the guardrails themselves. A stop gate makes agents verify
  their work and hand off before they finish.
- **Agents that run while I'm away.** Scheduled cloud routines work through the queue on my plan's
  quota. On the Mac, `ao loop` can run it headlessly in a firewalled container.
- **One place to look.** `ao cockpit` in the terminal, a Grafana dashboard (queue, PRs, CI, tokens, cost,
  sessions), phone notifications through ntfy, and a weekly review issue.

```mermaid
flowchart LR
  me([me: phone / Mac]) -- "label agent:ready / agent:now" --> gh[(GitHub issues + PRs)]
  gh -- "/next-task picks the top item" --> agents
  subgraph agents [Claude Code sessions]
    cloud[cloud routines] ~~~ mac[Mac: ao launch / ao loop] ~~~ runner[firewalled runner]
  end
  agents -- "branch claude/issue-N, PR, or a blocking question" --> gh
  agents -- OpenTelemetry --> obs[collector → Prometheus + Loki]
  gh -- bridge --> obs
  obs --> grafana[Grafana dashboards + alerts] --> ntfy([ntfy → phone])
  gh --> cockpit[ao cockpit / weekly review]
```

## Quick start (Mac)

1. Create an empty private GitHub repo `agent-ops`, push this checkout to it, and clone it next to your
   projects (for example `~/code/agent-ops`).
2. Run `ops/mac/setup.sh`. It installs the tools, signs in to GitHub, puts `ao` on your PATH, clones your
   projects, sets up phone notifications, starts the dashboard and turns on telemetry. Every step asks
   first, and re-running it is safe.
3. Merge the `claude/agent-kit` branch in each project. That branch adds the hooks, skills, queue client,
   CI check and memory files.
4. Create the cloud routines: `ao routines` prints the setup sheet (about 2 minutes per routine).
5. File work: `ao new dst-syndicate "Add a leaderboard task" --ready`. You can also label any issue
   `agent:ready` from the GitHub app.

Details, including the cloud environment and a VPS option, are in [docs/RUNBOOK.md](docs/RUNBOOK.md).

## Daily use

| You want to… | Do this |
|---|---|
| See what needs you | `ao cockpit` (or `--watch 60`), the Grafana *Agent cockpit*, or your phone |
| Give agents work | `ao new <project> "title" --ready`, or label an issue `agent:ready` (`agent:now` = next) |
| Answer a blocked agent | Reply on the issue, then swap `agent:blocked` → `agent:ready` (or `ao dispatch <project> N`) |
| Ask for changes on a PR | Review on GitHub, then label the PR `agent:fix` |
| Work on something yourself | `ao launch <project> [N]` (add `--cloud` to run it in the cloud) |
| Burn down the queue tonight | `ao loop <project> --max 3` (or `--docker` for the sandboxed runner) |
| Check costs and activity | `ao dashboard open` → *Claude Code usage* |

## Commands

`ao doctor` · `bootstrap PATH` · `sync [--check]` · `labels` · `queue` · `cockpit` · `new` · `dispatch` ·
`launch` · `loop` · `routines` · `telemetry` · `dashboard` · `report`. Run `ao -h` for the details.

## Layout

| Path | What |
|---|---|
| `bin/ao` | the CLI (stdlib Python) |
| `projects.json` | registered projects: repo, stack, weight, worker schedule |
| `kit/` | the per-repo agent kit: `managed/` (kept in sync), `seed/` (written once), settings, CLAUDE.md block |
| `stacks/` | setup/verify/guard rules per toolchain: hardhat, node, python, generic |
| `routines/` | prompts for the scheduled cloud sessions |
| `ops/observability/` | collector, Prometheus, Loki, Grafana (dashboards + alerts), GitHub bridge, ntfy |
| `ops/runner/` | the firewalled container for unattended local runs |
| `ops/mac/` | one-time Mac setup |
| `docs/` | [architecture](docs/ARCHITECTURE.md), [runbook](docs/RUNBOOK.md), [security](docs/SECURITY.md) |

agent-ops runs on its own kit too: agents can take issues here, under the same rules (see `CLAUDE.md`).
