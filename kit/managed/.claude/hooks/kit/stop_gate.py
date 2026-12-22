#!/usr/bin/env python3
"""Stop hook: while this session holds a claimed item, don't let it end without a hand-off.

Checks, in order: scripts/verify passes on the current tree (runs it if stale), the memory files
were updated, and the claim was handed off (PR, block, or release). Exit 2 = keep working.
No claim (ordinary interactive use) = no-op.
"""
import os
import subprocess
import sys

try:
    from _lib import ak, hook_input, project_dir
except Exception:
    sys.exit(0)

data = hook_input()
if os.environ.get("AGENT_KIT_GUARD") == "off":
    sys.exit(0)
root = project_dir(data)
claim = ak.load_claim(root)
if not claim or claim.get("status") != "claimed":
    sys.exit(0)

limit = 1 if os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "1" else 3
if data.get("stop_hook_active") and claim.get("gate_blocks", 0) >= limit:
    sys.exit(0)

n = claim["number"]
problems = []
base = ak.default_branch(root)
changed = set(ak.git("diff", "--name-only", f"origin/{base}...HEAD", cwd=root, check=False).split())
changed |= {ln[3:] for ln in ak.git("status", "--porcelain", "--untracked-files=all", cwd=root, check=False).splitlines()}
code_changed = any(not (f.endswith(".md") or f.startswith("docs/")) for f in changed)
verify = root / "scripts" / "verify"
if code_changed and verify.is_file():
    try:
        current = ak.stamp_is_current(root)
    except Exception:
        current = False
    if not current:
        try:
            p = subprocess.run([str(verify)], cwd=root, capture_output=True, text=True, timeout=840)
            if p.returncode == 0:
                ak.write_stamp(root)
            else:
                tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-25:])
                problems.append(f"scripts/verify FAILS on the current tree:\n```\n{tail}\n```\nFix it (never by weakening tests).")
        except subprocess.TimeoutExpired:
            problems.append("scripts/verify timed out.")
if code_changed and not any(f.startswith("docs/agents/") for f in changed):
    problems.append("Record the session: update docs/agents/PROGRESS.md and add docs/agents/journal/<date>-issue-<n>.md.")
milestone = f"  scripts/agent/gh-agent checkpoint {n} --title \"...\" --plan-file <file> --body-file <file>   (a milestone: slices built)\n" \
    if ak.milestone_number(ak.current_branch(root)) == n else ""
problems.append(f"You claimed #{n} but haven't handed it off. Finish with one of:\n{milestone}"
                f"  scripts/agent/gh-agent pr --issue {n} --title \"...\" --body-file <file>   (work done, pushed)\n"
                f"  scripts/agent/gh-agent block {n} \"<specific question>\"                 (need a human)\n"
                f"  scripts/agent/gh-agent release {n} --reason \"...\"                       (giving it back)")

claim["gate_blocks"] = claim.get("gate_blocks", 0) + 1
ak.save_claim(root, claim)
print("Not done yet (agent-kit stop gate):\n- " + "\n- ".join(problems), file=sys.stderr)
sys.exit(2)
