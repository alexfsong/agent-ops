# Runbook

## First-time setup

### 1. GitHub
1. Create an empty **private** repo `agent-ops` (no README), then push this checkout:
   `git remote set-url origin https://github.com/<you>/agent-ops.git && git push -u origin main`.
2. For each project, review and merge its `claude/agent-kit-*` branch. CI (`agent-verify`) should be green.
3. Recommended: protect each default branch (Settings → Branches): require a PR and the `agent-verify` check.
4. Install the Claude GitHub App on the agent repos (claude.ai/code asks the first time). Cloud sessions,
   routines and `--cloud` launches need it.

### 2. Mac
`ops/mac/setup.sh` is interactive and idempotent. It covers the tools, the gh login, `ao` on your PATH and the
project clones. It also sets up phone pushes: a private ntfy topic, saved in `~/.claude/settings.json` and as
each repo's `AGENT_NTFY_URL` Actions secret (`ao secrets`). Then run `ao doctor`: expect only ✅ and ➖.

Nothing runs in the background on the Mac. Agents run in the cloud, and GitHub's runners send the pushes.
If you ran an earlier version with `--with-docker`, stop that stack (`docker compose -p agent-ops down -v`,
then quit or uninstall OrbStack) and re-run `setup.sh`: it offers to turn off the telemetry
export that pointed at it.

### 3. Phone
- **Claude app**: the Code tab lists every cloud session. Open one to watch it live, answer its question, or
  tell it something new.
- **GitHub app**: PRs to review, labels to approve work (`agent:ready`) or start it now (`agent:now`).
  `ao links` prints searches across all your repos (needs your answer, PRs to review, proposed, queue).
  Open them once on the phone and save them.
- **ntfy**: subscribe to the topic `setup.sh` printed. Pushes carry buttons: **Session** opens the agent's
  session in the Claude app, **GitHub** the issue or PR.

### 4. Cloud environments
Sessions run in a cloud environment (claude.ai/code → environment settings). **Default** works for most
repos: package registries are allowed, GitHub is always reachable, and each repo's SessionStart hook
installs its dependencies. A project that needs more (extra hosts, a setup script) uses its own environment:
set `"environment": "<name>"` on its entry in `projects.json`. `ao routines` and `/fleet` then use it.
Optional, on whichever environment you use:
- **Faster start** (an optional setup script, run once per new container):
  `for d in */; do if [ -x "$d/scripts/agent/setup" ]; then (cd "$d" && scripts/agent/setup) || true; fi; done`

Pushes don't need anything here: they come from GitHub Actions, not from the cloud sessions.

### 5. The queue runner, the board and kit sync (all on GitHub Actions)
Everything runs on GitHub's runners. Secrets live once, in agent-ops, and you set them from any browser: agent-ops →
Settings → Secrets and variables → Actions → New repository secret.
- `CLAUDE_CODE_OAUTH_TOKEN`: the runners' Claude login. `claude setup-token` prints it. Run that once in any
  terminal with Claude Code; it's the only step that needs a computer.
- `AGENT_OPS_TOKEN`: a classic GitHub token with the `repo`, `workflow` and `project` scopes
  (github.com/settings/tokens/new). Give it an expiry. The `agent-board`, `kit-sync` and `project-setup` workflows
  use it.
- `AGENT_NTFY_URL`, and `AGENT_NTFY_TOKEN` if your topic has one: your ntfy topic, for phone pushes.

Then, for each project: agent-ops → Actions → **project-setup** → Run workflow, with the project's name and runner
`on`. It copies the secrets into the project, creates the labels and sets `AGENT_RUNNER=on`. Use runner `off` to
pause it. After rotating a token in agent-ops, run it once for `all`. Also:
- Install the Claude GitHub App on the repo if it isn't installed yet (step 1.4). The runner signs in as that app,
  so its pushes and PRs trigger CI like yours do.
- Turn on branch protection for `main`: require a PR and the `agent-verify` check.

