# Routines

Scheduled cloud sessions that keep the agents working while you're away. Run `bin/ao routines` for a
setup sheet generated from `projects.json` (schedules, repositories, prompts).

| Routine | Repos | Trigger | What it does |
|---|---|---|---|
| `worker · <project>` | that one repo | schedule (`worker_schedule`), plus optionally GitHub: issue labeled `agent:now` / PR labeled `agent:fix` | `/next-task`: one item: build, verify, PR, or ask |
| `weekly review` | agent-ops + every project | schedule (`review_schedule`) | grooms each repo (≤2 proposals each), posts a "Weekly agent review" issue |

## Creating one (about 2 minutes each)

1. Go to claude.ai/code/routines → **New routine**. In a local Claude Code session you can also type `/schedule`.
2. **Repository:** for a worker, the one project repo. Its `.claude/` hooks, skills and guard then load normally.
3. **Environment:** the one the sheet names: `Default` unless the project has its own (`environment` in `projects.json`).
4. **Prompt:** paste from the setup sheet.
5. **Triggers:**
   - Schedule: the cron from the sheet. Pick night-time hours in *your* timezone, so runs use quota while you sleep.
   - Optional GitHub trigger, for "dispatch from my phone": Issues → labeled, with a label filter `agent:now`, and/or Pull requests → labeled with `agent:fix`. This needs the Claude GitHub App on the repo.
6. Turn on notifications for the routine, so the Claude app pings you when a run finishes.

## Budget (Pro)

Every run draws on your plan's usage limits, the same pool as your interactive use.
- One item per run, and only approved items (`agent:ready`, `agent:now`, `agent:fix`). An empty queue costs almost nothing: the run reads the queue and stops.
- Control spend by what you label: keep 1–2 `agent:ready` items per project at a time.
- Stagger worker schedules across nights (for example Mon/Thu for one project, Tue/Fri for another) rather than running every project every night.
- If a run hits the usage limit or dies, the item stays `agent:wip`. After 24h with no update it counts as stale,
  re-enters the queue after fresh work, and the next run resumes from its pushed `claude/issue-<n>-*` branch.
