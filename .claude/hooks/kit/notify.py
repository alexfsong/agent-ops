#!/usr/bin/env python3
"""Notification hook: push "Claude needs you" to your phone through ntfy.

Set AGENT_NTFY_URL (e.g. https://ntfy.sh/<long-random-topic>) and optionally AGENT_NTFY_TOKEN in your
*user* settings env (~/.claude/settings.json). Unset = does nothing. Never blocks.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

url = os.environ.get("AGENT_NTFY_URL")
if not url:
    sys.exit(0)
try:
    data = json.load(sys.stdin)
except ValueError:
    data = {}
project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".").name
kind = data.get("notification_type") or data.get("matcher") or ""
headers = {"Title": f"[{project}] Claude needs you", "Tags": "robot", "Priority": "high" if "permission" in kind else "default"}
sid = os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID", "")
if sid.startswith("cse_"):
    headers["Click"] = "https://claude.ai/code/session_" + sid[4:]
if os.environ.get("AGENT_NTFY_TOKEN"):
    headers["Authorization"] = "Bearer " + os.environ["AGENT_NTFY_TOKEN"]
msg = (data.get("message") or "Waiting for input").encode()[:3000]
try:
    urllib.request.urlopen(urllib.request.Request(url, data=msg, headers=headers, method="POST"), timeout=8)
except Exception as e:
    print(f"ntfy notify failed: {e}", file=sys.stderr)
sys.exit(0)
