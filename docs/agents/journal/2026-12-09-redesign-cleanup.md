# 2026-12-09 · Redesign: GitHub as the board; retire the heavy parts
- **Goal:** Many agents around the clock, watched, answered, unstuck and prioritised from the phone. Clean out what
  that doesn't need.
- **Done:** Wrote the redesign into ROADMAP (phases 0–4, Pro pacing). Removed `ops/observability` (Grafana, Prometheus,
  Loki, collector, bridge), `ops/runner`, `ao loop/telemetry/dashboard/board`, `/fleet refresh` and the
  dashboard-refresh routine, the `dashboard` entry in `projects.json`, and their tests and verify step. `setup.sh` lost
  its Docker path (6 steps now) and turns off a leftover localhost telemetry export inline. `ao doctor` flags one.
  Docs updated; the Agents pane is documented as desktop-only.
- **Verified:** `scripts/verify`.
- **Surprises:** The phone app doesn't draw mod panes, which is what pushed the redesign.
- **Open questions:** Whether the board should list sessions started by hand (default: queue work only).
- **Next:** Phase 0 with the user (routines, triggers, one real run), then phase 1 (board Action, stuck rules).
