# Decisions

Why things are the way they are. Newest first. One entry per decision: date, decision, why, alternatives.

- 2026-12-23 · **news-aggregator is retired.** The owner: "the news digest is not necessary anymore with duet and muse."
  It left `projects.json`. The repo gets archived rather than deleted, which keeps the past digests: they sit on
  `claude/intelligent-gates-*` branches, because its routine never pushed to `main`. `allow_default_push` stays in the
  kit for future projects with generated output.
- 2026-12-22 · **What only a person can check doesn't fail validation (kit 1.4.1).** The first milestone PR failed twice on
  "needs a live key", which no fix could change, so it never reached the person who has the key. Such criteria are now
  `owner`: shown as 👤 on the PR, allowed only beside criteria that passed, and only after a run with local stand-ins.
  This loosens the validator by exactly that much. Alternative: give agents live keys and the real database (no).
- 2026-12-22 · **You approve milestones, not tasks (kit 1.4.0).** The owner: "I'm getting too interrupted with random
  slices and tiny implementation details for approval." The numbers agreed: montessori's #9 waited 5 days for a label
  and took 3 minutes to build. So one `agent:ready` on a `type:milestone` issue covers the whole outcome. Agents plan
  the slices, change the plan as they learn, decide small things and list them in one PR. They ask first only about
  money, secrets, data loss, `ask_first` files, letting people in, and contradicting the roadmap.
  - **One long branch and one draft PR per milestone**, with the validator checking what's new at each checkpoint.
    The proposal was a PR per slice, merged into a milestone branch by the runner. This gives the same checks with no
    merging by agents or the runner, no slice issues to approve or close, and one place to read. Cost: a big final diff, so the PR opens
    with what to try, the decisions and the riskiest parts.
  - **An approved issue without a spec gets built**, to a contract the agent posts first. It used to come back
    for a second approval. `agent:spec` still gives a spec to read first.
  - **A comment is an answer** on a milestone. No labels to swap.
  - **The cap went from 12 to 30 runs a day.** The plan's usage limit is the real pace, and the owner wants to use it.
  - Limits stay in plain code: failed runs, failed validations in a row, 25 checks without the owner looking.
  - Alternatives: auto-approving specs (the owner would still get a PR per slice); one very long run (a cloud run
    ends at 75 minutes, and nothing checks the work on the way).

- 2026-12-18 · **PR pushes come from the runner; agent-events stops listening to PR labels (kit 1.3.6).** The
  `pull_request_target` trigger never started on GitHub: 6 runs, all `startup_failure`, in agent-ops and
  montessori, whether claude[bot] or the owner added the label. The API doesn't say why. The pushes it was
  meant to carry are covered elsewhere: the runner already pushes 👀 ready for review (its own labels use
  GITHUB_TOKEN, which never triggers workflows), and now also ⛔ needs you when a fix run asks a question on a PR.
  🏗️ started on a PR was silent anyway. In a steering session the owner is there, so nothing is lost.
  Alternative: `pull_request` labels, which do start, but they run the PR branch's copy of the workflow with
  the ntfy secret.

- 2026-12-16 · **Weekly grooming on the runner, a visible roadmap, and a daily cap (kit 1.3.5).** The owner wants a
  push whenever something needs their approval, to see the roadmap during grooming (they don't remember what's in
  it), and a guard against runaway work. So: `agent:proposed` pushes at normal priority with what to do; on
  Sundays the runner runs `/groom 2`, which ties each proposal to a roadmap item, drafts a roadmap when it's empty,
  and rewrites one "📍 Roadmap and weekly review" issue per repo (owner comments there steer next week); and
  `max_runs_per_day` (12) stops a repo's agent runs for the rest of the UTC day, with one push, except runs
  started by hand. Grooming runs inside agent-run (same setup, guards, concurrency and cap) rather than as a
  second workflow. The cap counts runs whose Agent step ran, from the Actions API, so it needs no stored state.
  Alternatives: the claude.ai weekly review routine (never scheduled; needs a separate setup and doesn't link
  proposals to the roadmap); a spend cap (Pro has no per-run price, so runs are the unit).

- 2026-12-11 · **Worker routines and the routine dispatch are retired (kit 1.3.2).** `agent:now` / `agent:fix` start
  the Actions runner only; keeping a second way to start an agent invites double runs on one item. Removed: the
  dispatch in `agent-events`, `ao secrets --routine`, `routines/worker.md`, `worker_schedule`. The weekly review
  routine stays until ROADMAP phase 4. Existing `AGENT_ROUTINE_FIRE_URL` / `AGENT_ROUTINE_TOKEN` secrets and the
  claude.ai worker routines are now unused: delete them by hand. Projects on an older kit keep their old dispatch
  until `ao sync`.

