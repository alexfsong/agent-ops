#!/usr/bin/env python3
"""project-setup: give projects what their agent workflows need, from agent-ops' own secrets. No Mac needed.

Runs in agent-ops' `project-setup` workflow (started by hand from the Actions tab). The secrets live once, in
agent-ops: CLAUDE_CODE_OAUTH_TOKEN (the runner's Claude login), AGENT_NTFY_URL and AGENT_NTFY_TOKEN (phone pushes).
For each chosen project this copies them into the project's Actions secrets with AGENT_OPS_TOKEN, makes sure the
agent:* labels exist, and sets the variable AGENT_RUNNER (on, off, or left as it is). Rotating a token: update it in
agent-ops' settings, then run this for "all". This file sits under .github/workflows/ so the guard protects it.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "agent"))
import agentkit as ak  # noqa: E402

PUSH_SECRETS = ("AGENT_NTFY_URL", "AGENT_NTFY_TOKEN")


def choose(cfg: dict, wanted: str) -> list[dict]:
    active = [p for p in cfg["projects"] if p.get("status", "active") == "active"]
    names = wanted.split()
    if not names or names == ["all"]:
        return active
    by_name = {p["name"]: p for p in cfg["projects"]}
    missing = [n for n in names if n not in by_name]
    if missing:
        raise SystemExit(f"project-setup: unknown project(s): {', '.join(missing)} (see projects.json)")
    return [by_name[n] for n in names]


def plan(project: dict, control_repo: str, runner: str, env: dict) -> dict:
    """What to set for one project: {"secrets": [names], "runner": "on"|"off"|None}. Raises when the runner should go
    on but agent-ops has no Claude login to give it."""
    if runner == "on" and not env.get("CLAUDE_CODE_OAUTH_TOKEN"):
        raise SystemExit("project-setup: agent-ops has no CLAUDE_CODE_OAUTH_TOKEN secret to hand out: add it in "
                         "agent-ops → Settings → Secrets and variables → Actions")
    secrets = []
    if project["repo"] != control_repo:  # agent-ops is where these come from
        secrets = [n for n in PUSH_SECRETS if env.get(n)]
        if runner == "on":
            secrets.append("CLAUDE_CODE_OAUTH_TOKEN")
    return {"secrets": secrets, "runner": runner if runner in ("on", "off") else None}


def set_secret(repo: str, name: str, value: str) -> None:
    # gh encrypts with the repo's public key; the value goes through stdin, never a command line
    subprocess.run(["gh", "secret", "set", name, "-R", repo], input=value, text=True, check=True, capture_output=True)


def set_variable(repo: str, name: str, value: str) -> None:
    try:
        ak.api("PATCH", f"repos/{repo}/actions/variables/{name}", {"name": name, "value": value})
    except ak.GitHubError as e:
        if e.status != 404:
            raise
        ak.api("POST", f"repos/{repo}/actions/variables", {"name": name, "value": value})


def main() -> int:
    cfg = json.loads((ROOT / "projects.json").read_text())
    control = cfg.get("control_repo") or os.environ.get("GITHUB_REPOSITORY", "")
    runner = (os.environ.get("RUNNER") or "keep").strip()
    lines = []
    for p in choose(cfg, os.environ.get("PROJECTS") or ""):
        todo = plan(p, control, runner, os.environ)
        for name in todo["secrets"]:
            set_secret(p["repo"], name, os.environ[name])
        made = ak.ensure_labels(p["repo"])
        if todo["runner"]:
            set_variable(p["repo"], "AGENT_RUNNER", todo["runner"])
        lines.append(f"{p['name']}: secrets {', '.join(todo['secrets']) or '(none)'}; "
                     f"labels {'added ' + str(len(made)) if made else 'ok'}; runner {todo['runner'] or 'unchanged'}")
    for line in lines:
        print("project-setup: " + line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write("\n".join(f"- {x}" for x in lines) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ak.GitHubError, subprocess.CalledProcessError) as e:
        sys.exit(f"project-setup: {getattr(e, 'stderr', '') or e}")
