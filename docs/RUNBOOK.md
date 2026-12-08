# Runbook

## First-time setup

### 1. GitHub
1. Create an empty **private** repo `agent-ops` (no README), then push this checkout:
   `git remote set-url origin https://github.com/<you>/agent-ops.git && git push -u origin main`.
2. For each project, review and merge its `claude/agent-kit-*` branch. CI (`agent-verify`) should be green.
3. Recommended: protect each default branch (Settings → Branches): require a PR and the `agent-verify` check.
4. Install the Claude GitHub App on the agent repos (claude.ai/code asks the first time). Cloud sessions,
   routines and `--cloud` launches need it.

### 2. Mac (light: no Docker)
`ops/mac/setup.sh` is interactive and idempotent. It covers the tools, the gh login, `ao` on your PATH and the
project clones. It also sets up phone pushes: a private ntfy topic, saved in `~/.claude/settings.json` and as
each repo's `AGENT_NTFY_URL` Actions secret (`ao secrets`). Then run `ao doctor`: expect only ✅ and ➖.

Nothing in this mode runs in the background on the Mac. Agents run in the cloud, and GitHub's runners send
the pushes. `--with-docker` adds the Grafana dashboard, telemetry into it and the sandboxed runner. They need
about 2 GB of RAM while running: fine on a 16 GB Mac, tight on 8 GB, where a VPS (below) is the better home.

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
- **Telemetry from cloud sessions** (only if you run the collector on a VPS, below): the variables from
  `ao telemetry --target cloud --endpoint https://otel.<your-domain>`, plus a **network secret** for that host
  (header `Authorization`, prefix `Bearer`, value `OTLP_TOKEN`). Saving the secret also allows the host.

Pushes don't need anything here: they come from GitHub Actions, not from the cloud sessions.

### 5. Routines: schedules and one-tap dispatch
`ao routines` prints a sheet: one **worker** per project (schedule, environment, prompt), plus the **weekly
review**. Create each one at claude.ai/code/routines (or `/schedule` in Claude Code), in the environment
the sheet names. On Pro, stagger the workers across nights (`routines/README.md`, *Budget*).

**One-tap dispatch** (label `agent:now` in the GitHub app → an agent starts within a minute):
1. Edit the project's worker routine → **Trigger +** → **API**. Copy the URL and generate a token (it's shown once).
2. On the Mac: `ao secrets <project> --routine`, then paste both. They become that repo's Actions secrets.
3. The repo's `agent-events` workflow now fires the routine when an issue gets `agent:now` (or a PR `agent:fix`).
   It pushes "🚀 agent dispatched" with a button to the new session.

Don't use the routine's own GitHub *issue* trigger for this. Issue triggers can't filter by label, so every
label change, including the agent's own, would start a run.

## Running many agents

There are three ways to start several at once. All of them respect `fleet` in `projects.json`
(`max_parallel`, `per_project`):
- **From anywhere:** open a session on agent-ops (Claude app → Code → agent-ops) and type `/fleet`. It reports
  what every agent is doing and what needs you. `/fleet run` (or `run 3`, `run montessori`) starts sessions on
  the approved queue. `/fleet answer dst-syndicate#12 use 10M` relays your answer, and `/fleet tell …` steers
  a running agent. You can also hand it a fresh task: "have an agent add X to montessori".
- **From the Mac:** `ao fleet` shows the plan and `ao fleet --run` starts them (`claude --cloud`, one per item).
- **From the GitHub app:** label several issues `agent:now` (needs one-tap dispatch).

Every agent is a separate cloud session drawing on the same plan limits as your own use. On Pro, 2 at a
time is a sensible ceiling. Each one shows up in the Claude app, where you can open it and reply directly.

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

## The Agent sessions dashboard

A private Claude artifact: `dashboard.url` in `projects.json`, and `ao links` prints it. It shows every session of
yours from the past week. For each one you get what it's doing and its latest progress, plus what it needs from you
(its question, word for word). You also get its project, its issue, PR and CI when it's on queue work, and a button
that opens it. Tiles at the top count what needs you, what's working, what's ready for review and what's done. Pick
a project to narrow it.

It's a snapshot, not live: only a Claude session can read your session list. For the live view, use the Agents
pane above. A session on agent-ops takes a new snapshot with `/fleet refresh`. For a schedule, `ao routines` lists
an optional *dashboard refresh* routine: every 4 hours by day, and each run is one short session on your plan. The
page warns when its snapshot is over 6 hours old.

The snapshot file holds session titles, summaries, questions, repo and branch names, models and costs. Anyone who
can open the dashboard can read all of it. It stays private to you unless you share it.

## Daily and weekly

- **When a push arrives:**
  - ⛔ *needs your answer*: tap **Session** and reply there. The agent records your answer on the issue and
    carries on. Or answer on the issue and label it `agent:ready`.
  - 👀 *PR ready*: review in the GitHub app. Merge it, or label it `agent:fix` with review comments.
  - ❌ *CI failing*: open the session and say "fix CI", or label the PR `agent:fix`.
- **Morning:** the Agents pane (`/fleet cockpit`), `/fleet` (phone) or `ao cockpit` (Mac) for the whole picture, then
  `/fleet run` to put the day's approved items to work.
- **Feeding the queue:** keep a few `agent:ready` items per project. Use `ao new P "title" --ready`
  (`--now` jumps the queue; `--plan` asks for a plan first), or write the issue in the GitHub app and label it.
- **Weekly:** read the *Weekly agent review* issue (filed in agent-ops by the review routine). Triage
  `agent:proposed` items (label `agent:ready`, or close them), and skim each project's `PROGRESS.md`.
