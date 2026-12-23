# Roadmap

Humans own this file; agents propose changes in PRs. `/groom` turns roadmap items into issues.

## Goals
1. Agents work around the clock on every active project, paced to what the Claude Pro plan allows.
2. I delegate by approving milestones. Agents choose the slices and the effort, ask only when it matters, and hand me
   one finished PR per milestone, already checked by an independent validator. GitHub is the board, ntfy pushes reach me, and the Claude app is where I
   steer a session when I want to.
3. Adding a project takes one command (`ao bootstrap`) and stays in sync (`ao sync`).

## Done
- [x] Kit 1.0–1.2: hooks, guard, queue protocol, skills, CI, memory files, `agent-events` pushes
- [x] Control plane: `ao` CLI, `/fleet`, routines, weekly report, the Agents pane (desktop only)
- [x] Retired: Grafana/OTel stack, Docker runner, `ao loop`, the snapshot sessions dashboard (see DECISIONS)
- [x] Spec-driven agents on GitHub Actions, with an independent validator (`docs/WORKFLOW.md`)
- [x] Milestones: approve once, review once (kit 1.4). Montessori's web app and dst-syndicate's voting page went from
  one approval to one checked PR each

## Milestones

In order.

- [ ] **lebouef-list joins** (goals 1, 3). The TickTick connector's code is on GitHub with the kit, a roadmap and
  tests that use a stand-in for TickTick. Agents never get the TickTick token or real tasks, and deploying stays with
  the owner. Done when one milestone there has gone from approval to a merged PR.
- [ ] **One place that says what's waiting on me** (goal 2). A morning push across all projects: what to approve, review
  or answer, and nothing when there's nothing (#13). Plus a short weekly report: what shipped, what's stuck, how often
  the first check passed. Done when "how's montessori going?" takes one look.
- [ ] **Plan the week in 20 minutes on the phone** (goals 1, 2). One weekly proposal across projects instead of one
  review per repo: the next milestone for each, within the review budget.
- [ ] **Tuned on evidence** (goal 1). After about ten milestones, adjust sizes, checks and pacing from what the runs
  show, including what a usage-limit stop looks like (#12).

**Pacing for Pro.** One agent run at a time per repo. New work stops while the review budget is full. Hitting the
usage limit releases the item for a later retry.

## Ideas / someday
- A `stacks/` entry per new toolchain as projects need them (go, rust, swift).
- Sessions started by hand on the board (today it shows queue work only).
