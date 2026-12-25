# 2026-12-25: lebouef-list joins

- Registered it in `projects.json` (python stack, `ask_first: deploy`). The kit itself goes in through that repo's own PR.
- Two things to know about the python stack: its `verify` assumes pytest is installed by the project (here `uv run --with pytest`), and a repo that
  ignores `.claude/` has to stop, or the kit's hooks never reach GitHub.
