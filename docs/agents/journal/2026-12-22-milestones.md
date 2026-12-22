# 2026-12-22 · Milestones: approve once, review once

**Goal.** The owner was interrupted too often, by small slices and implementation details. They approved
milestone-level approval, tried first on montessori's web app.

**What changed (kit 1.4.0).**
- `agent-run`: mode `milestone`, checkpoints, resuming on a comment, the daily summary, higher cap, `ask_first`.
- `gh-agent`: `plan`, `checkpoint`, `ask`, `spec --approved`.
- Skills: new `/milestone`; `/validate` checks only what's new; `/groom` proposes milestones; `/next-task` writes its
  own contract and treats an oversized issue as a milestone.
- `agent-run.yml`: only labels added by people wake it, plus the owner's comment on a blocked milestone. Before, an
  agent's own label could wake a run that claude-code-action then refused.

**Design change from the proposal.** One long branch with one draft PR, instead of slice PRs that the runner merges
into a milestone branch. See DECISIONS.

**Verified.** Unit tests for each rule, `gh-agent` against a fake API and a real git remote, and actionlint. Nothing has run
live yet: the trial is montessori #14.
