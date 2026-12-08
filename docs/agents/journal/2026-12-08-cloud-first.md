# 2026-12-08 · Cloud-first: run and watch agents from the phone, no Docker

**Goal.** The user wants to run several agents and watch and talk to them from a phone or a laptop, preferably
in the cloud. Their Mac has 8 GB, so the Docker dashboard is a poor fit.

**What changed.**
- `/fleet` skill (agent-ops): status from `ao cockpit --json` + one `list_sessions`; `run` creates one cloud
  session per planned item; `answer`/`tell` relay through `send_message`, falling back to an issue comment
  plus a fresh session; `look`; `tidy`.
- `ao`: `cockpit --json` with each active item's session link and open question (`agentkit.agent_trail`), `fleet`
  (plan within `fleet` limits; `--run` uses `claude --cloud`), `secrets` (Actions secrets through gh on stdin;
  `--routine` for the API trigger), `links`, `telemetry --off`. Doctor: light-mode wording, telemetry sanity,
  push status. The routines sheet no longer recommends issue triggers.
- Kit 1.2.0: `agent-events` workflow and script (pushes with Session/GitHub buttons, one-tap dispatch),
  `GITHUB_API_URL` support in `agentkit.api`, next-task: claim collisions stop, conversations that continue
  after a hand-off re-claim and carry on.
- `setup.sh`: light by default, `--with-docker` for the stack; sets the push secret; offers to turn off
  telemetry aimed at a dashboard it doesn't run.

**Verified.** 41 unit tests, including `agent-events` end to end against a local fake of GitHub, ntfy and the
routine endpoint, and a 401 from the routine. actionlint is clean on both workflows. `ao cockpit`/`fleet`/`links`
ran against the real repos (queue empty). The guard blocks `ao secrets` and `ao fleet --run` for agents but
allows `--check`/`--json`.

**Not verified.** A live `/fleet run` (it spends the user's quota), a real routine `/fire` (needs their token), and
how `claude --cloud` prints its session URL.

**Surprises.** The session-link pattern swallowed the footer's closing `_`. Routine issue triggers have no label
filter. The Claude app's push behaviour for cloud sessions isn't documented, which is why there are ntfy pushes.
