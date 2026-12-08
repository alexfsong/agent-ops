---
name: wrap-up
description: End a work session cleanly. Verify, update PROGRESS.md and the journal, record decisions, commit and push, and leave a hand-off note so the next session (human or agent) can pick up where this one stopped. Use when finishing a session, switching tasks, or asked to save progress or write a handoff.
---

# Wrap up the session

1. Run `scripts/verify`. If it fails, fix it, or record the failure prominently in step 2.
2. Update `docs/agents/PROGRESS.md`:
   - **Now:** what state the work is in;
   - **Next up:** concrete next steps;
   - **Gotchas:** anything that cost you time.

   Keep it short: replace stale lines rather than appending forever.
3. Write `docs/agents/journal/<YYYY-MM-DD>-<slug>.md` with:
   - Goal
   - Done
   - Verified how
   - Surprises
   - Open questions
   - Next
4. Append design decisions to `docs/agents/DECISIONS.md` (date, decision, why, alternatives).
5. Commit on your `claude/` branch and push it. Never commit to or push the default branch.
6. If you hold a claim (`scripts/agent/gh-agent status`), hand it off with `gh-agent pr`, `block` or `release`.
7. Reply with a summary of five lines or fewer, including links.
