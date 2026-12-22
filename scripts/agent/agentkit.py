#!/usr/bin/env python3
"""agentkit: shared library for the agent kit.

- GitHub REST access (through `gh api`, or GH_TOKEN/GITHUB_TOKEN with urllib).
  REST only: GraphQL (and so `gh issue`/`gh pr`) is unavailable in Claude Code cloud sessions.
- The work-queue model: GitHub issues/PRs + `agent:*` labels.
- Local session state (.claude/state/, gitignored): the claim and the verification stamp.
- Guard rules used by the PreToolUse hook.

Managed by agent-ops: `ao sync` overwrites this file. Python 3.9+, standard library only.
CLI:  python3 scripts/agent/agentkit.py {stamp|check-stamp|tree-hash|version}
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KIT_VERSION = "1.4.1"
API_TIMEOUT = int(os.environ.get("AGENTKIT_API_TIMEOUT", "60"))
STALE_WIP_HOURS = 24

# --------------------------------------------------------------------------- labels
# The workflow's state machine lives in GitHub labels (see docs/agents/README.md).
LABELS = [
    ("agent:ready", "0e8a16", "Approved: an agent may pick this up"),
    ("agent:now", "d93f0b", "Dispatch now: jumps the queue"),
    ("agent:wip", "fbca04", "Claimed by an agent session"),
    ("agent:blocked", "b60205", "Agent is waiting for a human answer"),
    ("agent:validate", "1d76db", "Draft PR: an independent agent checks it against the spec"),
    ("agent:review", "5319e7", "Agent opened a PR: waiting for human review"),
    ("agent:fix", "e99695", "PR: changes requested; an agent should address the review"),
    ("agent:proposed", "c5def5", "Suggested by an agent, or a spec to approve: a human decides"),
    ("agent:milestone", "0052cc", "Approved milestone under way: agents plan and build it, and you review one PR"),
    ("agent:spec", "bfd4f2", "Write a spec for a human to approve before anything is built"),
    ("human-only", "000000", "Agents must not work on this"),
    ("prio:p0", "b60205", "Drop everything"),
    ("prio:p1", "d93f0b", "High priority"),
    ("prio:p2", "fbca04", "Normal priority"),
    ("prio:p3", "c2e0c6", "Low priority / someday"),
    ("size:s", "ededed", "Under an hour of agent work"),
    ("size:m", "d4c5f9", "One focused session"),
    ("size:l", "8a63d2", "Too big for one session: split it"),
    ("type:feature", "a2eeef", "New capability"),
    ("type:bug", "d73a4a", "Something is broken"),
    ("type:chore", "fef2c0", "Maintenance, dependencies, tooling"),
    ("type:docs", "0075ca", "Documentation"),
    ("type:milestone", "0052cc", "A whole outcome: approve it once, review one PR at the end"),
    ("type:research", "f9d0c4", "Investigate and report; no code change expected"),
]
PRIO_RANK = {"prio:p0": 0, "prio:p1": 1, "prio:p2": 2, "prio:p3": 3}
DEFAULT_PRIO = 2
ACTIONABLE = {"fix": 0, "now": 1, "ready": 2}  # queue buckets, in order
STATES = ["validate", "fix", "now", "ready", "milestone", "wip", "blocked", "review", "spec", "proposed", "human-only"]
SPEC_LABELS = ("agent:spec", "agent:needs-plan")  # agent:needs-plan: the kit-1.2 name, still honoured


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_ts(s: str | None) -> dt.datetime | None:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def hours_since(s: str | None) -> float:
    t = parse_ts(s)
    return (now_utc() - t).total_seconds() / 3600 if t else 0.0


# --------------------------------------------------------------------------- shell / git
def run(cmd, cwd=None, env=None, check=True, timeout=120, input=None) -> str:
    p = subprocess.run(cmd, cwd=cwd, env=env, input=input, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}: {(p.stderr or p.stdout).strip()[:800]}")
    return p.stdout


def git(*args, cwd=None, check=True, env=None, timeout=120) -> str:
    try:
        return run(["git", *args], cwd=cwd, check=check, env=env, timeout=timeout).strip()
    except (OSError, subprocess.TimeoutExpired):
        if check:
            raise
        return ""


def repo_root(start=None) -> Path | None:
    out = git("rev-parse", "--show-toplevel", cwd=start or os.getcwd(), check=False)
    return Path(out) if out else None


_REMOTE_RE = re.compile(r"[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def repo_slug(cwd=None) -> str:
    if os.environ.get("AGENT_REPO"):
        return os.environ["AGENT_REPO"]
    url = git("remote", "get-url", "origin", cwd=cwd, check=False)
    m = _REMOTE_RE.search(url)
    if not m:
        raise RuntimeError(f"can't work out owner/repo from remote {url!r}; set AGENT_REPO=owner/repo")
    return f"{m.group(1)}/{m.group(2)}"


def current_branch(cwd=None) -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd, check=False)


def default_branch(cwd=None) -> str:
    out = git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", cwd=cwd, check=False)
    if out.startswith("origin/"):
        return out[len("origin/"):]
    for b in ("main", "master"):
        if git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{b}", cwd=cwd, check=False):
            return b
    return "main"


def session_link() -> str:
    """Link to the Claude Code session doing the work, when there is one."""
    sid = os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID", "")
    if sid.startswith("cse_"):
        return "https://claude.ai/code/session_" + sid[4:]
    return os.environ.get("AGENT_SESSION_URL", "")


# --------------------------------------------------------------------------- GitHub REST
class GitHubError(RuntimeError):
    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


def api(method: str, path: str, body=None, params: dict | None = None):
    path = path.lstrip("/")
    if params:
        path += ("&" if "?" in path else "?") + urllib.parse.urlencode(params)
    if shutil.which("gh") and not os.environ.get("AGENTKIT_NO_GH"):
        cmd = ["gh", "api", "-X", method, path]
        if body is not None:
            cmd += ["--input", "-"]
        try:
            p = subprocess.run(cmd, input=json.dumps(body) if body is not None else None,
                               capture_output=True, text=True, timeout=API_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise GitHubError(f"{method} {path}: timed out after {API_TIMEOUT}s")
        if p.returncode != 0:
            err = (p.stderr or p.stdout).strip()
            m = re.search(r"HTTP (\d{3})", err)
            raise GitHubError(f"{method} {path}: {err[:500]}", int(m.group(1)) if m else None)
        out = p.stdout.strip()
        return json.loads(out) if out else None
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GitHubError("no `gh` CLI on PATH and no GH_TOKEN/GITHUB_TOKEN set")
    req = urllib.request.Request(
        os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/") + "/" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "agent-kit"})
    try:
        with urllib.request.urlopen(req, timeout=API_TIMEOUT) as r:
            data = r.read()
            return json.loads(data) if data else None
    except urllib.error.HTTPError as e:
        raise GitHubError(f"{method} {path}: HTTP {e.code} {e.read().decode(errors='replace')[:300]}", e.code)
    except urllib.error.URLError as e:
        raise GitHubError(f"{method} {path}: {e.reason}")


def api_list(path: str, params: dict | None = None, limit: int = 1000) -> list:
    params = dict(params or {})
    params.setdefault("per_page", 100)
    out, page = [], 1
    while len(out) < limit:
        params["page"] = page
        batch = api("GET", path, params=params) or []
        if isinstance(batch, dict):  # e.g. {"check_runs": [...]}
            batch = next((v for v in batch.values() if isinstance(v, list)), [])
        out.extend(batch)
        if len(batch) < params["per_page"]:
            break
        page += 1
    return out[:limit]


def q(name: str) -> str:
    return urllib.parse.quote(name, safe="")


def add_labels(repo: str, number: int, labels) -> None:
    labels = [lb for lb in labels if lb]
    if labels:
        api("POST", f"repos/{repo}/issues/{number}/labels", {"labels": labels})


def remove_labels(repo: str, number: int, labels) -> None:
    for lb in labels:
        try:
            api("DELETE", f"repos/{repo}/issues/{number}/labels/{q(lb)}")
        except GitHubError as e:
            if e.status != 404:  # label wasn't there: fine
                raise


def comment(repo: str, number: int, body: str) -> dict:
    return api("POST", f"repos/{repo}/issues/{number}/comments", {"body": body})


def ensure_labels(repo: str, labels=LABELS) -> list[str]:
    have = {lb["name"]: lb for lb in api_list(f"repos/{repo}/labels")}
    done = []
    for name, color, desc in labels:
        cur = have.get(name)
        if cur is None:
            api("POST", f"repos/{repo}/labels", {"name": name, "color": color, "description": desc})
            done.append(f"created {name}")
        elif cur.get("color", "").lower() != color or (cur.get("description") or "") != desc:
            api("PATCH", f"repos/{repo}/labels/{q(name)}", {"new_name": name, "color": color, "description": desc})
            done.append(f"updated {name}")
    return done


# --------------------------------------------------------------------------- work queue
def classify(repo: str, raw: dict, weight: float = 1.0) -> dict:
    labels = sorted(lb["name"] for lb in raw.get("labels", []))
    ls = set(labels)
    kind = "pr" if "pull_request" in raw else "issue"
    prio = min((PRIO_RANK[lb] for lb in ls if lb in PRIO_RANK), default=DEFAULT_PRIO)
    if "human-only" in ls:
        state = "human-only"
    elif "agent:blocked" in ls:
        state = "blocked"
    elif "agent:wip" in ls:
        state = "wip"
    elif kind == "pr" and "agent:validate" in ls:
        state = "validate"
    elif kind == "pr" and "agent:fix" in ls:
        state = "fix"
    elif "agent:milestone" in ls:  # under way; agent:now and agent:ready only wake the runner
        state = "review" if "agent:review" in ls else "milestone"
    elif "agent:now" in ls:
        state = "now"
    elif "agent:ready" in ls:
        state = "ready"
    elif "agent:review" in ls:
        state = "review"
    elif ls & set(SPEC_LABELS):
        state = "spec"
    elif "agent:proposed" in ls:
        state = "proposed"
    else:
        state = "other"
    item = {
        "repo": repo, "number": raw["number"], "kind": kind, "title": raw.get("title", ""),
        "url": raw.get("html_url") or f"https://github.com/{repo}/issues/{raw['number']}",
        "labels": labels, "state": state, "prio": prio, "weight": weight,
        "created_at": raw.get("created_at"), "updated_at": raw.get("updated_at"),
        "author": (raw.get("user") or {}).get("login"), "comments": raw.get("comments", 0),
        "author_association": raw.get("author_association", ""), "body": raw.get("body") or "",
    }
    item["age_h"] = round(hours_since(item["created_at"]), 1)
    item["idle_h"] = round(hours_since(item["updated_at"]), 1)
    item["stale"] = state == "wip" and item["idle_h"] > STALE_WIP_HOURS
    return item


def review_issue(repo: str) -> dict | None:
    """The open roadmap and weekly review issue that `gh-agent review` keeps up to date, if there is one."""
    for r in api_list(f"repos/{repo}/issues", {"state": "open"}):
        if "pull_request" not in r and (r.get("body") or "").startswith(REVIEW_TAG):
            return r
    return None


def fetch_items(repo: str, weight: float = 1.0, include_other: bool = False) -> list[dict]:
    raw = api_list(f"repos/{repo}/issues", {"state": "open", "sort": "created", "direction": "asc"})
    items = [classify(repo, r, weight) for r in raw]
    return items if include_other else [i for i in items if i["state"] != "other"]


def _bucket(item: dict) -> int:
    if item["state"] in ACTIONABLE:
        return ACTIONABLE[item["state"]]
    return 3 if item.get("stale") else 9  # abandoned agent:wip (no update in 24h): resume it after fresh work


def sort_key(item: dict):
    return (_bucket(item), item["prio"], -float(item.get("weight") or 1), item.get("created_at") or "")


def build_queue(items: list[dict]) -> list[dict]:
    return sorted((i for i in items if _bucket(i) < 9), key=sort_key)


# --------------------------------------------------------------------------- specs and readiness
SPEC_TAG = "<!-- agent-spec -->"  # `gh-agent spec` starts every spec comment with it
VALIDATE_TAG = "<!-- agent-validate -->"  # the runner's verdict comments: VALIDATE_TAG + " pass" or " fail"
FAILED_TAG = "<!-- agent-run:failed -->"  # the runner's comment when a run ends without a hand-off
REVIEW_TAG = "<!-- agent-review -->"  # opens the body of the repo's one roadmap and weekly review issue
REVIEW_TITLE = "📍 Roadmap and weekly review"
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}
_CRITERIA_RE = re.compile(r"^#+\s*acceptance criteria\s*$(.*?)(?=^#+\s|\Z)", re.I | re.M | re.S)
_CHECKBOX_RE = re.compile(r"^[ \t]*[-*][ \t]*\[[ xX]\][ \t]*(?!AC\d+[:.)]?[ \t]*$)\S", re.M)  # "AC1:" alone is a placeholder


def is_bot(user: dict | None) -> bool:
    user = user or {}
    return user.get("type") == "Bot" or str(user.get("login", "")).endswith("[bot]")


def is_trusted(c: dict) -> bool:
    """Written by a collaborator or an app. On a public repo anyone can comment, tags and all."""
    return is_bot(c.get("user")) or c.get("author_association", "OWNER") in TRUSTED


def _latest(comments: list[dict], tag: str) -> dict | None:
    found = [c for c in comments if is_trusted(c) and (c.get("body") or "").lstrip().startswith(tag)]
    return found[-1] if found else None


def latest_spec(comments: list[dict]) -> dict | None:
    """The newest spec comment (posted with `gh-agent spec`), or None."""
    return _latest(comments, SPEC_TAG)


# --------------------------------------------------------------------------- milestones
# One issue, one branch, one PR. A person approves the outcome (agent:ready on a type:milestone issue, or
# agent:milestone on any); agents keep the plan in one comment and build it slice by slice.
MILESTONE_LABELS = ("type:milestone", "agent:milestone")
MILESTONE_APPROVALS = ("agent:milestone", "agent:ready", "agent:now")
PLAN_TAG = "<!-- agent-plan -->"  # `gh-agent checkpoint` keeps one plan comment per milestone, starting with it
ASK_TAG = "### 🤖 Question (work continues)"  # `gh-agent ask`
_MILESTONE_BRANCH_RE = re.compile(r"^claude/milestone-(\d+)-")
_SLICES_RE = re.compile(r"^#+\s*slices\b[^\n]*$(.*?)(?=^#+\s|\Z)", re.I | re.M | re.S)


def is_milestone(labels) -> bool:
    return bool(set(labels) & set(MILESTONE_LABELS))


def milestone_number(branch: str) -> int | None:
    """The milestone issue a branch belongs to (claude/milestone-12-web-app -> 12)."""
    m = _MILESTONE_BRANCH_RE.match(branch or "")
    return int(m.group(1)) if m else None


def latest_plan(comments: list[dict]) -> dict | None:
    return _latest(comments, PLAN_TAG)


def plan_progress(text: str) -> tuple[int, int]:
    """(slices done, slices in all) from the top-level checkboxes under the plan's "Slices" heading."""
    m = _SLICES_RE.search(text or "")
    boxes = re.findall(r"^[-*] \[([ xX])\] \S", m.group(1), re.M) if m else []
    return sum(b != " " for b in boxes), len(boxes)


