# 2026-12-30: dora syncs by itself

- Dropped `kit_sync: manual`: dora's `scripts/verify` now builds before type checking, and it passes on `main`.
- Still to do by the owner: run `project-setup` for dora with the runner on. It has no `agent:*` labels or pushes yet.

## Also: the Python stack never ran the tests
- `stacks/python/verify` looked for `tests` and `test` with one `ls`, which fails when either is missing. Under `pipefail` that
  skipped pytest and still printed "verify: OK". Fixed, with a test. The other stacks don't use that line.
- lebouef-list got its `scripts/verify` from this template, so its CI had never run the tests. That file belongs to the owner, and
  sync doesn't replace it, so it needs its own fix. `deploy/update.sh` runs pytest itself and was never affected.
