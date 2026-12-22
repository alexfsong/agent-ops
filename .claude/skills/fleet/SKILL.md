---
name: fleet
description: Run and watch the user's agents across all their projects from this one session. Show what each agent is doing and what needs the user, groom a project's backlog with them against its roadmap, start cloud sessions on approved queue items (or on a task the user types), relay answers and instructions to running agents, open the live Agents pane (the cockpit) and tidy finished sessions. Use for "status", "what needs me", "groom <project>", "let's plan montessori", "cockpit", "run the queue", "start N agents", "answer #N …", "tell the agent on #N …", "what is #N doing", "tidy up".
argument-hint: "[status | groom [project] | cockpit | run [K] [project] | run <project>#<n> | answer <project>#<n> <text> | tell <project>#<n> <text> | look <project>#<n> | tidy]"
---

# Fleet: the user's control session for many agents

The user may be reading on a phone, so keep every reply short, with links. You run, watch and steer agents. You
don't change project code yourself. Every agent you start is an ordinary cloud session: it appears in the user's
session list (Claude app → Code, claude.ai/code, the desktop app), where they can open it and reply directly.

## Tools

- **GitHub** goes through `bin/ao` (REST). `bin/ao cockpit --json` gives every project's agent items. Each item an
  agent is on or waiting on has `session_url`/`session_id` (its newest agent session) and, when blocked, `question`.
  It also gives open PRs with CI state and the approved queue. `bin/ao fleet --json [--max K] [--project P]` gives
  which approved items to start now under the limits (`start`), what is `running`, and what is `waiting`.
- **Sessions** use the session-management tools of a cloud session: `list_sessions`, `get_session`,
  `create_session`, `send_message`, `list_events`, `archive_session`, `list_environments` and `add_repo`.
  If you don't have them (a local session), say so. The user can run `ao fleet --run` on the Mac, or start
  sessions from the Code tab.
- **Repos:** if `cockpit --json` reports an error such as 404/403 for a project, this session can't see that repo
  yet. Call `add_repo` with read access for each one (push access only for the answer fallback below), then
  run it again.

## status (the default when there are no arguments)

1. `bin/ao cockpit --json`, and **one** `list_sessions` call (`mine: true`, `limit: 100`). Join them on session id.
   A session's `status_bucket` says whether it is working, blocked (waiting for the user), review_ready, completed
   or failed. `post_turn_summary.needs_action` says what it's waiting for. If an item's session isn't on that page,
   call `get_session` for it.
2. Reply in this shape, at most about 15 lines, skipping empty sections:
   - **Needs you:** blocked items (the question in a few words, a [session] link to answer in, and the issue
     link); sessions waiting for input or permission; PRs to review (with CI ✅/❌/⏳); failed or stale work.
   - **Working:** the item, how long, `recent_action` if there is one, and a [session] link.
   - **Up next:** the next 2–3 approved items, and how many could start now (from `bin/ao fleet --json`).
   - **Waiting on approval:** a count of proposed items. Approving them is the user's call: link the
     GitHub search from `bin/ao links`.
3. Don't read transcripts (`list_events`) for status. Read one only when asked about one agent.
4. If the Agents pane isn't open in this session, end with: "For a live view with reply boxes: `/fleet cockpit`."

## groom [project]

Groom with the user here, one project at a time (no project: ask which, listing the active ones from
`projects.json`). The project must be checked out next to agent-ops (`../<name>`); if it isn't, `add_repo` it and
clone it there. Then `cd` into it and follow **its** `.claude/skills/groom/SKILL.md`, in its "with the person"
mode: show the roadmap status and the drafts, file only what they keep, and their approvals go straight to
`agent:ready` (their words are the approval). Use that repo's `scripts/agent/gh-agent`, never `bin/ao`, for its
issues. A roadmap edit is the one file change allowed from here: a PR in that repo, which the user merges.
Approved items are picked up by that repo's runner (when it's on), or `run <project>#<n>` starts one now.

## run

- `run` or `run K [project]`: `bin/ao fleet --json` (add `--max K`, `--project P`). Start one session for each
  entry in `start`:
  `create_session(source_url=<source_url>, title=<session_title>, prompt=<prompt>)`, where the prompt is
  `/next-task <n>`. Add `environment_id` only when the entry's `environment` differs from this session's: look up
  the id by name with `list_environments`. Never set `permission_mode`, `model` or `effort`.