def next_slice(text: str) -> str:
    """The first slice in the plan that isn't built yet; "" if there's none."""
    m = _SLICES_RE.search(text or "")
    line = re.search(r"^[-*] \[ \] (\S.*)$", m.group(1), re.M) if m else None
    return line.group(1).strip()[:120] if line else ""


def last_word_at(comments: list[dict]) -> str:
    """When a person last wrote on an item in their own words (not through gh-agent); "" if never."""
    return max((c.get("created_at") or "" for c in comments
                if is_trusted(c) and not is_bot(c.get("user")) and FOOTER_TAG not in (c.get("body") or "")), default="")


def is_answered(comments: list[dict]) -> bool:
    """True when a person has commented since the newest question that blocked the item."""
    asked = max((c.get("created_at") or "" for c in comments
                 if is_trusted(c) and (c.get("body") or "").startswith(BLOCK_HEADER)), default="")
    return bool(asked) and last_word_at(comments) > asked


def has_criteria(body: str) -> bool:
    """True when an issue body has an "Acceptance criteria" section with at least one filled-in checkbox
    (the Agent task form writes one)."""
    m = _CRITERIA_RE.search(body or "")
    return bool(m and _CHECKBOX_RE.search(m.group(1)))


def is_specified(body: str, comments: list[dict]) -> bool:
    """Definition of ready: an approved spec comment, or acceptance criteria in the issue itself."""
    return latest_spec(comments) is not None or has_criteria(body)


