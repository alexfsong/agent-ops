#!/usr/bin/env python3
"""SessionStart hook: install dependencies if needed, then print orientation (stdout goes into Claude's context)."""
import os
import subprocess
import sys

try:
    from _lib import ak, hook_input, project_dir
except Exception as e:
    print(f"(agent kit unavailable: {e})")
    sys.exit(0)

data = hook_input()
root = project_dir(data)
out = []

setup = root / "scripts" / "agent" / "setup"
if data.get("source", "startup") in ("startup", "clear") and setup.is_file() and os.access(setup, os.X_OK):
    try:
        p = subprocess.run([str(setup)], cwd=root, capture_output=True, text=True, timeout=540)
        if p.returncode != 0:
            tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-15:])
            out.append(f"WARNING: scripts/agent/setup failed (exit {p.returncode}). Fix this first.\n```\n{tail}\n```")
    except subprocess.TimeoutExpired:
        out.append("WARNING: scripts/agent/setup timed out after 9 minutes.")

claim = ak.load_claim(root)
holding = bool(claim and claim.get("status") == "claimed")
if ak.kit_options(root).get("session_start") == "quiet" and not holding:
    # Repos used mostly for other things (e.g. a tutoring skill): no queue talk in every session.
    # /next-task reads the queue itself, so agent sessions lose nothing.
    if out:
        print("\n".join(out))
    sys.exit(0)

ak.API_TIMEOUT = 15
try:
    repo = ak.repo_slug(root)
except Exception:
    repo = "?"
branch = ak.current_branch(root)
dirty = bool(ak.git("status", "--porcelain", cwd=root, check=False))
try:
    verified = "passes on the current tree" if ak.stamp_is_current(root) else "not run since the last code change"
except Exception:
    verified = "unknown"
out.insert(0, f"## Agent kit: session context\n- Repo `{repo}` · branch `{branch}` ({'uncommitted changes' if dirty else 'clean'}) · scripts/verify {verified}")

if holding:
    out.append(f"- You hold a claim on #{claim['number']} ({claim.get('title', '')!r}) from {claim.get('claimed_at')}. "
               "Resume it and hand it off (gh-agent pr / block / release).")

try:
    items = ak.fetch_items(repo)
    q = ak.build_queue(items)
    counts = {s: sum(1 for i in items if i["state"] == s) for s in ("blocked", "review", "wip", "proposed")}
    others = ", ".join(f"{k} {v}" for k, v in counts.items() if v)
    out.append("- Queue: " + (", ".join(f"#{i['number']} {i['state']} p{i['prio']} {i['title'][:60]!r}" for i in q[:5]) or "empty")
               + (f" · also {others}" if others else ""))
except Exception as e:
    out.append(f"- Queue unavailable ({str(e)[:120]})")

prog = root / "docs" / "agents" / "PROGRESS.md"
if prog.is_file():
    lines = [ln for ln in prog.read_text().splitlines() if ln.strip()][:30]
    out.append("- docs/agents/PROGRESS.md (top):\n" + "\n".join("  " + ln for ln in lines))
out.append("- Protocol: docs/agents/README.md. GitHub: scripts/agent/gh-agent (REST; `gh issue`/`gh pr` don't work in the cloud). "
           "Done = scripts/verify passes, claude/ branch pushed, PR via gh-agent pr, PROGRESS.md + journal updated.")
print("\n".join(out))
