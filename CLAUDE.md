# agent-ops

The control plane for agent work across all of my projects: the `ao` CLI, the per-repo agent kit it installs
and keeps in sync, the prompts for scheduled cloud routines, and the optional desktop cockpit mod. GitHub is
the board and ntfy pushes reach the phone; nothing runs on the Mac. Stdlib-only Python and bash; no build step.

## Commands
- Setup: `scripts/agent/setup` (nothing to install). Verify: `scripts/verify` (unit tests, shell syntax,
  kit drift, secret scan; a few seconds).
- One test file: `python3 -m unittest tests.test_ao`.
- Read-only `ao` commands are fine to run: `ao doctor`, `ao queue`, `ao cockpit`, `ao sync --check`, `ao routines`.

## Layout
- `bin/ao`: the CLI (one file). `projects.json`: the registered projects.
- `kit/managed/`: files `ao sync` overwrites in every project (hooks, gh-agent, skills, agents, protocol doc, CI).
  `kit/seed/`: written once. `kit/settings.base.json`: merged into each repo's `.claude/settings.json`.
  `kit/claude-block.md`: the managed CLAUDE.md block. Version: `KIT_VERSION` in `kit/managed/scripts/agent/agentkit.py`.
- `stacks/<stack>/`: setup, verify, settings and guard patterns per toolchain.
- `ops/mac/setup.sh`: one-time Mac setup. `plugins/agent-cockpit/`: the Agents pane mod (desktop app only).
- `routines/`: prompts for scheduled cloud sessions. `docs/`: architecture, runbook, security.

## Conventions
- Python 3.9+ stdlib only (the CLI runs on a stock Mac). Bash scripts must work on macOS bash 3.2.
- A change to the kit is a change to every project: keep it backwards compatible, add a test in `tests/`,
  and bump `KIT_VERSION` when managed files change. Projects pick it up with `ao sync`.
- Changing guard rules (`agentkit.py` check functions, `stacks/*/guard-patterns`) needs a human decision:
  ask with `scripts/agent/gh-agent block <n> "<question>"`.
- Never commit a `.env` file or any token.

<!-- agent-kit:start (managed by agent-ops: `ao sync` rewrites this block; edit outside it) -->
## Working in this repo (humans and agents)

**Memory.** Read before you start, and update before you finish:
- `docs/agents/PROGRESS.md`: state, next up, gotchas.
- `docs/agents/DECISIONS.md`: why things are the way they are.
- `docs/agents/journal/`: one entry per session.
- `docs/agents/ROADMAP.md`: goals.

**Work queue.** GitHub issues plus `agent:*` labels; the protocol is in `docs/agents/README.md`. Use `scripts/agent/gh-agent` for GitHub, because `gh issue` and `gh pr` don't work in cloud sessions. Skills: `/milestone`, `/next-task`, `/spec`, `/validate`, `/groom`, `/wrap-up`. Subagents: `verifier`, `reviewer`.

**Definition of done:**
1. `scripts/verify` passes.
2. Commits are on a `claude/<topic>` branch, and the branch is pushed.
3. The PR is opened with `scripts/agent/gh-agent pr --issue <n> ...`.
4. `PROGRESS.md` and a journal entry are updated.

**Decide small things yourself** and list them in the PR. Ask first only about: money or new accounts, secrets, deleting or rewriting data, `ask_first` files (`.claude/agent-kit.json`), letting people in or publishing, or contradicting the roadmap.

Need a person? Use `scripts/agent/gh-agent block <n> "<specific question>"`.

**Never:**
- push to the default branch, force-push, or merge PRs;
- read, print or commit secrets (`.env*`, keys, wallets, tokens, credential stores);
- deploy, publish, or touch real networks or paid services;
- weaken, skip or delete tests or checks to get green;
- edit guardrail files: `.claude/settings*.json`, `.claude/hooks/`, `.claude/guard-patterns`, `scripts/agent/`, `scripts/verify`, `.github/workflows/`.

A guard hook enforces most of this. If it blocks you, don't route around it: ask.
<!-- agent-kit:end -->
