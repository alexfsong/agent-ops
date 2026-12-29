# Progress

## Milestones (2026-12-22, kit 1.4.0)
- One approval per roadmap milestone and one PR at the end. The runner's new mode is `milestone`, with the `/milestone`
  skill, and `gh-agent plan`, `checkpoint` and `ask`. How it works: `docs/WORKFLOW.md`.
- **First trial:** montessori #14, the web app. Watch for: a checkpoint reaches the validator and the next run starts by
  itself; the plan comment is edited in place (claude[bot] can edit only its own comments; otherwise the newest plan
  counts); a comment on a blocked milestone wakes the runner; the ☀️ summary arrives at about 14:12 UTC.
- **First run (2026-12-22):** all four slices in one 14-minute run (51 turns), then one draft PR, the validator, one fix and a
  second check, each started by itself. It then stopped for the owner, because nobody could check the outcome without a
  database, a passkey and an API key. Trying it with local stand-ins found a page that crashed in a real browser.
- **Second milestone (2026-12-23):** dst-syndicate #12, the voting page: one approval, three slices in one 12-minute run, first check
  passed, PR #13 with the owner 15 minutes after approval. No questions asked.
- **Kit 1.4.1:** the last slice needs an end-to-end run with stand-ins; the validator can mark a criterion `owner` (only a
  person can check it) without failing the PR; `gh-agent fixed` from a session sends a milestone's PR to the validator;
  kit-sync names the version it hands out.
- **Not known yet:** whether the Claude App may push a merge of `main` that carries workflow changes (GitHub may
  want its `workflows` permission). If not, merge `main` into the milestone branch from a session.

## State (2026-12-16)
- **Spec-driven agents on GitHub Actions**, kit 1.3.4 in every project (design in `docs/WORKFLOW.md`). `agent:spec` →
  `/spec` posts a spec → a person approves (`agent:ready`/`agent:now`) → `/next-task` builds a draft PR
  (`agent:validate`) → `/validate`, a fresh read-only agent, checks it against the spec → the runner promotes it to
  `agent:review` only if `scripts/verify` passes too. Fix loop: one automatic round, then *needs you*. Every
  decision is in plain code in `scripts/agent/agent-run`. The first item, #4, went through end to end.
- The runner is on in agent-ops. In each project it stays off until `project-setup` turns it on.
- **First live runs (2026-12-16) worked:** kit-sync opened and merged the 1.3.4 PRs in all three projects after
  `verify` passed, and the board created the "Agents" project (users/alexfsong/projects/2).
- **Board:** the `agent-board` workflow mirrors every open agent item into the GitHub Project "Agents", with an
  "Agent" column from its labels, every ~20 minutes.
