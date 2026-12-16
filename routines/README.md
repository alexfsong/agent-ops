# Routines

Scheduled cloud sessions that review the portfolio while you're away. Queue work does not run here: it runs on
the GitHub Actions runner (`docs/WORKFLOW.md`). Run `bin/ao routines` for a
setup sheet generated from `projects.json` (schedules, repositories, prompts).

| Routine | Repos | Trigger | What it does |
|---|---|---|---|
| `weekly review` | agent-ops + every project | schedule (`review_schedule`) | grooms each repo (≤2 proposals each), posts a "Weekly agent review" issue |

Optional since kit 1.3.5: each project's runner grooms itself every Sunday on GitHub Actions and keeps a
"📍 Roadmap and weekly review" issue (`docs/WORKFLOW.md`). This routine adds a cross-project issue on top.

## Creating one (about 2 minutes each)

1. Go to claude.ai/code/routines → **New routine**. In a local Claude Code session you can also type `/schedule`.
2. **Repositories:** the ones the sheet lists. Their `.claude/` hooks, skills and guard load normally.
3. **Environment:** the one the sheet names: `Default` unless the project has its own (`environment` in `projects.json`).
4. **Prompt:** paste from the setup sheet.
5. **Triggers:**
   - Schedule: the cron from the sheet. Pick night-time hours in *your* timezone, so runs use quota while you sleep.
6. Runs show under the routine's **History** and in your session list.

## Budget (Pro)

Every run draws on your plan's usage limits, the same pool as your interactive use. The weekly review is one run a
week and files at most two proposals per repo.
