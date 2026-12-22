# agent-ops

A small control plane for running Claude Code agents on all of my projects without babysitting them,
and still knowing what's going on. It works from a phone or a laptop. Agents run in the cloud, so
nothing heavy runs on the Mac.

- **A queue I control from my phone.** Work is GitHub issues. An issue becomes agent work when it gets
  the `agent:ready` label (or `agent:now`). Agents only pick up what I've approved, and they end every
  session with a PR or a specific question.
- **Approve once, review once.** I approve a milestone from the roadmap in the GitHub app. The queue runner (GitHub
  Actions) plans it, builds it in slices and decides the small things. A separate, read-only agent checks every batch,
  and I get one finished PR. Agents ask me only about what matters: money, secrets, data, direction. See [docs/WORKFLOW.md](docs/WORKFLOW.md).
- **Cloud agents I can watch and talk to.** Every agent is a Claude Code cloud session. I watch it live and
  answer it in the Claude app (Code tab), on claude.ai/code or in the desktop app.
- **One session to run them all.** `/fleet` in a session on this repo shows what every agent is doing and
  what needs me. It starts agents on the approved queue and relays my answers.
- **A live cockpit on the desktop.** `/fleet cockpit` in a session on agent-ops opens the *Agents* pane beside it
  in the desktop app (the phone app doesn't draw mod panes). It lists every session grouped by what it needs from
  you, updates itself every 20 seconds, and has a reply box and an Open link on each card.
- **A roadmap you can see.** Each Sunday the runner grooms every project against its roadmap: it proposes up to 2
  issues, each tied to a roadmap item, and keeps a "📍 Roadmap and weekly review" issue up to date. With no roadmap,
  it drafts one for you to approve.
- **Limits on runaway work.** Nothing is built without your approval, plus a daily cap per repo, a review budget, one
  item at a time and two tries per item (`docs/RUNBOOK.md`, "Limits").
- **Pushes, and starts from the phone.** Each repo's GitHub Actions push to my phone (ntfy) when an agent starts,
  asks a question, opens a PR or breaks CI. Labeling an issue `agent:now` in the GitHub app starts the Actions
  runner on it (`docs/WORKFLOW.md`).
- **One board for every project.** The GitHub Project *Agents* lists every open agent issue and PR across the
  repos, in columns by what it needs: review & merge, needs you, approve spec, and so on. It works in the GitHub
  app too.
- **Kit updates roll themselves out.** Merge a kit change here once: `kit-sync` opens a sync PR in every project
  and merges each one when that repo's checks pass.
- **Guardrails that are enforced, not requested.** Hooks in every repo block pushes to the default branch,
  force pushes, secrets, deploys and edits to the guardrails themselves. A stop gate makes agents verify
  their work and hand off before they finish.

```mermaid
flowchart LR
  me([me: Claude app / GitHub app / Mac]) -- "label agent:ready / agent:now, or /fleet run" --> gh[(GitHub issues + PRs)]
  gh -- "/next-task picks the item" --> agents
  subgraph agents [Claude Code cloud sessions]
    runner[Actions runner: agent:ready / agent:now] ~~~ fleet[started by /fleet or ao fleet]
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
| Every session, live, with reply boxes | not on the phone | the Agents pane: `/fleet cockpit` in a session on agent-ops |
| Start agents | label `agent:now` · `/fleet run` | `ao fleet --run` · `/fleet run` |
| PRs, approvals | GitHub app · `ao links` searches | GitHub · `ao dispatch` |
| Usage | claude.ai → Settings → Usage | same |

## Quick start (cloud first: no Mac needed after one command)

1. Secrets, once, in agent-ops → Settings → Secrets and variables → Actions: `CLAUDE_CODE_OAUTH_TOKEN` (from
   `claude setup-token`, the one command that needs a computer), `AGENT_OPS_TOKEN` (a classic token: `repo`,
   `workflow`, `project`) and `AGENT_NTFY_URL` (your ntfy topic).
2. Turn projects on: agent-ops → Actions → **project-setup** → Run workflow (project name, runner `on`).
3. Phone: install the **Claude** app, the **GitHub** app and **ntfy**.
4. Work from anywhere:
   - file an issue and label it `agent:spec`, then approve the spec with `agent:ready`;
   - watch the **Agents** project;
   - merge PRs that land in 👀 Review & merge;
   - steer in a cloud session (`/next-task <n>`, `/fleet`).
   Kit changes roll out by themselves (`kit-sync`).

`ops/mac/setup.sh` and the `ao` CLI still work on a Mac, but nothing needs them.

Details are in [docs/RUNBOOK.md](docs/RUNBOOK.md). Where this is heading (a pinned board issue, stuck-agent
detection, retry/park labels, priorities): [docs/agents/ROADMAP.md](docs/agents/ROADMAP.md).

## Daily use

| You want to… | Do this |
|---|---|
| See what needs you | the Agents pane (`/fleet cockpit`), ntfy pushes, `/fleet`, `ao cockpit` (or `--watch 60`), `ao links` |
| Give agents work | Label an issue `agent:spec` (or `ao new <project> "title" --spec`), read the spec, then label it `agent:ready` (`agent:now` = next) |
| Steer an agent | Open a cloud session on the repo and run `/next-task <n>` |
| Start several agents | `/fleet run 3`, or `ao fleet --run` on the Mac (limits: `fleet` in `projects.json`) |
| Answer a blocked agent | Type in its card in the Agents pane (or `@N …` in that chat). Or tap the push to open its session and reply there, or `/fleet answer <project>#N …` |
| Ask for changes on a PR | Review on GitHub, then label the PR `agent:fix` (or reply in its session) |
| Work on something yourself | `ao launch <project> [N]` (add `--cloud` to run it in the cloud) |
| Check costs and activity | claude.ai → Settings → Usage |

## Commands

`ao doctor` · `bootstrap PATH` · `sync [--check]` · `labels` · `queue` · `cockpit` · `fleet` · `links` · `new` ·
`dispatch` · `launch` · `routines` · `secrets` · `report`. Run `ao -h` for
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
| `plugins/agent-cockpit/` | the Agents pane mod (desktop app) |
| `ops/mac/` | one-time Mac setup |
| `docs/` | [architecture](docs/ARCHITECTURE.md), [runbook](docs/RUNBOOK.md), [security](docs/SECURITY.md) |

agent-ops runs on its own kit too: agents can take issues here, under the same rules (see `CLAUDE.md`).
