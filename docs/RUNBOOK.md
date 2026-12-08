# Runbook

## First-time setup

### 1. GitHub
1. Create an empty **private** repo `agent-ops` (no README), then push this checkout:
   `git remote set-url origin https://github.com/<you>/agent-ops.git && git push -u origin main`.
2. For each project, review and merge its `claude/agent-kit` PR. CI (`agent-verify`) should be green.
3. Recommended: protect each default branch (Settings → Branches): require a PR and the `agent-verify` check.
4. Install the Claude GitHub App on the agent repos (claude.ai/code asks the first time). Routines and
   GitHub-label triggers need it.

### 2. Mac
`ops/mac/setup.sh` (interactive and idempotent) covers tools, the gh login, `ao` on PATH, project clones,
ntfy, the dashboard, telemetry, and optionally the runner image and its Keychain tokens. Then run
`ao doctor` and expect only ✅ and ➖.

Phone: install **ntfy** (iOS/Android) and subscribe to the topic that `setup.sh` printed. Also turn on
notifications in the Claude app, to hear when routines finish.

### 3. Cloud environments
Routines run in a cloud environment (claude.ai/code → environment settings). **Default** works for most
repos: package registries are allowed, GitHub is always reachable, and each repo's SessionStart hook
installs its dependencies. A project that needs more (extra hosts, a setup script) uses its own
environment: set `"environment": "<name>"` on its entry in `projects.json`, and `ao routines` will show it.
Optional additions, on whichever environment a routine uses:
- **Phone pings from cloud sessions:** allowed host `ntfy.sh` and variable `AGENT_NTFY_URL=https://ntfy.sh/<your topic>`.
  You don't need this for status changes (blocked, PR ready, CI failing): the dashboard's bridge sends those.
- **Telemetry from cloud sessions** (needs the VPS collector below): the variables from
  `ao telemetry --target cloud --endpoint https://otel.<your-domain>`, plus a **network secret** for that host
  (header `Authorization`, prefix `Bearer`, value `OTLP_TOKEN`). Saving the secret also allows the host.
- **Faster start** (optional setup script, runs once per new container):
  `for d in */; do if [ -x "$d/scripts/agent/setup" ]; then (cd "$d" && scripts/agent/setup) || true; fi; done`

### 4. Routines
`ao routines` prints a sheet: one **worker** per project (its schedule, an optional GitHub trigger on
`agent:now` / `agent:fix`, and the prompt), plus the **weekly review**. Create each one at
claude.ai/code/routines (or `/schedule` in Claude Code), in the environment the sheet names. On Pro,
stagger the workers across nights (see `routines/README.md`, *Budget*).

## Daily and weekly

- **Morning:** `ao cockpit`, or the phone. Answer `blocked` items with a comment and `ao dispatch P N`.
  Review PRs: merge them, or label `agent:fix` with review comments.
- **Feeding the queue:** keep 1–2 `agent:ready` items per project. Use `ao new P "title" --ready` (`--now`
  jumps the queue; `--plan` asks for a plan first). Large items: `--plan` → the agent posts a plan and blocks → you approve.
- **Weekly:** read the *Weekly agent review* issue (filed in agent-ops by the review routine). Triage
  `agent:proposed` items (label `agent:ready`, or close them) and skim each project's `PROGRESS.md`.
- **Usage:** the *Claude Code usage* dashboard shows tokens, API-equivalent value, sessions by host and by
  project. On Pro, the limits are shared with your interactive use. If routines starve your daytime work,
  cut the number of `ready` items rather than the schedules.

## Adding a project

```bash
gh repo clone <you>/<repo> ~/code/<repo>        # next to agent-ops
ao bootstrap ~/code/<repo> --labels              # stack is auto-detected (--stack hardhat|node|python|generic)
cd ~/code/<repo> && scripts/verify               # make the seeded checks fit; edit scripts/verify if needed
# edit CLAUDE.md (project part), docs/agents/ROADMAP.md, .claude/guard-patterns (repo-specific "never" rules)
git switch -c claude/agent-kit && git add -A && git commit -m "Install agent kit" && git push -u origin HEAD
```
Then open and merge the PR, add `worker_schedule` to its entry in `projects.json`, and create the routine
(`ao routines`). Add the repo to the weekly review routine's repositories.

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

## A VPS for cloud telemetry (optional)

Cloud sessions can't reach your Mac, so their telemetry needs a public collector. On a small VPS with DNS
for `grafana.<domain>` and `otel.<domain>`:
```bash
git clone https://github.com/<you>/agent-ops && cd agent-ops/ops/observability
cp .env.example .env   # set GRAFANA_*, GRAFANA_DOMAIN, OTLP_TOKEN (openssl rand -hex 32), GH_TOKEN, NTFY_URL
COMPOSE_PROFILES=public docker compose up -d     # Caddy: TLS for Grafana and authenticated OTLP on :443
python3 smoke_test.py --grafana-password <pw>
```
Then point the cloud environment at `https://otel.<domain>` (step 3), and the Mac too if you like:
`ao telemetry --target mac --endpoint https://otel.<domain> --token-env OTLP_TOKEN --apply`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| An item sits in `agent:wip` | The session died or hit the usage limit. After 24h it's stale and gets picked up again, resuming its `claude/issue-<n>-*` branch. To restart now: `scripts/agent/gh-agent release N` (in that repo). |
| The agent says the guard blocked it | Working as intended. If the rule is wrong for this repo, adjust `.claude/guard-patterns` yourself (agents can't). |
| `ao loop` stops: "plan usage limit reached" | Wait for the reset; the loop resumes from the queue next time. |
| Dashboard: agent panels empty | `ao dashboard logs`: the bridge needs GitHub access (`GH_TOKEN`, Keychain `AGENT_DASHBOARD_GH_TOKEN`, or your gh login). |
| Dashboard: no Claude Code usage | `ao doctor` should show telemetry on. Start a *new* session after `ao telemetry --apply`. Check `ao dashboard smoke`. |
| Sessions labelled `project=unknown` | The repo has no kit yet, or its `.claude/settings.json` lacks `OTEL_RESOURCE_ATTRIBUTES`: run `ao sync`. |
| Runner fails at "firewall" | It needs `--cap-add=NET_ADMIN --cap-add=NET_RAW` (`ao loop --docker` adds them). Debug inside: `docker run --rm -it --cap-add=NET_ADMIN --cap-add=NET_RAW agent-runner --shell`. |
| Notifications stopped | `curl -d test "$(python3 -c 'import json,os;print(json.load(open(os.path.expanduser("~/.claude/settings.json")))["env"]["AGENT_NTFY_URL"])')"`, then check the topic in the app. |
