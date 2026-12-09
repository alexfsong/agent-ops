# 2026-12-09: the runner's first run

- The runner's first live run wrote a spec for #4 ("Retire the worker routines") in 7 turns and 37s, on Sonnet 5.5.
  The spec was good: 9 testable criteria, each with a grep or test as evidence.
- One tool call was denied, but the log doesn't say which. `agent-run after` now writes the turns, the cost and each
  denied call to the log and the step summary.
- Gap: the guard blocks writes to any path containing `scripts/agent/` or `.github/workflows/`, and that includes
  `kit/managed/`. So in agent-ops, kit work can't go through the queue. The spec skill now flags that in the spec.
  Whether agents may edit `kit/managed/` in agent-ops is a guard-rule decision for the owner.
- Kit 1.3.1.
- The owner chose to let queue agents edit the kit in agent-ops. Added the `guard_exempt` kit option: agent-ops gets
  `kit/` and `stacks/`, and the live copies stay guarded. Writing the tests found an older hole, now fixed: a
  symlink could lead past the guard. The validator and the verdict comment now call out guard changes.
- The drift check in `scripts/verify` now lets drift pass, with a note, while a branch leaves the repo's own copies
  untouched. The owner approved this after the auto-mode classifier stopped the first attempt. I tested six cases
  in a scratch clone: synced, kit ahead, a hand-edited copy (fails), a synced copy, main after merge, and CI without
  `origin/main`. `agent-verify` now fetches depth 2, so CI has the base commit.
- Re-spec of #4: the spec agent saw that PR #5 wasn't merged yet and asked before writing a spec against code that
  doesn't exist. That was right. Its block footer was wrong, though: it said to send the issue back with
  `agent:ready`, which would have built the old spec. Block comments now say `agent:spec` for spec questions and
  `agent:fix` for PRs, and blocking takes `agent:spec` off so that adding it again starts a run.