- **Usage:** claude.ai → Settings → Usage. On Pro the limits are shared with your interactive use. If agents
  starve your daytime work, run fewer at once (`fleet.max_parallel`) or cut the `ready` items.

## Adding a project

```bash
gh repo clone <you>/<repo> ~/code/<repo>        # next to agent-ops
ao bootstrap ~/code/<repo> --labels              # stack is auto-detected (--stack hardhat|node|python|generic)
cd ~/code/<repo> && scripts/verify               # make the seeded checks fit; edit scripts/verify if needed
# edit CLAUDE.md (project part), docs/agents/ROADMAP.md, .claude/guard-patterns (repo-specific "never" rules)
git switch -c claude/agent-kit && git add -A && git commit -m "Install agent kit" && git push -u origin HEAD
```
Then open and merge the PR, and run `ao secrets <repo-name>` for pushes. Optionally add `worker_schedule` to
its entry in `projects.json` and create the routine (`ao routines`). Add the repo to the weekly review
routine's repositories.

## Per-project kit options

Set `kit_options` on a project in `projects.json`, then run `ao sync <name>` and commit the result in that repo:
```json
{"name": "news-aggregator", "kit_options": {"allow_default_push": ["digests/**", "state/**"]}}
{"name": "montessori", "kit_options": {"session_start": "quiet"}}
```

## Changing the kit

Edit `kit/`, `stacks/` or `bin/ao` here, run `scripts/verify`, and bump `KIT_VERSION` if managed files
changed. Then roll it out: `ao sync --check` shows drift, and `ao sync` applies it. Each project then gets
a commit on a `claude/agent-kit-<version>` branch and a PR, like any other change.

## The Grafana dashboard (optional)

The dashboard adds history and token/cost charts from OpenTelemetry. The live picture is in the Claude app,
`/fleet` and the pushes. It needs Docker and about 1.5 GB of RAM.
- **Mac with RAM to spare:** `ops/mac/setup.sh --with-docker`, then `ao dashboard open`. Grafana's user is
  `admin`; the password is `GRAFANA_ADMIN_PASSWORD` in `ops/observability/.env`.
- **A small VPS** (the better choice for cloud telemetry, since cloud sessions can't reach your Mac). DNS for
  `grafana.<domain>` and `otel.<domain>`, then:
```bash
git clone https://github.com/<you>/agent-ops && cd agent-ops/ops/observability
cp .env.example .env   # set GRAFANA_*, GRAFANA_DOMAIN, OTLP_TOKEN (openssl rand -hex 32), GH_TOKEN, NTFY_URL
COMPOSE_PROFILES=public docker compose up -d     # Caddy: TLS for Grafana and authenticated OTLP on :443
python3 smoke_test.py --grafana-password <pw>
```
Then point the cloud environment at `https://otel.<domain>` (step 4), and the Mac too if you like:
`ao telemetry --target mac --endpoint https://otel.<domain> --token-env OTLP_TOKEN --apply`.
Stopped using a local dashboard? `ao telemetry --off --apply` stops new sessions from exporting to it.

## Troubleshooting

| Symptom | Fix |
|---|---|
| No pushes | `ao secrets --check` should show *phone pushes: on*. Then look at the repo's Actions tab: an `agent-events` run per label change, with its log. Test ntfy: `curl -d test <your topic URL>` |
| `agent:now` didn't start anything | `ao secrets --check` should show *one-tap dispatch: on*. A failed `agent-events` run (GitHub emails you) has the routine's error, usually an expired or regenerated token: run `ao secrets <project> --routine` again. |
| `/fleet` can't see a project | That session isn't attached to the repo: `/fleet` adds it with `add_repo`. Approve the prompt. |
| The Agents pane is gone | The session slept and restarted, and the mod doesn't load again by itself. Type `/fleet cockpit` again in that session. |
| The Agents pane says it can't read the session list | It retries every 20 seconds. If it doesn't recover, the session has no session tools (a session on your Mac): use one in the Claude app's Code tab. |
| An agent didn't act on a reply from the pane | It may need a permission or treat the request as beyond what a relayed message can authorize. Open its session and answer there. |
| Sessions dashboard is old or empty | `/fleet refresh` in a session on agent-ops (Claude app → Code). It needs the session and artifact tools, which a session on your Mac doesn't have. |
| `/fleet` has no session tools | It's running as a local session. Use `ao fleet --run`, or start `/fleet` from the Claude app's Code tab or claude.ai/code. |
| An item sits in `agent:wip` | The session died or hit the usage limit. After 24h it's stale and gets picked up again, resuming its `claude/issue-<n>-*` branch. To restart now: `scripts/agent/gh-agent release N` (in that repo). |
| The agent says the guard blocked it | Working as intended. If the rule is wrong for this repo, adjust `.claude/guard-patterns` yourself (agents can't). |
| `ao loop` stops: "plan usage limit reached" | Wait for the reset; the loop resumes from the queue next time. |
| Dashboard: agent panels empty | `ao dashboard logs`: the bridge needs GitHub access (`GH_TOKEN`, Keychain `AGENT_DASHBOARD_GH_TOKEN`, or your gh login). |
| Dashboard: no Claude Code usage | `ao doctor` should show telemetry on. Start a *new* session after `ao telemetry --apply`. Check `ao dashboard smoke`. |
| Runner fails at "firewall" | It needs `--cap-add=NET_ADMIN --cap-add=NET_RAW` (`ao loop --docker` adds them). Debug inside: `docker run --rm -it --cap-add=NET_ADMIN --cap-add=NET_RAW agent-runner --shell`. |
