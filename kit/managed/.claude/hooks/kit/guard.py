#!/usr/bin/env python3
"""PreToolUse hook: block dangerous Bash commands and secret/guardrail file access (exit 2 = block)."""
import sys

try:
    from _lib import ak, hook_input, project_dir
except Exception as e:  # never brick a session because the kit is half-installed
    print(f"agent-kit guard unavailable: {e}", file=sys.stderr)
    sys.exit(0)

data = hook_input()
tool = data.get("tool_name", "")
cwd = data.get("cwd") or str(project_dir(data))
reason = ak.check_tool(tool, data.get("tool_input") or {}, cwd=cwd, project_dir=str(project_dir(data)))
if reason:
    print(f"Blocked by the agent-kit guard: {reason}\n"
          "Don't work around this. If it really needs doing, a human has to do it: say so in your PR, "
          "or ask with `scripts/agent/gh-agent block <issue> \"...\"`.", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