- 2026-12-16 · **Cloud first: nothing needs the Mac.** The owner wants agent-ops to run in the cloud. Secrets live
  once in agent-ops, set from any browser. The `project-setup` workflow copies them into the projects and turns
  each runner on or off; `kit-sync` replaces `ao sync`; and the board, cloud sessions and the GitHub app replace
  `ao queue` and `ao cockpit`. The one step left on a computer is `claude setup-token`, run once. `ao` stays as an
  optional client. Alternative: keep `ao secrets` on the Mac. Cloud sessions can't write secrets (the proxy blocks
  it), so that would tie every runner change to the Mac.
- 2026-12-16 · **Kit changes fan out by themselves, and a GitHub Project shows every agent item.** The owner asked
  for kit updates to stop being a bottleneck ("they should just auto approve") and for one place to find and
  merge work.
  - **Kit sync.** The review happens once, on the kit PR in agent-ops. After merge, `kit-sync` opens a sync PR in
    each project and merges it once that repo's own `verify` has run and every check passed. A failure stays
    open and sends a push. `"kit_sync": "manual"` opts a project out.
  - **Board.** `agent-board` mirrors agent items into the "Agents" Project.
  - **The token.** Both need `AGENT_OPS_TOKEN`, a classic token. GITHUB_TOKEN can't write to other repos or
    their workflows, and user-owned Projects can't be reached with a fine-grained token. To keep that token away
    from agents, both workflows run only from `main` (schedule, push, dispatch: never on a PR), and their scripts
    live under `.github/workflows/lib/`, which the guard already blocks.
  - **Alternatives:** GitHub's built-in auto-add (one workflow per repo, and the Free plan allows only one; no
    column from labels); a saved search across repos (no columns); syncing by hand.
- 2026-12-09 · **In agent-ops, queue agents may edit the kit's source (`kit/`, `stacks/`); the owner's PR
  review is the check.** Nearly all agent-ops work is kit work, and the guard blocked it all, so the queue was
  useless here. The repo's own live copies (`scripts/agent/`, `.github/workflows/`, `.claude/…`) stay guarded,
  symlinks are resolved, and the exemption can't name a root folder. The validator treats any loosening of a guard as
  blocking unless a criterion asks for it. The verdict comment lists every file in the PR that affects the guard.
  Changes take effect only after a person runs `ao sync`. So `scripts/verify` lets kit drift pass, with a note,
  while a branch leaves the repo's own copies untouched; a branch that changes them must match the kit exactly.
  Alternative: build kit work only in steered sessions.
  The cost of this choice is that an agent can propose weakening the guard shipped to every project, and only
  review catches it.
- 2026-12-09 · **Queue work runs on GitHub Actions; steering happens in Claude cloud sessions; routines are dropped.**
  Industry practice is: an issue goes to an agent, the agent opens a draft PR, and a person reviews it. Each
  practice below replaces a piece of the old setup:
  - A step timeout kills a hung run, and the runner retries it. Before, a hung cloud session sat until someone
    noticed.
  - Concurrency and the schedule are part of the workflow file. Before, each project needed a routine created by
    hand on the web.
  - Progress and the result live on the issue and the PR.
  - The kit installs all of it with `ao sync`.

  Spec-driven, as in Spec Kit and Kiro: an issue is built only from an approved spec or the form's acceptance
  criteria. The validator is a separate, read-only agent run, because agents overrate their own work (Anthropic's
  planner/generator/evaluator harness). What runs next, when a PR goes to the person, and when an item needs them
  are decided by `agent-run` in plain code, so they are testable. Costs:
  - You can't steer a queue run live; open a cloud session on the item for that.
  - A private repo uses Actions minutes.
  - The Pro login lives in each repo's secrets.

  Alternatives: routines (by hand per project, no timeout, no label filter on issues); GitHub Agent HQ or
  Linear's agent (a separate paid plan, and the kit's hooks may not apply).
