# The agent workflow

How work moves from an idea to a merged PR. You approve **outcomes** and review **finished work**; agents run
everything in between. It's built on these practices:

- **Approve a milestone, not its tasks.** You approve one milestone from the roadmap and review one PR at the end.
- **A contract before code.** Agents write down what they'll build and how it will be checked, then build it.
- **A separate validator.** A fresh agent checks the work against the spec. The agent that wrote the code never
  marks its own work done.
- **Decisions in plain code.** A script decides what runs next, enforces the limits and promotes a PR. No model is
  involved in those decisions.

## Milestones: approve once, review once

```mermaid
flowchart TD
  you1{you label the milestone agent:ready} --> run[milestone run: plans, then builds the next slices on one branch]
  run -->|gh-agent checkpoint| val[validate run: a fresh agent checks the new slices]
  val -->|pass, slices left| run
  val -->|fail| fix[fix run] --> val
  val -->|pass, every slice built| review[one PR, ready for review: 🏁 push]
  run -.->|a question that stops it| ask[⛔ push] -.->|you comment| run
  review -->|you merge| done([done])
  review -->|you comment, then agent:fix| fix
```

- **The issue** is labeled `type:milestone`, and says what you'll be able to do and when it's done. `/groom` proposes
  the next one from the roadmap, or you write it. `agent:ready` starts it.
- **The plan** is one comment on the issue. Agents write it in the first run and then start building; you don't
  approve it. They split, merge, reorder, add and drop slices as they learn, and note why. Comment on the issue to
  change anything: the next run reads it first.
- **Effort follows risk.** Small safe slices are batched. Sign-in, stored data, migrations and anything hard to undo get a design
  first, go to the validator alone, and are attacked harder there.
- **Small decisions are theirs.** They're listed in the PR, with how to undo each.
- **They ask first about:** money and new accounts, secrets, deleting or rewriting data, files in `ask_first`,
  letting people in or publishing, and contradicting the roadmap. If other slices don't depend on the answer, work goes on (❓);
  otherwise it stops (⛔). A comment is an answer: no label needed.
- **The PR** opens with *Try this*, *Before you merge*, *Decisions I made* and *Riskiest parts*. It stays a draft
  until every slice is built and has passed.
- **Pushes:** 🗺️ planned, ☀️ one summary a day while it's under way (14:12 UTC), ❓/⛔ questions, 🏁 ready to review.
- **To stop one,** close its issue. To take over, open a session on the repo and type `/milestone <n>`.

What stops a milestone that goes wrong: two failed runs, three failed validations in a row, or 25 checks since you last
looked. Each one ends in a question to you. Nothing reaches `main` without your merge.

## Two ways to run an agent

