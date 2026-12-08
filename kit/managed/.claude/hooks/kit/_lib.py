"""Locate agentkit for the hooks: <repo>/scripts/agent, found relative to this file."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
KIT_ROOT = HERE.parents[3]  # <repo>/.claude/hooks/kit/_lib.py -> <repo>
sys.path.insert(0, os.environ.get("AGENTKIT_LIB") or str(KIT_ROOT / "scripts" / "agent"))

import agentkit as ak  # noqa: E402,F401


def hook_input() -> dict:
    try:
        return json.load(sys.stdin)
    except ValueError:
        return {}


def project_dir(data: dict) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())
