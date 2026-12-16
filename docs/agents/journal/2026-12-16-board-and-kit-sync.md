# 2026-12-16: the board and automatic kit sync

- Phase 2 done: kit 1.3.3 rollout PRs in dst-syndicate, news-aggregator and montessori. `verify` passed locally and in
  CI, and the owner merged them. The runners stay off until `ao secrets <p> --claude`.
- The owner asked for a GitHub Project with the active projects, and for kit updates to approve themselves.
- This session can't reach Projects: GraphQL is blocked for cloud sessions. On Actions it works, but user-owned
  Projects need a classic token (fine-grained tokens can't reach them), and so does writing to other repos'
  workflows. So there's one `AGENT_OPS_TOKEN` in agent-ops, read by two agent-ops-only workflows:
  - `agent-board`: every ~20 min, it mirrors open agent items into the "Agents" Project, with an "Agent" column. It
    archives items that closed, and leaves items you added by hand alone.
  - `kit-sync`: on a kit change merged to main, it opens sync PRs everywhere and merges each one after that repo's
    `verify` passes. It waits for `verify` by name, because faster checks like GitGuardian can finish before
    `verify` even appears.
- Their scripts live under `.github/workflows/lib/`, so the existing guard covers them.
- Kit 1.3.4: the skills now say kit-sync does the sync. Merging this PR is kit-sync's first live run.
- The owner wants it all in the cloud. Added `project-setup` (run from the Actions tab). It copies agent-ops' secrets
  into projects, creates the labels and sets `AGENT_RUNNER`. Rewrote the README quick start and RUNBOOK §5 cloud
  first. Only `claude setup-token` needs a terminal, once.

## After merge
- First live runs worked. kit-sync opened dst-syndicate#4, news-aggregator#4 and Montessori#4 (kit 1.3.4), merged
  each within about a minute of `verify` passing and deleted the branches; agent-ops was already in sync. The board
  created "Agents" (users/alexfsong/projects/2), empty for now since no item has an `agent:*` label.
- The owner wants to work only on dst-syndicate and montessori for now: news-aggregator is `"status": "paused"` in
  `projects.json`, so kit sync, the board and `project-setup all` skip it. Its digest routine is separate and keeps
  running. RUNBOOK gains "Pausing a project".
