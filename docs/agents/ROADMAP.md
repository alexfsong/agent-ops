# Roadmap

Humans own this file; agents propose changes in PRs. `/groom` turns roadmap items into issues.

## Goals
- Agents work around the clock on every active project, paced to what the Claude Pro plan allows.
- From the phone I can see what each agent is working on, answer it, unstick one that hangs, and set what
  comes next. GitHub is the board, ntfy pushes reach me, the Claude app is where I talk to a session.
- Adding a project takes one command (`ao bootstrap`) and stays in sync (`ao sync`).

## Done
- [x] Kit 1.0–1.2: hooks, guard, queue protocol, skills, CI, memory files, `agent-events` pushes and one-tap dispatch
- [x] Control plane: `ao` CLI, `/fleet`, routines, weekly report, the Agents pane (desktop only)
- [x] Retired: Grafana/OTel stack, Docker runner, `ao loop`, the snapshot sessions dashboard (see DECISIONS)

## Redesign: GitHub as the board (2026-12-09)

**Phase 0: running for real.** Merge the kit 1.2.0 branches. Create each project's worker routine and API trigger
(`ao routines`, then `ao secrets <p> --routine`). Re-run `ops/mac/setup.sh`. Run one real item end to end.

**Phase 1: the board and stuck detection.** A GitHub Actions cron in agent-ops (every 15 min, the default
`GITHUB_TOKEN` plus a read token for the project repos, no Claude tokens) rewrites one pinned *Agent board* issue:
working, needs you, review, up next, stuck, each line linking the issue, PR and session. Stuck rules, checked from
GitHub alone:
- *silent*: `agent:wip` with no push and no comment for 2 h;
- *gone*: the session ended without a PR or a question (claim comment, no hand-off, no activity for 30 min);
- *looping*: wip for more than 6 h, or 3 failed `agent-verify` runs on its branch.
A stuck item gets `agent:stuck` and one ntfy push.

**Phase 2: unstick by restarting.** Labels are commands: `agent:retry` releases the claim and fires the worker
routine again (resuming the `claude/issue-<n>` branch); `agent:park` releases it and takes it off the queue. The
board does one automatic retry per item, then marks it *needs you*.

**Phase 3: priority.** `prio:p1`/`p2`/`p3` set the order inside each project; `agent:now` jumps the queue.
`projects.json` holds the concurrency limit and per-project weights. The board shows the next five in pick order,
so changing a label on the phone visibly reorders the queue. The cron starts the next item through the routine
API trigger whenever fewer than `fleet.max_parallel` are running.

**Phase 4: supervisor (optional).** A routine twice a day reads the board, comments on stuck items with a guess
at why, grooms proposals, and writes a short digest push.

**Pacing for Pro.** At most 2 agents at once (`fleet.max_parallel`), 1 per project. Worker schedules are spread
across the day so 5-hour usage windows don't all hit at once. A session that hits the limit leaves its item
`agent:wip`; the stuck rules treat it as *gone* only after the window resets.

## Ideas / someday
- A `stacks/` entry per new toolchain as projects need them (go, rust, swift).
- Sessions started by hand on the board (today it shows queue work only).
- A weekly digest push with the top items needing review.
