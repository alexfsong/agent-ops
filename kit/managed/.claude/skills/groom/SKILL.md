---
name: groom
description: Groom the backlog. Compare the roadmap with open issues, recent work and the code, then propose a few well-formed issues (agent:proposed) and flag stuck work. Use for backlog grooming, roadmap reviews, "what should we do next", or the weekly review routine. Doesn't change code.
argument-hint: "[max proposals, default 3]"
---

# Groom the backlog (no code changes)

1. Read `docs/agents/ROADMAP.md`, `PROGRESS.md`, `DECISIONS.md`, the five newest files in `docs/agents/journal/`, and `git log --since=21.days --oneline`.
2. Run `scripts/agent/gh-agent queue` and `scripts/agent/gh-agent issues --state open` to see what exists.
3. Look for:
   - roadmap items with no issue;
   - `TODO`, `FIXME` and `HACK` comments, found with `rg -n "TODO|FIXME|HACK"`;
   - untested code paths and missing docs;
   - stale `agent:wip` (no update in over 24h), `agent:blocked` items still waiting on a human, and PRs in `agent:review` for more than 3 days.
4. Propose at most `$ARGUMENTS` new issues, 3 if unset. Each must be:
   - small (size s or m);
   - self-contained: Goal, Context and pointers, Acceptance criteria (checkboxes), How to verify;
   - not a duplicate (search open and recently closed issues first).

   Create each with:
   `scripts/agent/gh-agent new --title "..." --body-file <file> --label type:<kind> --label prio:<p0-p3> --label size:<s|m>`
   They land as `agent:proposed`. Never add `agent:ready` yourself.
5. Print a short report:
   - shipped since the last review;
   - stuck items, and who needs to do what;
   - the proposals you created;
   - your top 3 recommendations for the human to mark `agent:ready` next, with one line of reasoning each.
