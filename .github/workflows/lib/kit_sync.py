#!/usr/bin/env python3
"""kit-sync: after a kit change merges in agent-ops, sync every active project and merge it when its checks pass.

Runs in agent-ops' `kit-sync` workflow with AGENT_OPS_TOKEN (classic: `repo`, `workflow`, `project`): writing to
other repos, and to their .github/workflows/, is out of GITHUB_TOKEN's reach. The review happens once, on the kit PR
in agent-ops; this fans the merged kit out. For each project (agent-ops itself included, for its own copies):
  1. clone it next to this checkout, run `bin/ao sync <name>`, and stop if nothing changed;
  2. push the result to `agent-kit/<version>-<sha>` and open a PR, closing older kit-sync PRs;
then, for each PR, wait for the project's own checks on it and merge it if every one passed. A PR whose checks fail
or don't finish stays open, and a phone push says so. Projects with "kit_sync": "manual" in projects.json get the
PR but no merge. This file sits under .github/workflows/ so the guard protects it.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "agent"))
import agentkit as ak  # noqa: E402

BRANCH_PREFIX = "agent-kit/"
WAIT_S = int(os.environ.get("KIT_SYNC_WAIT_S", "1500"))
POLL_S = 20
OK = {"success", "neutral", "skipped"}
BOT = ("agent-ops kit sync", "41898282+github-actions[bot]@users.noreply.github.com")


REQUIRED = ("verify",)  # the agent-verify job: never merge before it has run, even if faster checks are done


def checks_verdict(runs: list[dict], required=REQUIRED) -> str:
    """'fail' as soon as one check finished badly; 'pass' once every required check has run and every check
    finished well; else 'pending'. Checks can appear one by one, so the required ones must be there."""
    if any(r.get("status") == "completed" and r.get("conclusion") not in OK for r in runs):
        return "fail"
    names = {r.get("name") for r in runs}
    if all(n in names for n in required) and all(r.get("status") == "completed" for r in runs):
        return "pass"
    return "pending"


def kit_version(root: Path = ROOT) -> str:
    """The version being handed out. Not ak.KIT_VERSION: that's agent-ops' own installed copy, which this sync updates."""
    return re.search(r'^KIT_VERSION = "([^"]+)"', (root / "kit/managed/scripts/agent/agentkit.py").read_text(), re.M).group(1)


def branch_name(version: str, sha: str) -> str:
    return f"{BRANCH_PREFIX}{version}-{sha[:7]}"


def sh(*cmd, cwd=None) -> str:
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def default_branch(repo: str) -> str:
    return ak.api("GET", f"repos/{repo}")["default_branch"]


def close_stale(repo: str, keep: str) -> None:
    for pr in ak.api_list(f"repos/{repo}/pulls", {"state": "open"}):
        ref = pr["head"]["ref"]
        if ref.startswith(BRANCH_PREFIX) and ref != keep and pr["head"]["repo"]["full_name"] == repo:
            ak.comment(repo, pr["number"], f"Superseded by the kit sync on `{keep}`.")
            ak.api("PATCH", f"repos/{repo}/pulls/{pr['number']}", {"state": "closed"})
            try:
                ak.api("DELETE", f"repos/{repo}/git/refs/heads/{ref}")
            except ak.GitHubError:
                pass


def open_pr(p: dict, version: str, sha: str) -> dict | None:
    repo, name = p["repo"], p["name"]
    path = ROOT if name == ROOT.name else ROOT.parent / name
    base = default_branch(repo)
    if path != ROOT:
        sh("git", "clone", "-q", "--depth", "1", "--branch", base, f"https://github.com/{repo}.git", str(path))
    out = subprocess.run([sys.executable, str(ROOT / "bin" / "ao"), "sync", name], capture_output=True, text=True)
    print(out.stdout.strip() or out.stderr.strip())
    if out.returncode != 0:
        raise RuntimeError(f"ao sync {name} failed: {out.stderr.strip()[:300]}")
    if not sh("git", "status", "--porcelain", cwd=path):
        return None
    branch = branch_name(version, sha)
    sh("git", "switch", "-q", "-c", branch, cwd=path)
    sh("git", "add", "-A", cwd=path)
    sh("git", "-c", f"user.name={BOT[0]}", "-c", f"user.email={BOT[1]}", "commit", "-q", "-m",
       f"chore: agent kit {version}\n\nSynced from agent-ops {sha[:7]} by the kit-sync workflow.", cwd=path)
    sh("git", "push", "-q", "-u", "origin", branch, cwd=path)
    manual = p.get("kit_sync") == "manual"
    body = (f"Agent kit {version}, synced from agent-ops `{sha[:7]}` (https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'agent-ops')}/commit/{sha}).\n\n"
            + ("This project syncs by hand (`\"kit_sync\": \"manual\"`): review and merge it yourself."
               if manual else "It merges by itself once this repo's checks pass. If they fail, it stays open for you.")
            + f"\n\n_🤖 kit-sync · [run]({os.environ.get('RUN_URL', '')})_")
    pr = ak.api("POST", f"repos/{repo}/pulls", {"title": f"chore: agent kit {version}", "head": branch, "base": base,
                                                 "body": body})
    close_stale(repo, branch)
    return {"repo": repo, "name": name, "number": pr["number"], "sha": pr["head"]["sha"], "url": pr["html_url"],
            "branch": branch, "manual": manual}


def wait_and_merge(prs: list[dict]) -> list[str]:
    """Merge each PR whose checks pass; return problems, one line each."""
    problems, pending = [], list(prs)
    deadline = time.monotonic() + WAIT_S
    while pending:
        for pr in list(pending):
            runs = ak.api_list(f"repos/{pr['repo']}/commits/{pr['sha']}/check-runs")
            verdict = checks_verdict(runs)
            if verdict == "pending":
                continue
            pending.remove(pr)
            if verdict == "fail":
                bad = ", ".join(r["name"] for r in runs if r.get("conclusion") not in OK)
                problems.append(f"{pr['name']}: checks failed ({bad}) on {pr['url']}")
            elif pr["manual"]:
                print(f"kit-sync: {pr['name']}: checks passed; left for you to merge (kit_sync: manual)")
            else:
                ak.api("PUT", f"repos/{pr['repo']}/pulls/{pr['number']}/merge",
                       {"merge_method": "squash", "sha": pr["sha"]})
                try:
                    ak.api("DELETE", f"repos/{pr['repo']}/git/refs/heads/{pr['branch']}")
                except ak.GitHubError:
                    pass
                print(f"kit-sync: {pr['name']}: merged {pr['url']}")
        if pending:
            if time.monotonic() > deadline:
                problems += [f"{pr['name']}: checks didn't finish in {WAIT_S // 60} min on {pr['url']}" for pr in pending]
                break
            time.sleep(POLL_S)
    return problems


def push(title: str, message: str, url: str) -> None:
    if not os.environ.get("AGENT_NTFY_URL"):
        return
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("agent_events", str(ROOT / "scripts" / "agent" / "agent-events"))
    ev = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_events", loader))
    loader.exec_module(ev)
    try:
        ev.send(ev.ntfy_request({"title": title, "message": message, "url": url, "priority": "high", "tags": "warning"},
                                os.environ["AGENT_NTFY_URL"], os.environ.get("AGENT_NTFY_TOKEN", "")), dry=False)
    except Exception as e:  # best effort
        print(f"kit-sync: push failed: {e}", file=sys.stderr)


def main() -> int:
    cfg = json.loads((ROOT / "projects.json").read_text())
    wanted = set((os.environ.get("PROJECTS") or "").split())
    ps = [p for p in cfg["projects"] if p.get("status", "active") == "active" and (not wanted or p["name"] in wanted)]
    version, sha = kit_version(), os.environ.get("SOURCE_SHA") or sh("git", "rev-parse", "HEAD", cwd=ROOT)
    prs, problems = [], []
    for p in ps:
        try:
            pr = open_pr(p, version, sha)
        except (ak.GitHubError, RuntimeError, subprocess.CalledProcessError) as e:
            detail = getattr(e, "stderr", "") or str(e)
            problems.append(f"{p['name']}: couldn't open the sync PR: {str(detail).strip()[:300]}")
            continue
        print(f"kit-sync: {p['name']}: " + (f"PR {pr['url']}" if pr else "already in sync"))
        if pr:
            prs.append(pr)
    problems += wait_and_merge(prs)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = [f"kit {version}: {len(prs)} sync PR(s)"] + [f"- {x}" for x in problems]
    if summary:
        with open(summary, "a") as fh:
            fh.write("\n".join(lines) + "\n")
    for x in problems:
        print("kit-sync: " + x, file=sys.stderr)
    if problems:
        push(f"⚠️ kit sync needs you ({len(problems)})", "\n".join(problems)[:900], os.environ.get("RUN_URL", ""))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
