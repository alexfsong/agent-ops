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
