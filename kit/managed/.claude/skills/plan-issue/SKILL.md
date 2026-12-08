---
name: plan-issue
description: Write an implementation plan for a GitHub issue and post it as a comment so a human can approve it before anyone builds it. Use for issues labeled agent:needs-plan, or when asked to plan, scope, estimate or break down an issue. Doesn't change code.
argument-hint: "[issue number]"
---

# Plan an issue (no code changes)

1. Pick the issue. With `$ARGUMENTS` use that number. Otherwise take up to 3 issues labeled `agent:needs-plan`, found with `scripts/agent/gh-agent issues --label agent:needs-plan`.
2. Read the issue with `scripts/agent/gh-agent show <n>`, plus the code it touches, `docs/agents/DECISIONS.md` and `docs/agents/ROADMAP.md`.
3. Write the plan to a temp file, in this shape:
   - **Goal:** one sentence.
   - **Approach:** the design, and the alternatives you rejected with why.
   - **Changes:** files or modules, and what changes in each.
   - **Steps:** numbered, each one independently verifiable.
   - **Acceptance criteria:** checkboxes a reviewer can test.
   - **Verification:** tests to add, and commands to run.
   - **Risks and open questions.**
   - **Size:** s (under an hour), m (one session) or l (must split; list the sub-issues).
4. Post it with `scripts/agent/gh-agent comment <n> --body-file <file>`, then `scripts/agent/gh-agent label <n> +size:<s|m|l> -agent:needs-plan`.
   If an open question blocks a correct plan, use `gh-agent block <n> "..."` instead.
5. Don't add `agent:ready`. A human approves the plan by adding it.