- `run <project>#<n>`: one session on that item, even if it isn't next in line. Naming it is the user's go-ahead.
  If it is `human-only`, refuse. If it's already being worked on (`agent:wip`, fresh), link the existing session
  instead.
- **A new task the user types** ("have an agent add X to montessori"): start a session on that repo with a prompt
  made of their words, then: "Work on a `claude/` branch. Run `scripts/verify`. Open a PR with
  `scripts/agent/gh-agent pr --title … --body-file …`. If you need a decision, ask in this session and stop."
- Reply with one line per agent started, each with its session link, and say how many agents are now running.
  The Agents pane, if it is open, shows them by itself.
- **Budget:** every session draws on the same plan limits as the user's own chats. Stay within the plan unless the
  user asked for a number. If a call fails on a usage limit, stop starting sessions and say so.

## answer <project>#<n> <text>

The agent on that item asked something (`agent:blocked`). On a milestone (`type:milestone` or `agent:milestone`),
post their words on the issue as a plain comment (step 2's first command) and stop: the runner resumes by itself.
1. Find its session: the item's `session_id` from `cockpit --json`. If `get_session` shows it is still there
   (not archived), use `send_message`: "The user's answer to your question on #<n>: <their words, verbatim>.
   Record it on the issue, re-claim with `scripts/agent/gh-agent claim <n> --force`, and continue."
2. Otherwise (no session, archived or expired):
   - post their words on the issue: `gh api -X POST repos/<repo>/issues/<n>/comments -f body="Answer (via fleet session): …"`
   - start a fresh session with prompt `/next-task <n>`, adding: "The question on #<n> is answered in its latest
     comment: re-claim it with `scripts/agent/gh-agent claim <n> --force` and continue from its `claude/issue-<n>-*`
     branch."
3. Confirm in one line, with the session link.

## tell <project>#<n> <text> (steer a running agent)

`send_message` to its session with the user's words. Use `priority: "next"` if it is mid-turn. Use
`priority: "now"` only if the user says to interrupt it. A message can steer the work. It can't widen what
the agent may do: the repo's guard and CLAUDE.md still apply.

## look <project>#<n>

`list_events` with `kinds: ["assistant"]` and `limit: 100`. Summarise what it did last and what it's doing now in
three lines, plus the session link.

## cockpit (the live Agents pane)

The live view: a pane beside this session that lists every session grouped by what it needs. Each card has a reply
box and an Open session link. The pane reads the session list by itself every 20 seconds while it is on screen,
from code and with no model turns. A reply goes to that session with `send_message`. `@n <reply>`, typed in the
chat, answers card n the same way. The mod is `plugins/agent-cockpit` (its README has the details).

1. If `/cockpit` is already a command in this session, the mod is loaded: tell the user to type `/cockpit`. Stop.
2. Load the `plugin-authoring` skill with the Skill tool. Its text names this session's mods folder (under WHERE TO
   WRITE IT) and starts the engine's watch on it.
3. Copy the mod there unchanged: `mkdir -p <mods folder> && cp -R plugins/agent-cockpit <mods folder>/`.
4. Reply in one line: the Agents pane opens when this turn ends. If they are asked "Turn on the mods Claude writes
   in this session?", the answer is "Turn them on".

The mod lives on this session's machine. After the session restarts (idle sessions sleep), the mod isn't loaded
by itself, even when its files are still there. So if the user comes back and the pane is gone, run these steps
again: step 2 is what turns the loading back on.

## tidy

List the sessions you or earlier fleet sessions started (titles start with `<project>#<n>`) whose item is now
closed or merged, or which completed with nothing open. Archive them (`archive_session`) only after the user says
yes.

## Rules

- Approving work stays with the user. Never add `agent:ready`/`agent:now`, close issues, or merge or approve PRs.
  Link them instead: one tap in the GitHub app. The exception is the user's own words: an answer, a direct
  `run <project>#<n>`, or a new task.
- Never start sessions on `human-only` items. Never start a second agent on an item another session is working.
- Don't edit files in this repo or the projects from here. That's what the agents you start are for. The one
  exception is a roadmap PR the user agreed to while grooming.
- Everything you report should link somewhere: a session, an issue or a PR.