On a Mac with `ao`, `ao secrets <project> --claude` and `--runner-off` do the same as project-setup.

To see a run, open the repo's Actions tab → *agent-run*. Each run does one thing: write a spec, build an item, fix a
PR or validate one. Its summary line says what it picked, and why.

## Running many agents

- **Unattended:** the queue runner takes approved items one at a time per repo, around the clock. It stops starting
  new work while the review budget (3 PRs waiting for you) is full. That paces it to your review time and your Pro
  usage.
- **Steering:** open a session on the repo in the Claude app (or `ao launch <project> <n> --cloud`) and type
  `/next-task <n>`. It claims the item, so the runner leaves it alone, and you can talk to it as it works.
- **Several at once by hand:** `/fleet run` in a session on agent-ops, or `ao fleet --run` on the Mac, starts cloud
  sessions on the approved queue (limits: `fleet` in `projects.json`).

Every agent, on Actions or in a session, draws on the same Pro usage as your own work.

## The Agents pane (live cockpit)

Open a session on agent-ops in the Claude app (Code tab), the desktop app or claude.ai/code, and type
`/fleet cockpit`. When that turn ends, the *Agents* pane opens beside the chat. It lists your sessions grouped by
what they need: **Needs you** (with each question word for word), **Working** (with what each is doing now),
**Ready for review**, **Stopped**, and **Done** folded away. Each card has a reply box and an **Open session** link.

- **It stays current by itself.** While the pane is on screen it reads your session list every 20 seconds, from
  code. That spends no model turns and no plan usage. It stops checking while nobody has the session open. A toast
  says when a session starts needing you.
- **Answering:** type in a card's box and press Enter. Or type `@2 your answer` in the chat, where 2 is the number
  on the card. Either way it goes to that session as a message, also without a model turn. The card shows what you
  sent until the agent picks it up.
- **Limits:** an agent reads your reply as a message from the cockpit session. That's enough to answer its question
  or steer it. It's not enough to approve a permission prompt or to authorize something its rules hold back. For
  those, tap **Open session**. On a phone whose app doesn't show the reply boxes, use `@N` in the chat.
- **Keeping it:** the pane is a mod (`plugins/agent-cockpit`) that `/fleet cockpit` copies into that session's
  machine. A session sleeps after a while with no activity, and when it starts again the mod isn't loaded by itself.
  When you come back and the pane is gone, type `/fleet cockpit` again. While it's loaded, `/cockpit` reopens a
  closed pane.

## Daily and weekly

- **The usual loop:** approve a milestone (`agent:ready` on a `type:milestone` issue), get on with your day, and
  review one PR when 🏁 arrives. The ☀️ summary says how far it is. Comment on the milestone's issue at any time to
  change direction. The next run reads it.
- **Delegating something small:** file an issue and label it `agent:ready`. The agent works out the details, builds it
  and lists its decisions in the PR.
- **Reading the spec first:** label it `agent:spec` instead (or `ao new P "title" --spec`). An agent writes
  a spec and labels it `agent:proposed`, and you get a 📝 *needs your approval* push. Read it on your phone:
  - if it's right, label it `agent:ready` (or `agent:now` to go next);
  - if it's not, comment what's wrong and label it `agent:spec` again.