- 2026-12-09 · **GitHub is the board, ntfy the alarm; the Grafana stack, the runner and the snapshot dashboard are
  retired.** Goal: many agents around the clock, watched and steered from the phone. The phone app doesn't draw mod
  panes, there's no public API for the session list, and an 8 GB Mac shouldn't host anything. GitHub is reachable
  from the phone app and from Actions without new tokens, so the queue labels already are the state machine; a
  pinned board issue rewritten by a cron Action (ROADMAP phase 1) makes it readable at a glance, and labels
  (`agent:retry`, `agent:park`, `prio:*`, `agent:now`) are the controls. Stuck detection uses GitHub activity only.
  Removed: `ops/observability`, `ops/runner`, `ao loop/telemetry/dashboard/board`, `/fleet refresh` and its routine.
  The Agents pane stays as a desktop extra. Alternatives: an external web app polling the sessions (no API), keep
  the snapshot dashboard (needs a model session per refresh, no replies), self-hosted Grafana (doesn't know what an
  agent waits on).
- 2026-12-08 · **The live cockpit is a mod's pane in a cloud session, not a page.** The user wanted to answer
  agents from the summary and never refresh by hand. A page can't reach the session tools. A mod's hooks can, from
  code (`$.mcp.call`), with no model turns: `list_sessions` on a 20 s timer while the pane is on screen, and
  `send_message` for replies. It draws in the desktop app beside a session on agent-ops (the phone app turned out not to draw mod panes). `@n …` in the
  chat is the fallback where an app doesn't draw text fields. Costs: a reply reaches the agent as a peer message,
  so permission prompts still need the session itself. And the mod lives on the session's machine, so
  `/fleet cockpit` loads it again after the session restarts. Alternatives: the snapshot dashboard on a short
  schedule (a model session per refresh, and no replies), and a local session on the Mac (it has no session tools).
- 2026-12-08 · **The sessions dashboard is a snapshot that sessions refresh, not a live page.** The session list is
  only reachable through a cloud session's tools, so no page can query it. `/fleet` (or an optional routine) reads
  it, `ao board` joins it with GitHub deterministically and tested, and the page reads one JSON file. It covers every
  session, not only queue agents, since most of the work happens in sessions started by hand. Alternatives:
  Grafana/OTel (needs Docker, and doesn't know what a session waits on), polling from the Mac (no API for the
  session list), the Claude app's list alone (no questions, issues, PRs or CI side by side).
- 2026-12-08 · **Cloud-first: the session is the unit you watch.** Agents run as cloud sessions; the Claude app
  (phone, desktop, web) is the live view and the reply box. Docker (Grafana, runner) becomes optional, because an
  8 GB Mac can't spare ~2 GB for it. Alternatives: keep Grafana local (too heavy), host it (a VPS remains an option).
- 2026-12-08 · **Pushes from GitHub Actions, not from the agents or a server.** Label and CI events are where state
  changes, and GitHub's runners can reach ntfy without touching cloud environments. A skipped job costs nothing,
  so only relevant labels start a runner. Alternatives: polling bridge (needs a host), pushes from cloud sessions
  (needs ntfy.sh allowed in every environment).
- 2026-12-08 · **One-tap dispatch through the routine API trigger.** GitHub issue triggers can't filter by label, so
  they would fire on every label change, the agent's own included. `agent-events` filters exactly and fires
  `/fire` with the item number. `pull_request_target`, a default-branch checkout and no event text in shell
  keep the token safe from PRs.
- 2026-12-08 · **`/fleet` orchestrates with the session tools; approvals stay human.** A cloud session can create,
  list and message other sessions, so one conversation can run many agents. It may start sessions only for
  approved items or tasks you type, and the guard keeps `ao dispatch`/`secrets`/`fleet --run` human-only.
  Alternatives: a web dashboard (another service), routines only (no steering).
- 2026-12-08 · **Work queue = GitHub issues + `agent:*` labels, REST only.** Visible from the phone, works in
  cloud sessions (where GraphQL `gh` commands fail), no extra service. Alternatives: Beads, Linear, a local DB.
- 2026-12-08 · **Guardrails are hooks, not prompts.** A PreToolUse guard blocks pushes to default branches,
  force pushes, secrets, deploys and guardrail edits; a Stop gate makes sessions verify and hand off.
  Prompts alone are not enforcement.
- 2026-12-08 · **Unattended local runs only in the firewalled runner.** `bypassPermissions` is used only
  inside a container with default-deny egress, no capabilities and no sudo for the agent user.
- 2026-12-08 · **Telemetry labelled per repo.** `project=` lives in each repo's settings (the one OTel variable
  repo settings may set); `host.kind` comes from `ao --settings` or the collector (cloud sessions).
- 2026-12-08 · **Self-hosted Grafana stack, not a SaaS.** Free, keeps prompts/code off third-party services,
  and 400 days of history on a laptop or small VPS.
