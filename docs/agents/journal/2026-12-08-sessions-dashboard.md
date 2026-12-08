# 2026-12-08 · Agent sessions dashboard

**Goal.** The user asked for a dashboard of their agent sessions, without OpenTelemetry. At least it should show
session links and a quick summary of each task and its progress.

**What changed.**
- A private Claude artifact, *Agent sessions* (the Data type), registered under `dashboard` in `projects.json`. Its
  one dataset, `sessions`, is a JSON file. The page shows:
  - tiles: needs you, working, ready for review, done;
  - a project filter;
  - cards grouped by what they need. Each has the status, the question asked, the summary and latest progress,
    project, issue, PR and CI, and an Open/Answer button, plus origin, model, context used and cost at API prices;
  - a note when the snapshot is over 6 hours old.
- `ao board`: joins sessions (as `list_sessions`/`get_session` give them, raw or flattened) with `cockpit_data`. It
  links a session to an item by the item's trail, a `<project>#<n>` title or a `claude/issue-<n>` branch. It sorts
  sessions into needs-you / stopped / working / review / queued / done, adds work only GitHub knows of and the
  approved queue, and leaves the refreshing session out. It writes `{rows, meta}`, and the meta carries its own code.
- `/fleet refresh`. Also `/fleet` status refreshes when the snapshot is over an hour old, and `run` refreshes after
  starting agents. An optional *dashboard refresh* routine is in `ao routines`, and `ao links` prints the dashboard.

**Verified.**
- 12 tests for `ao board`.
- The first snapshot came from real data: 8 sessions, with GitHub read for all four repos.
- The stored page is byte-identical to the local file.
- The page script ran in headless Chromium against a stand-in for the dashboard API at 1200 and 400 px. There
  were no errors, the groups held the right cards, the project filter worked and nothing overflowed sideways.

**Not verified.**
- The dashboard's own check of the page: nobody had it open during the session.
- `/fleet refresh` run by the skill from a fresh session.
- Whether routine sessions get the artifact tools.

**Surprises.**
- Most sessions are hand-started (tutoring, research), so the board covers all sessions, not just queue agents.
- `status_detail` often repeats `needs_action`, so `ao board` drops the duplicate.