def last_human_label_at(events: list[dict], labels) -> str:
    """When a person (not a bot) last added one of `labels` (from the issue events API); "" if never."""
    times = [e.get("created_at") or "" for e in events
             if e.get("event") == "labeled" and (e.get("label") or {}).get("name") in labels and not is_bot(e.get("actor"))]
    return max(times, default="")


def count_tagged(comments: list[dict], tag: str, since: str = "") -> int:
    """Comments that start with `tag`, posted after `since` (an ISO time; "" = ever)."""
    return sum(1 for c in comments if (c.get("body") or "").lstrip().startswith(tag) and (c.get("created_at") or "") > since)


def ci_state(repo: str, sha: str) -> str:
    """success | failure | pending | none, combining check runs and commit statuses."""
    states = []
    for r in api_list(f"repos/{repo}/commits/{sha}/check-runs"):
        if r.get("status") != "completed":
            states.append("pending")
        elif r.get("conclusion") in ("success", "neutral", "skipped"):
            states.append("success")
        else:
            states.append("failure")
    st = api("GET", f"repos/{repo}/commits/{sha}/status") or {}
    if st.get("total_count"):
        states.append({"success": "success", "pending": "pending"}.get(st.get("state"), "failure"))
    if not states:
        return "none"
    return "failure" if "failure" in states else "pending" if "pending" in states else "success"