- **Kit sync:** the `kit-sync` workflow fans out a merged kit change. It opens a sync PR in every active project and in
  agent-ops itself, and merges each one once that repo's `verify` passes. Both need `AGENT_OPS_TOKEN`
  (set in agent-ops' settings). `project-setup` hands the secrets out to projects. Nothing needs the Mac.
- **Weekly grooming (kit 1.3.5):** Sundays 13:47 UTC, `/groom 2` per repo, tied to the roadmap, into one
  "📍 Roadmap and weekly review" issue. Approvals push at normal priority. Daily cap: 12 agent runs per repo.
- Steering: a cloud session on the repo with `/next-task <n>`.
- Retired: Grafana/OTel, the Docker runner, `ao loop/telemetry/dashboard/board`, the snapshot dashboard, the worker
  routines and their dispatch.

## First run checks (phase 1 "done when")
The workflow assumes these; the first real run on agent-ops confirms each one:
1. The kit's hooks (SessionStart, guard, stop gate) run inside `claude-code-action`.
2. `gh-agent` is signed in inside the agent step, and the agent's PRs come from `claude[bot]`, so `agent-verify` runs
   on them.
3. `git push` works with `persist-credentials: false`, because the action sets up its own git auth.
4. `AGENT_RUNNER=actions` reaches the agent's shell: PRs open as drafts labeled `agent:validate`.
5. `--json-schema` fills `structured_output`, and `--disallowedTools` keeps the validator read-only.
6. Marking a PR ready (GraphQL) and starting the next run (`workflow_dispatch`) work with `GITHUB_TOKEN`.
7. What a usage-limit failure looks like in the execution file (`LIMIT_RE` in `agent-run`).

First run (2026-12-09, spec for #4): the spec run worked. It took 7 turns, 37s and $0.17 (API-equivalent), on Sonnet 5.5, the action's default. What it showed:
- **2: half confirmed.** `gh-agent` is signed in, the spec was posted as `claude[bot]`, and the labels moved to
  `agent:proposed` and `size:s`.
- **1: likely, not seen.** The action loads the `project` setting sources, so the hooks should run. There was one
  denied tool call, but its log doesn't say which. `agent-run after` now lists turns, cost and every denial in the
  log and the step summary (kit 1.3.1).
- **Not checked yet:** 3 to 7. They need a work run and a validate run.
- **Gap, closed:** in agent-ops, most work touches `kit/managed/scripts/agent/` or `kit/managed/.github/workflows/`,
  and the guard blocked both. The owner chose to let agents edit the kit's source: kit option `guard_exempt`
  (`kit/`, `stacks/`). See DECISIONS.
- **Drift check relaxed (the owner approved):** `scripts/verify` lets kit drift pass, with a note, while a branch
  leaves the repo's own copies untouched. A branch that does change them must match the kit exactly. **After
  merging a kit PR, run `ao sync agent-ops`** (or ask a session to "sync the kit"), then roll out to the projects.
  *Superseded:* kit-sync (below) does that.

First build and validation (2026-12-11, #4 → PR #6):
- **The build:** 24 turns, 189s, $0.66. It matched the spec. Auto mode's safety check denied two shell calls (a
  Python file rewrite and a grep/sed chain); the agent finished anyway.
- **3, 4: confirmed.** The push worked, and the PR opened as a draft labeled `agent:validate`. **2: confirmed**,
  since `agent-verify` ran on the `claude[bot]` PR.
- **5: confirmed.** The verdict arrived as structured output; the validator ran read-only. 7 turns, 25s, $0.21.
  It passed all 9 criteria.
- **6: half.** Marking the PR ready (GraphQL) works. The chained run failed, though: claude-code-action refuses
  runs whose actor is a bot, and `workflow_dispatch` with `GITHUB_TOKEN` runs as `github-actions[bot]`. The
  scheduled retry ran under the owner's account, so it went through. Fixed in kit 1.3.3 with
  `allowed_bots: github-actions` plus an explicit `--permission-mode auto`, because `allowed_bots` turns off the
  action's default auto mode.
- **Still open:** 1 (hooks: no sign either way) and 7 (what a usage-limit stop looks like).
- **Schedule:** GitHub ran the 2-hourly schedule only about twice a day. Labels and the runner's own dispatch
  start runs immediately, so the schedule only matters for retries.

## Projects
- dst-syndicate and montessori: active, kit 1.4.1, runner on.
- news-aggregator: retired on 2026-12-23 (see DECISIONS) and out of `projects.json`. The owner archives the repo and
  turns off its `ai-news-biweekly` routine by hand; agents can do neither.
- lebouef-list (the TickTick connector's server): on GitHub since 2026-12-24, private, kit in its first PR. Its runner starts after
  project-setup runs for it. Agents get the repo only: no server access, no tokens, no real tasks.
- dora (local-first code exploration): registered 2026-12-29, `kit_sync: manual`. When the registration merges, kit-sync opens the kit PR in
  dora and leaves it for the owner. Its runner starts after project-setup runs for it.
- montessori: `session_start: quiet`. No worker schedule: agents only take issues you file or `/fleet run`.
- agent-ops: on its own kit. Soma: empty on GitHub; bootstrap when it has code.

## Next up
- Focus: dst-syndicate and montessori (plus agent-ops), then lebouef-list.
- You: in agent-ops → Actions → project-setup, run it for `dst-syndicate montessori` (space-separated) with the runner `on`. That
  run is also project-setup's first live test.
- You: in the "Agents" project, pick Board layout grouped by "Agent" (views can't be set by API).
- After kit 1.3.5 syncs: run agent-run by hand with mode `groom` in montessori (its ROADMAP is the empty template,
  so the first proposal should be a draft roadmap) and in dst-syndicate. Watch that the review issue is written,
  the pushes arrive, and the plan step's daily-cap count matches the Actions tab.
- Delete by hand: the claude.ai worker routines and the `AGENT_ROUTINE_*` secrets in each repo.
- First run checks 1 (hooks) and 7 (usage-limit stop) are still open; watch the next runs.

## Gotchas
- The Agents pane mod lives in the session's machine (`~/.claude/dev-mods/<session>/`), not in the repo's plugin
  settings. When an idle session restarts, the files survive but the engine doesn't load them until the
  plugin-authoring skill loads again. That's what `/fleet cockpit` does. A mod's `atom` needs literal
  `{ plugin, key }` references: validate refuses a helper that builds them.
- `list_sessions` has no repo, branch, model or cost; `get_session` does. `CLAUDE_CODE_REMOTE_SESSION_ID` is
  `cse_<id>` for session `session_<id>`.
- `gh issue`/`gh pr` (GraphQL) fail in cloud sessions: everything goes through `gh api` (REST).
- Routine GitHub *issue* triggers can't filter by label (only PR triggers have filters): use the API trigger
  through `agent-events` for `agent:now`.
- Session links in gh-agent footers sit inside `_italics_`: session ids are `session_[A-Za-z0-9]+`, so never let
  the pattern swallow `_`.
