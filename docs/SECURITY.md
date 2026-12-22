# Security

The worry with unattended agents is not mainly malice. It's an agent doing something irreversible in
good faith: pushing to `main`, leaking a key, running a deploy, or quietly weakening a test to get green.
Here is what stops each of those, and what doesn't.

## Layers

| Risk | Control | Where |
|---|---|---|
| Push to the default branch, force push, merging its own PR | guard hook blocks it; routines can push only to `claude/*`; add branch protection on `main` too | `agentkit.check_bash`, GitHub settings |
| A routine that must commit generated files to `main` | `allow_default_push` (per project, in `projects.json`): only files matching its globs, only fast-forward, never code | `agentkit._push_allowed_by_paths` |
| Reading or committing secrets | guard blocks reads of `.env*`, keys, wallets, credential stores and env dumps; `secret-scan` runs in verify and CI | `SECRET_PATH_RE`, `scripts/agent/secret-scan` |
| Deploys, real networks, paid services | guard blocks generic deploy commands, plus each repo's `.claude/guard-patterns` (dst-syndicate: any `--network` other than hardhat/localhost, `hardhat vars`, every `terao:*` task) | `.claude/guard-patterns` |
| Weakening the guardrails | in agent-ops, agents may edit the kit's source (`kit/`, `stacks/`) by PR. The validator blocks any loosening no criterion asks for, and the verdict comment lists each file that affects the guard. The guard blocks edits to `.claude/settings*.json`, hooks, guard patterns, `scripts/agent/`, `scripts/verify`, workflows; CI re-runs verify on every PR | `KIT_PATH_RE`, `is_guardrail` |
| "Done" without proof | the stop gate runs verify when code changed, and needs a PR or a question before it lets go | `stop_gate.py` |
| Secrets in the `agent-events` workflow (the ntfy topic) | It runs only on issue labels and on `agent-verify` results, never on a PR event, so no PR's copy of the workflow ever sees the secret. It checks out only the default branch's `scripts/agent`, and no event text reaches a shell. PR pushes come from `agent-run`'s hand-off step | `agent-events.yml`, `agent-events`, `agent-run` |
| Agents starting agents | `/fleet` starts sessions only when you ask in that conversation, and never approves work: `ao dispatch`/`new`/`secrets`/`fleet --run` are blocked for agents in agent-ops. A message relayed to an agent can answer or steer it, not widen what it may do | `.claude/skills/fleet`, `.claude/guard-patterns` |
| Unattended runs on your Mac | none: unattended work runs on GitHub's runners, limited to `claude/*` pushes | `ao launch` is interactive |
| The queue runner | Only labels from people with write access, the owner's comment on a blocked milestone, the schedule and its own dispatches start it, and forks are ignored. The agent step accepts one bot, `github-actions`: the runner's own dispatches, which only this repo's workflows can send (`allowed_bots`; never `*`). Prompts are built from issue numbers only, never from issue text. The Claude login reaches only the agent step. Plan and hand-off run the default branch's copy of `scripts/agent`. Each agent step has a timeout and `--max-turns` | `agent-run.yml`, `agent-run` |
| Prompt injection through issues and comments | `gh-agent show` and `pr-feedback` mark text from people who aren't collaborators, and the skills treat it as data. Nothing is built before a person labels its issue `agent:ready`. The runner checks who added a milestone's label, and ignores plans and answers from people who aren't collaborators | `gh-agent`, `agent-run`, `/spec`, `/next-task` |
| An agent changing its own contract | In a milestone, agents write and change the plan themselves. The validator checks each change against the outcome you approved, and a criterion dropped or softened without a good reason fails the check. Files in `ask_first` are named in every verdict. Agents work on one `claude/milestone-*` branch, and only you merge it | `/milestone`, `/validate`, `agent-run` |
| An agent grading its own work | A separate, read-only validator run checks each PR against its spec. A PR reaches you only if that check passes and `scripts/verify`, run by the workflow itself, passes too. The validator runs under the default branch's hooks and settings | `agent-run judge`, `/validate` |

Hooks are a safety net, not a sandbox. A determined process can find ways around pattern matching. Real
containment comes from branch protection, scoped tokens and the cloud sandbox. Turn on branch
protection for each project's default branch: require a PR and the `agent-verify` check.

## Tokens

| Token | Scope | Stored |
|---|---|---|
| Your `gh` login | your account | gh's keychain entry (Mac) |
| `AGENT_NTFY_URL` (your ntfy topic) | anyone who knows it can read and post to it | `~/.claude/settings.json` env, plus each repo's Actions secrets (`ao secrets`) |
| `AGENT_OPS_TOKEN` | a classic token (`repo`, `workflow`, `project`): write access to all your repos and their workflows, and your Projects | agent-ops' Actions secrets only, set in its settings. Only the `agent-board`, `kit-sync` and `project-setup` workflows read it: they run from `main` on schedule, push or dispatch, never on a PR, and their scripts sit under `.github/workflows/`, which agents can't edit. Give it an expiry |
| `CLAUDE_CODE_OAUTH_TOKEN` | your Claude subscription (`claude setup-token`); anyone with it can use your plan | each repo's Actions secrets (`ao secrets <project> --claude`); passed only to the agent step |

`ao` hands tokens to `gh secret set` on stdin, so they never appear on a
command line. Cloud environments: put tokens in **network secrets**, never in environment variables (those
are plain text).

## What leaves your machine

- **ntfy** (sent from GitHub's runners): issue and PR titles, an agent's question (up to 900 characters) and
  session links. On ntfy.sh, anyone who knows the topic name can read it. `setup.sh` generates a random 24-hex
  topic: keep it private, or self-host ntfy and set `AGENT_NTFY_TOKEN` too.
- **The Agents pane** sends nothing new outside Claude: it reads your session list and sends your replies, both
  through the session tools. It shows other sessions' titles and summaries but never hands them to a model. It
  relays only what you type, in a reply box or as `@n …` in the chat, and never a message another session sent.

## dst-syndicate specifics

TERAO's supply invariants are sacred. Agents never deploy, verify on an explorer, distribute, propose,
vote, execute, or read `hardhat vars`. Its guard patterns block all of these, and any `--network` other
than the in-process hardhat network. A change that could create or destroy TERAO, or add a privileged
role, is a `gh-agent block` question for a human.
