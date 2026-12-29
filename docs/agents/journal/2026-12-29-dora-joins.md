# 2026-12-29: dora joins

- Registered it in `projects.json` (node stack, `kit_sync: manual`). Merging that makes kit-sync open the kit PR in dora; nothing merges by itself.
- Before merging that kit PR, edit the seeded `scripts/verify` in dora: the node stack type checks before it builds, but dora's packages
  import each other's `dist/`, so it has to run `build` first. After that, drop `kit_sync: manual`.
- dora's own CI had been failing on `main`; the branch `claude/fix-ci` there fixes it. Merge that first.