- **Priority:** `prio:p0`–`p3` on approved items, and `agent:now` for "next".
- **When a push arrives:**
  - 👀 *ready for review*: the validator has already checked the PR against the spec; its verdict is a comment on the
    PR. Merge it, or comment and label it `agent:fix`.
  - 🏁 *ready to review*: a whole milestone. Follow the PR's *Try this* and *Before you merge*, then merge, or
    comment and label the PR `agent:fix`.
  - ⛔ *needs you*: an agent asked a question, or the runner gave up. The issue says which and why. On a milestone, or
    its PR, just comment: work resumes by itself. Otherwise answer, then label `agent:ready` (or `agent:fix` on a PR).
  - ❓ *a question (work continues)*: answer when it suits you, in a comment.
  - 🗺️ *planned* and ☀️ *today*: nothing to do.
  - ❌ *CI failing*: label the PR `agent:fix`, or open a session on it.
  - 📝 *needs your approval*: a spec, or an issue an agent proposed. Label it `agent:ready` to build it, or comment
    and label it `agent:spec` to change it first. Close it if you don't want it.
  - 🗂️ *weekly review* (Sundays): tap it for the repo's "📍 Roadmap and weekly review" issue: where each roadmap goal
    stands, what shipped, what's stuck, and the week's proposals. Comment there to steer next week's review.
  - ⏸️ *daily cap reached*: the repo's agents stop until tomorrow (UTC). See "Limits" below.
- **Steering:** when you want to watch or change course mid-task, open a cloud session on the repo and run
  `/next-task <n>`. It claims the item (`agent:wip`), so the runner leaves it alone. `/validate <pr>` gives you an
  independent check of any PR. From a session on agent-ops, `/fleet run <project>#<n>` starts one for you.
- **Grooming with an agent:** in a session on agent-ops, `/fleet groom <project>` (or "let's groom montessori"); in
  a session on the project itself, `/groom`. It shows the roadmap and its draft proposals first and files only what
  you keep; what you approve in the chat goes straight to `agent:ready`, and a roadmap change becomes a PR.
- **Weekly:** the runner grooms each repo on Sundays (13:47 UTC): it proposes up to 2 issues (the next roadmap
  milestone as one of them, when none is under way) and
  rewrites the "📍 Roadmap and weekly review" issue. With an empty roadmap, its first proposal is a draft roadmap
  for you to edit and approve. Run it any time: Actions → agent-run → Run workflow, mode `groom`.
- **Usage:** claude.ai → Settings → Usage. If agents starve your daytime work, lower `max_runs_per_day` or the
  review budget, or turn the runner off (agent-ops → Actions → project-setup, runner `off`).

## Limits (what stops runaway work)

Every limit is plain code in `scripts/agent/agent-run`, and every one can be changed per project in
`kit_options`:
- **Nothing is built without you.** Agents only build issues you approved (`agent:ready`/`agent:now`); grooming and
  specs only propose. Merging is always yours.
- **Daily cap:** at most `max_runs_per_day` (default 30) agent runs per repo per UTC day. A single issue is 2 to 4 runs; a
  milestone is 2 or 3 per batch of slices. In practice your plan's usage limit is what paces them. You get one ⏸️ push when it's reached. A run you
  start by hand from the Actions tab still goes ahead.
- **Review budget:** no new single issues while `review_budget` (default 3) PRs wait for you.
- **One at a time:** `max_wip` (default 1) item per repo, and one runner per repo.
- **Retries:** two failed runs or two failed validations and the item goes to you (⛔). A milestone comes to you after
  two failed runs, three failed validations in a row, or 25 checks since you last looked.
- **Per run:** `--max-turns` per mode (`max_turns`) and a 75-minute step timeout.
- **Your plan's usage limit:** when it's hit, the item is paused, not failed, and tried again later.
- **Off switch:** project-setup with the runner `off`, or `"status": "paused"` for the whole project.

## Adding a project

```bash
gh repo clone <you>/<repo> ~/code/<repo>        # next to agent-ops
ao bootstrap ~/code/<repo> --labels              # stack is auto-detected (--stack hardhat|node|python|generic)
cd ~/code/<repo> && scripts/verify               # make the seeded checks fit; edit scripts/verify if needed
# edit CLAUDE.md (project part), docs/agents/ROADMAP.md, .claude/guard-patterns (repo-specific "never" rules)
git switch -c claude/agent-kit && git add -A && git commit -m "Install agent kit" && git push -u origin HEAD
```
Then open and merge the PR, run `ao secrets <repo-name>` for pushes, and `ao secrets <repo-name> --claude` to turn on
the queue runner. Add the repo to the weekly review routine's repositories.