# --------------------------------------------------------------------------- agent trail on an item
FOOTER_TAG = "<!-- agent-kit -->"  # gh-agent puts it on every comment it writes
BLOCK_HEADER = "### 🤖 Blocked: needs a human"


def send_back(raw: dict) -> str:
    """How a person sends a blocked item back, as the footer of the block comment. A spec question goes back to the
    spec writer (agent:spec), never to agent:ready, which would build from an older spec."""
    names = {lb["name"] for lb in raw.get("labels", [])}
    if is_milestone(names):  # the issue, or its PR: `gh-agent checkpoint` labels it type:milestone
        return "_Answer in a comment here: work resumes by itself._"
    if "pull_request" in raw:
        how = "add `agent:fix`"
    elif names & set(SPEC_LABELS):
        how = "add `agent:spec` to get a new spec"
    else:
        how = "add `agent:ready` (or `agent:now`)"
    return f"_To send it back: answer here, remove `agent:blocked`, and {how}._"


SESSION_URL_RE = re.compile(r"https://claude\.ai/code/(session_[A-Za-z0-9]+)")  # the footer wraps it in _italics_


def trail_from(comments: list[dict], body: str = "") -> dict:
    """The newest agent session linked from an item, and its newest open question (a gh-agent block comment)."""
    session, question = "", ""
    for c in reversed(comments):
        text = c.get("body") or ""
        if FOOTER_TAG not in text:
            continue
        if not session:
            m = SESSION_URL_RE.search(text)
            session = m.group(0) if m else ""
        if not question and text.startswith(BLOCK_HEADER):
            question = text[len(BLOCK_HEADER):].split("\n_To send it back")[0].strip()
        if session and question:
            break
    if not session and FOOTER_TAG in (body or ""):
        m = SESSION_URL_RE.search(body)
        session = m.group(0) if m else ""
    sid = SESSION_URL_RE.search(session)
    return {"session_url": session, "session_id": sid.group(1) if sid else "", "question": question}


