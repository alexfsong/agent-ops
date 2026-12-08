# Roadmap

Humans own this file; agents propose changes in PRs. `/groom` turns roadmap items into issues.

## Goals
- Agents work on every active project unattended, and I can see at a glance what they did, what's blocked
  on me, and what it cost, from my phone or the dashboard.
- Adding a project takes one command (`ao bootstrap`) and stays in sync (`ao sync`).

## Milestones
- [x] Kit 1.0: hooks, guard, queue protocol, skills, CI, memory files
- [x] Control plane: `ao` CLI, cockpit, routines, weekly report
- [x] Observability: telemetry, dashboards, alerts, phone notifications, sandboxed runner
- [ ] All active projects on the kit, routines created, first week of unattended runs reviewed
- [ ] Tune from real data: queue order, stale thresholds, alert levels, routine frequency vs plan limits

## Ideas / someday
- A `stacks/` entry per new toolchain as projects need them (go, rust, swift).
- Per-project spend budgets in projects.json, enforced by `ao loop` and shown on the dashboard.
- A weekly digest notification with the top items needing review.
