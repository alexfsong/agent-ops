# 2026-12-11: the first build and validation

- After two spec rounds, #4 was approved. The build (24 turns, about 3 minutes) opened PR #6, which matched the
  spec. Its CI `verify` passed, with the drift note.
- The validation run the runner started itself failed. claude-code-action refuses bot actors, and the runner's
  `workflow_dispatch` runs as `github-actions[bot]`. This session's GitHub access can't start a workflow
  (403), and nothing that starts validation is triggered by a label. The 2-hourly scheduled retry, which runs under
  the owner's account, validated it about 16 hours later. It passed all 9 criteria, and the guard-change note
  listed the three kit files.
- Fix (kit 1.3.3): `allowed_bots: github-actions` in `agent-run.yml`. I read the action's source: it strips
  `[bot]` on both sides, and setting `allowed_bots` turns off its default auto mode. So `agent-run` now passes
  `--permission-mode auto` in every mode. Tests pin the allow-list to exactly `github-actions`.
- This branch sits on top of PR #6 and syncs agent-ops' own copies, which also delivers #6's changes. Merge #6
  first.