def agent_trail(repo: str, number: int, body: str = "") -> dict:
    return trail_from(api_list(f"repos/{repo}/issues/{number}/comments"), body)


# --------------------------------------------------------------------------- local state
def state_dir(root: Path) -> Path:
    d = Path(root) / ".claude" / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def load_claim(root: Path) -> dict | None:
    return read_json(state_dir(root) / "claim.json")


def save_claim(root: Path, claim: dict | None) -> None:
    p = state_dir(root) / "claim.json"
    if claim is None:
        p.unlink(missing_ok=True)
    else:
        write_json(p, claim)


# Docs-only edits don't invalidate a passing verification.
VERIFY_EXCLUDES = [":(exclude)*.md", ":(exclude)docs/**"]  # .claude/state/ is gitignored by the kit


def tree_hash(root: Path) -> str:
    """Hash of the working tree (tracked + untracked, honouring .gitignore), via a scratch index."""
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(td, "index"))
        git("read-tree", "HEAD", cwd=root, env=env, check=False)
        git("add", "-A", "--", ".", *VERIFY_EXCLUDES, cwd=root, env=env)
        return git("write-tree", cwd=root, env=env)


def write_stamp(root: Path, ok: bool = True) -> dict:
    stamp = {"tree": tree_hash(root), "ok": ok, "at": now_utc().isoformat(timespec="seconds")}
    write_json(state_dir(root) / "verify.json", stamp)
    return stamp


def stamp_is_current(root: Path) -> bool:
    s = read_json(state_dir(root) / "verify.json") or {}
    return bool(s.get("ok")) and s.get("tree") == tree_hash(root)


# --------------------------------------------------------------------------- guard
PROTECTED_BRANCHES = {"main", "master", "trunk", "production", "prod", "release", "gh-pages"}
_WRAPPERS = {"sudo", "command", "nohup", "time", "nice", "exec", "builtin", "stdbuf", "caffeinate"}
_SEG_SEPS = {";", "&&", "||", "|", "&", "(", ")", ";;", "|&", "\n", "{", "}"}
_HEREDOC_RE = re.compile(r"(<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2[^\n]*)\n.*?\n[ \t]*\3[ \t]*(?=\n|$)", re.S)

SECRET_PATH_RE = re.compile(
    r"(?:^|/)(?:"
    r"\.env(?:\.(?!example$|sample$|template$|dist$|defaults?$)[\w.-]+)?"
    r"|\.envrc|\.netrc|\.npmrc|\.pypirc|\.git-credentials"
    r"|id_(?:rsa|dsa|ecdsa|ed25519)"
    r"|[\w.-]+\.(?:pem|p12|pfx|key|keystore|jks|kdbx)"
    r"|credentials(?:\.json)?|service-account[\w.-]*\.json"
    r")$"
    r"|(?:^|/)(?:\.ssh|\.aws|\.gnupg|\.config/gh|\.config/hardhat-nodejs|\.docker|\.kube)(?:/|$)"
)
SECRET_VAR_RE = re.compile(r"\$\{?[A-Za-z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|PRIVATE_KEY|API_KEY|APIKEY|MNEMONIC|SEED_PHRASE)[A-Za-z0-9_]*\}?", re.I)
KIT_PATH_RE = re.compile(
    r"(?:^|/)(?:\.claude/(?:settings(?:\.local)?\.json$|hooks(?:/|$)|guard-patterns$|agent-kit\.json$)"
    r"|scripts/agent(?:/|$)|scripts/verify$|\.github/workflows(?:/|$))"
)
# The same files, at the repo's root: the live copies the guard and hooks run from. Never exempt.
LIVE_KIT_PATH_RE = re.compile(
    r"^(?:\.claude/(?:settings(?:\.local)?\.json$|hooks(?:/|$)|guard-patterns$|agent-kit\.json$)"
    r"|scripts/agent(?:/|$)|scripts/verify$|\.github/workflows(?:/|$))"
)
_SAFE_SECRET_CMDS = {"ls", "test", "[", "[[", "stat", "echo", "printf", "touch", "mkdir"}
_WRITE_ANY = {"rm", "chmod", "chown", "truncate", "tee", "shred", "unlink", "rmdir"}
_WRITE_LAST = {"cp", "mv", "ln", "install", "rsync", "scp"}
DEPLOY_RE = re.compile(
    r"^(?:(?:npm|pnpm|yarn|bun)\s+(?:\S+\s+)*?publish\b|twine\s+upload\b|cargo\s+publish\b|gem\s+push\b"
    r"|docker\s+(?:push|login)\b|vercel\b.*--prod\b|netlify\s+deploy\b.*--prod\b|(?:fly|flyctl)\s+deploy\b"
    r"|firebase\s+deploy\b|wrangler\s+(?:deploy|publish)\b|terraform\s+(?:apply|destroy)\b|pulumi\s+(?:up|destroy)\b"
    r"|kubectl\s+(?:apply|delete|create|replace|patch|rollout|scale)\b|helm\s+(?:install|upgrade|uninstall)\b"
    r"|(?:serverless|sls)\s+deploy\b|heroku\b|railway\s+up\b|supabase\s+(?:db\s+push|functions\s+deploy)\b)"
)
PIPE_SHELL_RE = re.compile(r"\b(?:curl|wget)\b[^|;&]*\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b")


