# Roadmap

Humans own this file; agents propose changes in PRs. `/groom` turns roadmap items into issues.

## Goals
- Agents work around the clock on every active project, paced to what the Claude Pro plan allows.
- I delegate by approving milestones. Agents choose the slices and the effort, ask only when it matters, and hand me
  one finished PR per milestone, already checked by an independent validator. GitHub is the board, ntfy pushes reach me, and the Claude app is where I
  steer a session when I want to.
- Adding a project takes one command (`ao bootstrap`) and stays in sync (`ao sync`).

## Done
- [x] Kit 1.0–1.2: hooks, guard, queue protocol, skills, CI, memory files, `agent-events` pushes
- [x] Control plane: `ao` CLI, `/fleet`, routines, weekly report, the Agents pane (desktop only)
- [x] Retired: Grafana/OTel stack, Docker runner, `ao loop`, the snapshot sessions dashboard (see DECISIONS)
- [ ] Spec-driven agents on GitHub Actions, with an independent validator (the build plan below)

## Build plan: spec-driven agents on GitHub Actions (2026-12-09)

The design is in [docs/WORKFLOW.md](../WORKFLOW.md). Queue work runs on GitHub Actions; you steer in Claude
cloud sessions when you want to. No routines.

**Phase 1: the loop, in agent-ops first.** Labels `agent:spec` and `agent:validate`; skills `/spec` and `/validate`;
`gh-agent spec`; the `agent-run` script (plan, hand-off) and workflow; `ao secrets --claude`; the review packet in
the PR template. *Done when:* one real agent-ops issue goes spec → approval → PR → validator → merge on Actions,
and we've confirmed what the workflow assumes (see "First run checks" in PROGRESS).

**Phase 2: roll out.** `ao sync` to dst-syndicate, news-aggregator and montessori, one at a time, each with its
token and `AGENT_RUNNER=on`. The worker routines and the routine dispatch in `agent-events` are retired (kit 1.3.2).
*Done when:* each project has had one item merged through the loop.

**Phase 3: planning.** `/plan-week`, run weekly on Actions: for each project it reads the ROADMAP, the milestones
and last week's PRs, and proposes the next specs within your weekly review budget, weighted by project.
GitHub milestones mirror the ROADMAP goals. *Done when:* a week's planning takes 20 minutes on the phone.

**Phase 4: knowing how it's going.** A weekly report and a pinned board issue, both from a scheduled Action with
no model involved. They show milestone progress, merged PRs, first-pass validation rate, rework, stuck items and
what's next. A morning push lists what's waiting on you. *Done when:* "how's montessori going?" is answered by one
issue.

**Phase 3b: milestones (kit 1.4.0, 2026-12-22).** Approve once, review once; see WORKFLOW. *Done when:* montessori's
web app (sign-in and saved conversations) has gone from one approval to one merged PR, and the owner says the number
of interruptions is right. Then dst-syndicate.

**Phase 5: tune.** After two weeks of real runs, adjust the spec format, sizes, review budget and schedule.

**Pacing for Pro.** One agent run at a time per repo. A wake-up every 2 hours, plus a chained wake-up after each
successful step. New work stops while the review budget is full. Hitting the usage limit releases the item for a
later retry.

## Ideas / someday
- A `stacks/` entry per new toolchain as projects need them (go, rust, swift).
- Sessions started by hand on the board (today it shows queue work only).
- A weekly digest push with the top items needing review.
