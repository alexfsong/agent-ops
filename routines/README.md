# Routines

Scheduled cloud sessions that keep the agents working while you're away. Run `bin/ao routines` for a
setup sheet generated from `projects.json` (schedules, repositories, prompts).

| Routine | Repos | Trigger | What it does |
|---|---|---|---|
| `worker · <project>` | that one repo | schedule (`worker_schedule`), plus optionally an API trigger that the repo's `agent-events` workflow fires on `agent:now` / `agent:fix` | `/next-task`: one item: build, verify, PR, or ask |
| `weekly review` | agent-ops + every project | schedule (`review_schedule`) | grooms each repo (≤2 proposals each), posts a "Weekly agent review" issue |

## Creating one (about 2 minutes each)

1. Go to claude.ai/code/routines → **New routine**. In a local Claude Code session you can also type `/schedule`.
2. **Repository:** for a worker, the one project repo. Its `.claude/` hooks, skills and guard then load normally.
3. **Environment:** the one the sheet names: `Default` unless the project has its own (`environment` in `projects.json`).
4. **Prompt:** paste from the setup sheet.
5. **Triggers:**
   - Schedule: the cron from the sheet. Pick night-time hours in *your* timezone, so runs use quota while you sleep.
   - Optional **API** trigger, for "start it from my phone": copy its URL, generate a token, and run
     `ao secrets <project> --routine` on the Mac. The repo's `agent-events` workflow then fires the routine
     when you label an issue `agent:now` or a PR `agent:fix`, and the run takes that item.
   - Don't use a GitHub *issue* trigger: issue triggers can't filter by label, so every label change
     (including the agent's own `agent:wip`, `agent:review`…) would start a run.
6. Runs show under the routine's **History** and in your session list. The `agent-events` pushes tell you
   when a run claims an item, asks a question or opens a PR.

## Budget (Pro)

Every run draws on your plan's usage limits, the same pool as your interactive use.
- One item per run, and only approved items (`agent:ready`, `agent:now`, `agent:fix`). An empty queue costs almost nothing: the run reads the queue and stops.
- Routines are capped per account (about 100 scheduled runs and 100 API fires an hour). Your plan's usage limits bind long before that.
- Control spend by what you label: keep 1–2 `agent:ready` items per project at a time.
- Stagger worker schedules across nights (for example Mon/Thu for one project, Tue/Fri for another) rather than running every project every night.
- If a run hits the usage limit or dies, the item stays `agent:wip`. After 24h with no update it counts as stale,
  re-enters the queue after fresh work, and the next run resumes from its pushed `claude/issue-<n>-*` branch.