def strip_heredocs(cmd: str) -> str:
    return _HEREDOC_RE.sub(lambda m: m.group(1), cmd)


def split_segments(cmd: str) -> list[list[str]]:
    cmd = strip_heredocs(cmd)
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()<>\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = ""
        toks = list(lex)
    except ValueError:
        toks = re.sub(r"(&&|\|\||[;|&\n])", r" \1 ", cmd).split()
    segs, cur = [], []
    for t in toks:
        if t in _SEG_SEPS or (t and set(t) <= set(";&|()\n") and t not in (">", ">>", "<", "<<")):
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    return [u or s for s in segs for u in [_unwrap(s)]]  # a bare `env` stays visible


def _unwrap(seg: list[str]) -> list[str]:
    """Drop leading wrappers (sudo, env VAR=x, timeout 5, ...) to find the real command."""
    i = 0
    while i < len(seg):
        t = seg[i]
        if t in _WRAPPERS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            i += 1
        elif t == "env":
            i += 1
            while i < len(seg) and (seg[i].startswith("-") or "=" in seg[i]):
                i += 1
        elif t in ("timeout", "gtimeout"):
            i += 1
            while i < len(seg) and (seg[i].startswith("-") or re.match(r"^\d", seg[i])):
                i += 1
        elif t in ("npx", "bunx") or (t in ("pnpm", "yarn") and i + 1 < len(seg) and seg[i + 1] == "dlx"):
            i += 2 if t in ("pnpm", "yarn") else 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 1
        else:
            break
    return seg[i:]


def _git_sub(seg: list[str]):
    i, cdir = 1, None
    while i < len(seg):
        t = seg[i]
        if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            if t == "-C" and i + 1 < len(seg):
                cdir = seg[i + 1]
            i += 2
            continue
        if t.startswith("-"):
            i += 1
            continue
        return t, seg[i + 1:], cdir
    return None, [], cdir


def kit_options(root) -> dict:
    """Per-project kit options, set in agent-ops' projects.json ("kit_options") and written by `ao sync`
    into .claude/agent-kit.json (a guardrail file agents can't edit)."""
    try:
        return dict(json.loads((Path(root) / ".claude" / "agent-kit.json").read_text()).get("options") or {})
    except (OSError, ValueError, TypeError):
        return {}


def _push_allowed_by_paths(cwd: str, dst: str, src: str) -> bool:
    """kit option allow_default_push: [globs]. A plain (fast-forward) push to the default branch is allowed
    when every file it changes matches one of the globs, e.g. a routine that commits generated digests.
    Anything we can't establish (no option, no origin ref, not a fast-forward) means no."""
    import fnmatch
    root = repo_root(cwd)
    globs = [g for g in (kit_options(root).get("allow_default_push") or []) if isinstance(g, str) and g] if root else []
    if not globs:
        return False
    base = f"refs/remotes/origin/{dst}"
    try:
        git("rev-parse", "--verify", "--quiet", base, cwd=cwd)
        git("merge-base", "--is-ancestor", base, src, cwd=cwd)
        changed = [f for f in git("diff", "--name-only", "--no-renames", f"{base}...{src}", cwd=cwd).splitlines() if f]
    except Exception:  # noqa: BLE001
        return False
    return bool(changed) and all(any(fnmatch.fnmatchcase(f, g) for g in globs) for f in changed)


def _check_push(args: list[str], cwd: str) -> str | None:
    opts = [a for a in args if a.startswith("-")]
    pos = [a for a in args if not a.startswith("-")]
    for o in opts:
        if o in ("--force", "-f") or (re.match(r"^-[a-zA-Z]+$", o) and "f" in o):
            return "No force pushes. If you must rewrite your own claude/ branch, use --force-with-lease."
        if o in ("--mirror", "--all", "--tags", "--prune"):
            return f"`git push {o}` touches refs beyond your branch; push only your claude/ branch."
    protected = PROTECTED_BRANCHES | {default_branch(cwd)}
    refspecs = pos[1:]
    if not refspecs:
        br = current_branch(cwd)
        if br in protected and not _push_allowed_by_paths(cwd, br, "HEAD"):
            return f"You're on `{br}`. Create a claude/<topic> branch, push that, and open a PR."
        return None
    for r in refspecs:
        if r.startswith("+"):
            return "No force pushes (+refspec)."
        dst = r.split(":", 1)[1] if ":" in r else r
        if dst in ("HEAD", "@", ""):
            dst = current_branch(cwd) if dst else dst
        dst = dst[len("refs/heads/"):] if dst.startswith("refs/heads/") else dst
        if dst.startswith("refs/tags/") or dst.startswith("v") and re.match(r"^v\d", dst):
            return "Pushing tags is for humans."
        src = r.split(":", 1)[0] if ":" in r else r
        src = "HEAD" if src in ("", "@") else src
        if dst in protected and not _push_allowed_by_paths(cwd, dst, src):
            return f"Pushing to `{dst}` is for humans: push a claude/ branch and open a PR."
    return None


