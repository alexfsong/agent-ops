# 2026-12-08 · Agents pane (live cockpit)

**Goal.** "Dashboard was the wrong word." The user wanted a cockpit: answer agents from the summary, or open one,
without refreshing by hand.

**What changed.**
- `plugins/agent-cockpit`: a Claude Code mod. In a cloud session it opens an *Agents* pane that:
  - lists every session (not this one, not archived), grouped Needs you / Working / Ready for review / Stopped,
    with Done folded away. Needs-you and working sessions show for 14 days; done ones for 3 days, at most 8;
  - reads `list_sessions` with `$.mcp.call` every 20 s, but only while the pane is placed on a surface. It checks
    again when an app attaches and 5 s after a reply. None of this spends a model turn;
  - gives each card a reply box (`send_message`, with a line saying it is the user's reply from the cockpit) and an
    Open session link. A toast fires when a session starts needing you, and the status line shows the counts;
  - turns `@n …` typed by the person (composer, bridge or SDK origin only) into a reply to card n, and drops the
    prompt with a note. A peer session's message is never relayed;
  - keeps a closed pane closed in that session (`lasts: 'transcript'`) until `/cockpit`;
  - has a widget form for the desktop app's minimized pane.
- `/fleet cockpit` copies the mod into the session's mods folder. `/fleet` status now points to it instead of
  refreshing the snapshot dashboard, which spent a model session on each refresh. `run` no longer refreshes either.
- `tests/test_cockpit_mod.py`: manifest checks, plus `claude plugin validate` and `claude plugin test` when `claude`
  is installed.
- Docs: README, RUNBOOK (new section and troubleshooting rows), ARCHITECTURE §4, SECURITY, DECISIONS, PROGRESS.

**Verified.**
- `tsc` (strict) against the engine's types, and `claude plugin validate`, both clean.
- 8 engine tests (`claude plugin test`): grouping on all four surfaces, polling only while on screen, a reply
  through the box, `@n` from the person but not from a peer, a failed check keeping the last cards, the toast, and
  the widget. A mutant without the self filter or the origin check fails them.
- The real `list_sessions` answer is JSON wrapped in an untrusted-data notice, with a second text block. The parser
  reads from the first `{` to the last `}` of each block, and a test uses that exact shape.

**Not verified.**
- The pane in the real apps. It loads in this session when the turn ends, so the first real look is the user's.
- Whether the phone app draws `Input` (a surface draws one only if the app declared it). `@n` covers it if not.
- How long an idle cloud session runs before it sleeps. This one restarted within about 4 hours.
- Whether a plugin in a repo's `.claude/skills/<name>` would load by itself in every session on that repo, as the
  plugin reference says. Testing it needs a second Claude Code process inside this session's container, so it
  wasn't tried.

**Surprises.**
- After an idle restart, the repo and the mods folder were still there, but the mod didn't load until the
  plugin-authoring skill loaded again. `/fleet cockpit` covers that.
- A mod can call any connected MCP server from code, so the live view costs nothing per refresh.
- `atom()` needs literal `{ plugin, key }` objects: validate rejects a helper that builds them.
