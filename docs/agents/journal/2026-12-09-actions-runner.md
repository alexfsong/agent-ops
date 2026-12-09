# 2026-12-09 · Spec-driven agents on GitHub Actions, with an independent validator
- **Goal:** Make delegation reliable rather than watchable. Specs before code, an independent validator,
  decisions made in plain code. Queue work runs on GitHub Actions; steering happens in cloud sessions; no routines.
  Start with agent-ops.
- **Done:**
  - `docs/WORKFLOW.md` (the design), plus ROADMAP phases 1–5 and a DECISIONS entry.
  - Kit 1.3.0:
    - labels `agent:spec` (replaces `agent:needs-plan`, which is still honoured) and `agent:validate`;
    - `/spec` (replaces `/plan-issue`) and `/validate` (read-only);
    - `/next-task` builds to the spec and writes a review packet;
    - `gh-agent spec`, untrusted-author marking, and draft PRs under the runner;
    - the `agent-run` script and workflow;
    - the issue form and PR template.
  - `ao secrets --claude` and `--runner-off`; `ao new --spec`.
  - Synced into agent-ops.
- **Verified:** `scripts/verify` (63 tests, including 23 new in `tests/test_agent_run.py`); `actionlint` is clean on
  the workflows.
- **Surprises:**
  - Labels and pushes made with `GITHUB_TOKEN` don't start workflows, so the runner chains its steps with
    `workflow_dispatch`, which is the documented exception.
  - It sends its own pushes for the labels it sets.
  - The concurrency group keeps one pending run, and each run re-plans from GitHub's state, so a replaced pending
    run loses nothing.
- **Open questions:** The seven first run checks in PROGRESS: only a live run answers them.
- **Next:** Merge; the user sets the token; the first real item on agent-ops.