def _check_gh(seg: list[str]) -> str | None:
    sub = seg[1:]
    head = " ".join(sub[:2])
    if head in ("pr merge", "repo delete", "repo edit", "release create", "release delete", "auth token") or sub[:1] in (["secret"], ["ruleset"], ["variable"]):
        return f"`gh {head}` is for humans."
    if sub[:1] == ["api"]:
        joined = " ".join(sub)
        m = re.search(r"(?:-X|--method)[ =]?(\w+)", joined)
        method = (m.group(1).upper() if m else ("POST" if re.search(r"(?:^|\s)(?:-f|-F|--field|--raw-field|--input)\b", joined) else "GET"))
        if re.search(r"pulls/\d+/merge\b", joined) and method != "GET":
            return "Merging PRs is for humans."
        if method != "GET" and re.search(r"/(?:actions/)?(?:secrets|variables)\b|/branches/[^/\s]+/protection|/rulesets\b|/collaborators\b|/keys\b|/hooks\b|/environments\b", joined):
            return "Changing repo security settings, secrets or collaborators is for humans."
        if method == "DELETE" and re.search(r"repos/[^/\s]+/[^/\s]+/?(?:\s|$)", joined + " "):
            return "Deleting repositories is for humans."
        if method in ("PATCH", "PUT") and re.search(r"repos/[^/\s]+/[^/\s]+/?(?:\s|$)", joined + " "):
            return "Changing repository settings is for humans."
    return None


def load_guard_patterns(paths) -> list[tuple[re.Pattern, str]]:
    """Each non-comment line of a guard-patterns file: <python regex>  [## reason]."""
    out, seen = [], set()
    for p in paths:
        try:
            lines = Path(p).read_text().splitlines()
        except OSError:
            continue
        for line in lines:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            rx, _, why = s.partition(" ## ")
            rx = rx.strip()
            if rx in seen:
                continue
            seen.add(rx)
            try:
                out.append((re.compile(rx), why.strip() or f"matches guard pattern {rx!r} ({p})"))
            except re.error as e:
                print(f"agent-kit: bad guard pattern in {p}: {rx!r}: {e}", file=sys.stderr)
    return out


def guard_pattern_files(project_dir: str | None, cwd: str | None) -> list[Path]:
    """This repo's patterns, the cwd's repo's, and sibling checkouts' (multi-repo sessions)."""
    files, dirs = [], []
    for d in (project_dir, cwd and str(repo_root(cwd) or "")):
        if d:
            dirs.append(Path(d))
    if project_dir:
        parent = Path(project_dir).resolve().parent
        try:
            dirs += [c for c in parent.iterdir() if (c / ".claude" / "guard-patterns").is_file()]
        except OSError:
            pass
    for d in dirs:
        f = d / ".claude" / "guard-patterns"
        if f.is_file() and f not in files:
            files.append(f)
    return files


def is_guardrail(path: str, cwd: str | None = None, root=None) -> bool:
    """True for a guardrail file. Kit option guard_exempt (["kit/", "stacks/"] in agent-ops) lists folders that
    hold copies of the kit's source, which agents may edit by PR; the repo's own live copies always stay guarded.
    Symlinks are resolved, so a link can't lead past the guard."""
    if not path:
        return False
    base_dir = root or os.environ.get("CLAUDE_PROJECT_DIR") or (repo_root(cwd) if cwd else None)
    if not base_dir:
        return bool(KIT_PATH_RE.search(path))
    base = os.path.realpath(str(base_dir))
    full = os.path.realpath(os.path.join(cwd or base, os.path.expanduser(path)))
    rel = os.path.relpath(full, base).replace(os.sep, "/")
    inside = not (rel == ".." or rel.startswith("../"))
    if inside and LIVE_KIT_PATH_RE.search(rel):
        return True
    if not (KIT_PATH_RE.search(path) or KIT_PATH_RE.search(full)):
        return False
    exempt = [str(e).strip("/") for e in kit_options(base).get("guard_exempt") or []]
    exempt = [e for e in exempt if e and not e.startswith(".") and ".." not in e.split("/")]
    return not (inside and any(rel == e or rel.startswith(e + "/") for e in exempt))


def check_bash(cmd: str, cwd: str, patterns=(), root=None) -> str | None:
    if PIPE_SHELL_RE.search(cmd):
        return "Don't pipe downloads into a shell."
    raw = strip_heredocs(cmd)
    for rx, why in patterns:
        if rx.search(raw):
            return why
    return _check_segments(split_segments(cmd), cwd, depth=0, root=root)


