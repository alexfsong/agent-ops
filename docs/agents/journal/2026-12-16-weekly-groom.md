# 2026-12-16 · Weekly grooming, a visible roadmap, a daily cap (kit 1.3.5)

**Asked:** a weekly grooming run; a push whenever something needs approval or refinement; the roadmap referenced
and shown in grooming (the owner doesn't know what's in it); a way to prevent runaway work.

**Done:**
- `agent-run`: a `groom` mode, run by a second cron line (`GROOM_SCHEDULE`, Sundays 13:47 UTC) or by hand
  (mode `groom`). Kit option `groom` (default 2 proposals; 0 is off). After the run: one 🗂️ push linking the review
  issue, and the agent's final message goes to the step summary.
- `/groom` now starts from the roadmap: every proposal's Context opens with `Roadmap: …`; an empty roadmap gets a
  "Write the roadmap" proposal holding a draft; the review goes into one "📍 Roadmap and weekly review" issue
  through the new `gh-agent review` (it finds the issue by `REVIEW_TAG`). Owner comments on that issue steer the
  next review.
- Pushes: `agent:proposed` (a spec, or a proposed issue) is now "📝 needs your approval" at normal priority with
  what to do. It was "💡 agent proposed an issue" at low priority, which phones mostly show silently.
- Daily cap: `max_runs_per_day` (12). The plan step counts today's runs of agent-run whose `Agent` step ran (Actions
  API) and plans `none` at the cap, except for a run a person dispatched. The run that reaches it sends one ⏸️ push.
- RUNBOOK "Limits" lists every guard against runaway work; README, WORKFLOW, routines/README, DECISIONS updated.

**State:** montessori's ROADMAP is the empty template; dst-syndicate's has goals and three milestones.
None of this has run on GitHub yet: the first manual `groom` run after kit-sync is the test.