## Pausing a project

Set `"status": "paused"` on its entry in `projects.json` and merge. Kit sync, the board and `project-setup all` then
skip it, and `ao` commands leave it out (`ao doctor` still lists it). Its runner keeps whatever `AGENT_RUNNER` it
had: run `project-setup` with the runner `off` first if it was on. The repo's own schedules are untouched. Set it
back to `"active"` (or delete the line) to resume; the next kit-sync run brings it up to date.

## Per-project kit options

Set `kit_options` on a project in `projects.json` and merge: kit-sync writes them into that repo. Examples:
```json
{"name": "news-aggregator", "kit_options": {"allow_default_push": ["digests/**", "state/**"]}}
{"name": "montessori", "kit_options": {"session_start": "quiet"}}
{"name": "dst-syndicate", "kit_options": {"max_runs_per_day": 20, "groom": 3, "review_budget": 2}}
```
Runner options: `ask_first` (paths agents ask about before changing, such as `["upstream"]`; the verdict also flags a PR that touches them), `max_runs_per_day` (30), `review_budget` (3), `max_wip` (1), `groom` (2 proposals a week; 0: the review issue only; `"off"`: no run),
`max_turns` (`{"work": 150, ...}`).

## Changing the kit

Edit `kit/`, `stacks/` or `bin/ao` here, run `scripts/verify`, and bump `KIT_VERSION` if managed files
changed. Rolling it out is automatic: when the PR merges, the `kit-sync` workflow opens a sync PR in every active project (agent-ops' own copies too) and merges each one once that repo's `verify` passes. A sync that fails stays open and sends a phone push. Opt a project out with `"kit_sync": "manual"` in `projects.json`. By hand, `ao sync --check` shows drift and `ao sync` applies it. Each project then gets
a commit on a `claude/agent-kit-<version>` branch and a PR, like any other change.

## Troubleshooting

| Symptom | Fix |
|---|---|
| No pushes | `ao secrets --check` should show *phone pushes: on*. Then look at the repo's Actions tab: an `agent-events` run per label change, with its log. Test ntfy: `curl -d test <your topic URL>` |
| `agent:now` didn't start anything | `ao secrets --check` should show *queue runner: on*. Open Actions → *agent-run*: the latest run's summary says what it picked and why (busy, review budget full). |
| The runner keeps failing on an item | After two failures it labels the item `agent:blocked` and pushes. The failure comments link each run's log. Fix the cause, then label it `agent:ready`. |
| The runner never pushes, opens PRs or labels | The Claude GitHub App isn't installed on the repo, or the token expired: run `claude setup-token` again, then `ao secrets <project> --claude`. |
| `/fleet` can't see a project | That session isn't attached to the repo: `/fleet` adds it with `add_repo`. Approve the prompt. |
| The Agents pane is gone | The session slept and restarted, and the mod doesn't load again by itself. Type `/fleet cockpit` again in that session. |
| The Agents pane says it can't read the session list | It retries every 20 seconds. If it doesn't recover, the session has no session tools (a session on your Mac): use one in the Claude app's Code tab. |
| An agent didn't act on a reply from the pane | It may need a permission or treat the request as beyond what a relayed message can authorize. Open its session and answer there. |
| `/fleet` has no session tools | It's running as a local session. Use `ao fleet --run`, or start `/fleet` from the Claude app's Code tab or claude.ai/code. |
| An item sits in `agent:wip` | The session died or hit the usage limit. After 24h it's stale and gets picked up again, resuming its `claude/issue-<n>-*` branch. To restart now: `scripts/agent/gh-agent release N` (in that repo). |
| The agent says the guard blocked it | Working as intended. If the rule is wrong for this repo, adjust `.claude/guard-patterns` yourself (agents can't). |
| An agent stopped on the plan's usage limit | Its item stays `agent:wip`; it's picked up again after the reset (or `gh-agent release N` to free it now). |