def _check_segments(segs, cwd: str, depth: int, root=None) -> str | None:
    for seg in segs:
        first = os.path.basename(seg[0])
        joined = " ".join(seg)
        if first in ("bash", "sh", "zsh", "dash") and "-c" in seg and depth < 2:
            i = seg.index("-c")
            if i + 1 < len(seg):
                r = _check_segments(split_segments(seg[i + 1]), cwd, depth + 1, root)
                if r:
                    return r
        if first == "eval" and depth < 2:
            r = _check_segments(split_segments(" ".join(seg[1:])), cwd, depth + 1, root)
            if r:
                return r
        if DEPLOY_RE.search(joined):
            return "Deploying and publishing are for humans."
        if first == "git":
            sub, args, cdir = _git_sub(seg)
            where = os.path.join(cwd, cdir) if cdir else cwd
            if sub == "push":
                r = _check_push(args, where)
                if r:
                    return r
            if sub == "add" and any(SECRET_PATH_RE.search(a) for a in args):
                return "Don't commit secret files."
            if sub in ("rm", "mv") and any(is_guardrail(a, where, root) for a in args) and not _self_edit_ok():
                return _KIT_MSG
        if first == "gh":
            r = _check_gh(seg)
            if r:
                return r
        if first == "rm" and any(re.match(r"^-[a-zA-Z]*[rR]", a) or a == "--recursive" for a in seg[1:]):
            if any(a in ("/", "/*", "~", "~/", "$HOME", "${HOME}", "/home", "/root", "..", "../") for a in seg[1:]):
                return "Refusing to delete /, the home folder or a parent folder."
        # secrets: reading files or dumping variables
        if first not in _SAFE_SECRET_CMDS and not (first == "git" and _git_sub(seg)[0] in ("check-ignore", "status", "ls-files")):
            for a in seg[1:]:
                if SECRET_PATH_RE.search(a.split("=", 1)[-1]):
                    return f"Don't read or move secret files ({a})."
        if first in (".", "source") and len(seg) > 1 and SECRET_PATH_RE.search(seg[1]):
            return "Don't load secret files into the shell."
        if (first in ("env", "printenv", "set", "export", "declare") and len(seg) == 1) or (first == "printenv" and any(SECRET_VAR_RE.search("$" + a) for a in seg[1:])):
            return "Don't dump environment variables: they can hold credentials."
        if first in ("echo", "printf", "cat") and SECRET_VAR_RE.search(joined):
            return "Don't print credential variables."
        # guardrail files
        if not _self_edit_ok():
            targets = []
            if first in _WRITE_ANY:
                targets = seg[1:]
            elif first in _WRITE_LAST and len(seg) > 1:
                targets = [seg[-1]]
            elif first in ("sed", "perl", "gsed") and any(a == "-i" or a.startswith("-i") or a.startswith("--in-place") or (a.startswith("-") and "i" in a and first == "perl") for a in seg[1:]):
                targets = seg[1:]
            for i, t in enumerate(seg):
                if t in (">", ">>", ">|", "&>", "&>>", "1>", "2>") and i + 1 < len(seg):
                    targets.append(seg[i + 1])
            if any(is_guardrail(t, cwd, root) for t in targets):
                return _KIT_MSG
    return None


_KIT_MSG = ("Guardrail files (.claude/settings*.json, .claude/hooks/, .claude/guard-patterns, scripts/agent/, "
            "scripts/verify, .github/workflows/) are changed by humans via agent-ops. Describe the change you need in the PR or ask.")


def _self_edit_ok() -> bool:
    return os.environ.get("AGENT_KIT_SELF_EDIT") == "1"


def check_path(path: str, writing: bool, cwd: str | None = None, root=None) -> str | None:
    if not path:
        return None
    if SECRET_PATH_RE.search(path):
        return f"Don't {'write' if writing else 'read'} secret files ({path})."
    if writing and is_guardrail(path, cwd, root) and not _self_edit_ok():
        return _KIT_MSG
    return None


def check_tool(tool: str, tool_input: dict, cwd: str, project_dir: str | None) -> str | None:
    """Return a reason to block this tool call, or None."""
    if os.environ.get("AGENT_KIT_GUARD") == "off":
        return None
    if tool == "Bash":
        pats = load_guard_patterns(guard_pattern_files(project_dir, cwd))
        return check_bash(tool_input.get("command", ""), cwd, pats, root=project_dir)
    if tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        return check_path(path, writing=tool != "Read", cwd=cwd, root=project_dir)
    return None


# --------------------------------------------------------------------------- CLI
def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "version"
    root = repo_root() or Path.cwd()
    if cmd == "stamp":
        s = write_stamp(root)
        print(f"verify stamp written for tree {s['tree'][:12]}")
    elif cmd == "check-stamp":
        ok = stamp_is_current(root)
        print("current" if ok else "stale")
        return 0 if ok else 1
    elif cmd == "tree-hash":
        print(tree_hash(root))
    elif cmd == "version":
        print(KIT_VERSION)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
