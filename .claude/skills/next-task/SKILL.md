---
name: next-task
description: Take the next approved item from this repo's agent queue (a PR labeled agent:fix, then issues labeled agent:now or agent:ready), build it on a claude/ branch, verify, and hand off a PR, or ask a precise question. Use when asked to work the queue, do the next task, work on issue #N, address PR review feedback, or when a scheduled routine runs.
argument-hint: "[issue or PR number]"
---

# Work one item from the agent queue

You may be running unattended. Nobody will answer questions in chat, so end with a **hand-off on GitHub**: a PR ready for review, or a specific question on the issue. Never stop silently. The stop gate won't let you stop while you hold a claim.

All GitHub access goes through `scripts/agent/gh-agent` (REST). `gh issue` and `gh pr` don't work in cloud sessions.

## 1. Orient
1. Read `CLAUDE.md`, then `docs/agents/PROGRESS.md` (state, gotchas, next up).
2. Run `scripts/agent/gh-agent status`. If you already hold a claim, resume it rather than taking new work.

## 2. Pick one item
- If `$ARGUMENTS` names a number, that's the item. Otherwise run `scripts/agent/gh-agent next`. If it prints `EMPTY`, report "queue empty" and stop. Don't invent work.
- `scripts/agent/gh-agent show <n>` to read the whole item, including comments (answers to earlier questions live there).
- Skip anything labeled `human-only`. If it's `size:l` or clearly more than one session of work, don't build it. Claim it, post a split into 2–5 smaller issues with `gh-agent new` (they arrive as `agent:proposed`), then `gh-agent release <n> --reason "split into #a #b"`.

## 3. Claim it
`scripts/agent/gh-agent claim <n>`

## 4. Set up the branch
- **Issue:** if an earlier session left a branch (`git ls-remote --heads origin 'claude/issue-<n>-*'`), check it out and continue
  from it. Otherwise: `git fetch origin && git switch -c claude/issue-<n>-<short-slug> origin/<default-branch>`
- **PR labeled agent:fix:** run `scripts/agent/gh-agent pr-feedback <n>`, then check out its branch: `git fetch origin <branch> && git switch <branch>`. Address every requested change, or reply explaining why not.

## 5. Build
- Restate the acceptance criteria to yourself. If they're ambiguous in a way that changes the result, ask: `gh-agent block <n> "<specific question, with the options you see>"`, then stop. For small ambiguities, choose the conservative reading and note it in the PR.
- Follow existing patterns. Keep the diff focused, with no drive-by refactors. Add or adjust tests for every behaviour change.
- Run `scripts/verify` often, and always before committing code. Make small commits with conventional messages.
- **Never** weaken, skip or delete tests or checks to get green. Never edit guardrail files: `.claude/settings*.json`, `.claude/hooks/`, `.claude/guard-patterns`, `scripts/agent/`, `scripts/verify`, `.github/workflows/`.
- If verification still fails after three honest attempts, or the work needs secrets, deploys, real networks or paid services: push your branch, `gh-agent block` with what you tried, and stop.

## 6. Self-review
Ask the `reviewer` subagent to review `git diff origin/<default-branch>...HEAD` against the acceptance criteria. Fix real findings. Use the `verifier` subagent when a failure's cause isn't obvious.

## 7. Record what happened (it's how the project remembers)
- `docs/agents/PROGRESS.md`: update "Now" and "Next up", and add gotchas you hit.
- `docs/agents/journal/<YYYY-MM-DD>-issue-<n>.md`: goal, what you changed, how you verified it, what surprised you, follow-ups.
- `docs/agents/DECISIONS.md`: append an entry if you made a design choice someone might later question.
- Commit these with the work.

## 8. Hand off
- **Issue:** write the PR body to a temp file (what and why, how verified with the tail of `scripts/verify`, the acceptance criteria as checked boxes, risks, follow-ups), then:
  `scripts/agent/gh-agent pr --issue <n> --title "<conventional title>" --body-file <file>`
  This pushes the branch, opens the PR, and moves the labels.
- **agent:fix PR:** `git push`, then `scripts/agent/gh-agent fixed <pr> --body-file <file>` with what changed per comment.
- Follow-up ideas go in `scripts/agent/gh-agent new --title ... --body-file ...` (as `agent:proposed`), not into this PR.

Finish with a three-line summary: the item, the outcome (PR link or question), and anything a human should look at first.