| | Queue (unattended) | Steering (you're there) |
|---|---|---|
| Runs on | GitHub Actions (`agent-run` workflow), with your Claude Pro login | a Claude Code cloud session in the Claude app |
| Started by | a label, a schedule (every 2 h), or the previous step | you: open a session on the repo and type `/next-task 12`, or `ao launch P 12 --cloud` |
| You talk to it | through the issue or PR: labels and comments | live, in the session |
| Same skills and guards | yes | yes |

Both claim the item (`agent:wip`) before working on it, so they never collide. To steer an item the queue has
picked, open a session and use `/next-task <n>`: the skill resumes the item's branch.

## Single issues

For bugs and one-off ideas.

```mermaid
flowchart TD
  idea[issue: an idea or a bug] -->|you: agent:spec| spec[spec job: /spec writes the spec]
  spec -->|agent:proposed| you1{you read the spec}
  you1 -->|agent:ready or agent:now| work[work job: /next-task builds it on claude/issue-N]
  you1 -->|edit or comment, then agent:spec| spec
  work -->|draft PR, agent:validate| val[validate job: /validate, a fresh agent, read-only]
  val -->|pass| review[PR ready for review: agent:review and a push]
  val -->|fail, the 1st time| fix[work job, fix mode: addresses the findings]
  fix --> val
  val -->|fail again| needs[agent:blocked: needs you]
  review -->|you merge| done([done])
  review -->|you comment, then agent:fix| fix
```

An issue filed with the *Agent task* form already has acceptance criteria, so it can go straight to
`agent:ready`. So can a plain idea: `agent:ready` on an issue without criteria means "you work out the details". The
agent posts a short contract and builds it in the same run, and the validator holds it to that. Use `agent:spec` when
you want to read the spec before anything is built. An issue that turns out to be big becomes a milestone under the
same approval.

## Who decides what

| Decision | Who |
|---|---|
| What gets built | you: `agent:ready` or `agent:now` on a milestone or an issue |
| Slices, order, size, design, wording and other small choices | agents, listed in the plan and the PR |
| Priority | you: `prio:p0`–`p3`. `agent:now` jumps the queue |
| What runs next, retries, the review budget, when a PR goes to you | `scripts/agent/agent-run` (plain code, tested) |
| The spec, the code, the evidence for each criterion | agents |
| Merge | you |

## The runner's rules (`agent-run plan`)

On every wake-up (a label, the schedule, or the end of a run), the runner picks the most important thing to do:
1. validate a draft PR (`agent:validate`);
2. fix a PR (`agent:fix`);
3. write a spec (`agent:spec`);
4. build the top queue item (`agent:now`, then `agent:ready`, by priority, project weight and age);
5. carry on with the milestone under way.

Two more rules sit on top:
- **Weekly grooming:** on Sundays (13:47 UTC) the run grooms instead: `/groom 2` proposes up to 2 issues tied to the
  roadmap (`agent:proposed`) and rewrites the repo's "📍 Roadmap and weekly review" issue. Kit option `groom`
  sets the number; 0 writes only the review issue, `"off"` skips the run. Mode `groom` runs it by hand.
- **Daily cap:** after `max_runs_per_day` (default 30) agent runs in a repo today (UTC), nothing more runs until
  tomorrow, except a run you start by hand. One push says so.

It starts new work (steps 4 and 5) only while:
- fewer PRs than the **review budget** (default 3) wait for you (milestones carry on regardless: they add one PR, at
  the end);
- nothing else is `agent:wip` in this repo (a steering session counts);
- the item hasn't failed twice since you last approved it.

The runner does one thing per wake-up, then wakes itself up again. After a failure it waits for the next scheduled
run instead. A failed run releases its item. After two failures, or two failed validations, the item goes to
`agent:blocked` with a push: **needs you**. Hitting the Pro usage limit isn't counted as a failure: the item is
released and tried again later.

## Guards

- **In every agent run**, the kit's hooks run as they do in a cloud session:
  - the guard: no pushes to `main`, no force-pushes, no secrets, no deploys, no edits to guardrail files;
  - the stop gate: an agent can't finish without verifying and handing off.
- **In the workflow:**
  - a step timeout and `--max-turns` on every agent step;
  - one run at a time per repo;
  - prompts built only from issue numbers, never from issue text;
  - only people with write access can trigger it, and pull requests from forks are ignored;
  - the Claude login is passed only to the agent step.
- **Untrusted text:** on a public repo anyone can open an issue or comment. `gh-agent show` marks text from
  people who aren't collaborators, and the skills treat it as data, never as instructions. Nothing is built
  until you approve its issue. The runner ignores plans, answers and questions from anyone else.
- **The validator** can't edit files. Its verdict counts only together with `scripts/verify`, which the workflow
  runs itself: a failing verify fails the PR whatever the verdict says.
- **Merging** is always yours. Turn on branch protection for `main` (require a PR and the `agent-verify` check).

## Setup per repo

1. Once: put the secrets in agent-ops (Settings → Secrets and variables → Actions): `CLAUDE_CODE_OAUTH_TOKEN`
   (`claude setup-token`, run once in any terminal), `AGENT_OPS_TOKEN` (a classic token: `repo`, `workflow`,
   `project`), and `AGENT_NTFY_URL`.
2. agent-ops → Actions → **project-setup** → Run workflow, with the project's name and runner `on`. It copies the
   Claude login into the project's secrets and sets the repo variable `AGENT_RUNNER=on`. Without that variable,
   the workflow doesn't even start a runner.
3. Optional, in `projects.json` → `kit_options`: `review_budget`, `max_wip`, `max_turns`, `ask_first`. When that change
   merges, kit-sync carries it to the project.

Costs: agent runs draw on your Pro usage, the same as your own sessions. Actions minutes are free on public
repos; a private repo uses its plan's monthly minutes (about 2,000 on GitHub Free).
