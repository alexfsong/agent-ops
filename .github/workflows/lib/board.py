#!/usr/bin/env python3
"""agent-board: mirror every open agent:* issue and PR of the active projects into one GitHub Project.

Runs in agent-ops' `agent-board` workflow with AGENT_OPS_TOKEN, a classic token with the `project` and `repo` scopes:
user-owned Projects can't be reached with GITHUB_TOKEN or a fine-grained token. It finds the token owner's project
named $AGENT_BOARD_TITLE ("Agents"), creating it if needed, plus its single-select field "Agent", then:
- adds each open agent item, and sets its Agent column from the item's labels (the same states as `ao queue`);
- archives items it put there whose issue or PR closed or lost its agent:* labels.
Items added by hand (no Agent value) are left alone. This file sits under .github/workflows/ so the guard protects it:
it holds a token with write access to every repo.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "agent"))
import agentkit as ak  # noqa: E402

FIELD = "Agent"
# state -> (option name, colour, description), in the order the board's columns read best
OPTIONS = [
    ("review", "👀 Review & merge", "GREEN", "Validated against its spec; yours to review and merge"),
    ("blocked", "⛔ Needs you", "RED", "An agent asked a question or gave up"),
    ("proposed", "📝 Approve spec", "YELLOW", "A spec or proposal waits for agent:ready"),
    ("human-only", "🙋 Human only", "PINK", "Labeled human-only"),
    ("validate", "🧪 Validating", "PURPLE", "The independent validator is checking it"),
    ("fix", "🔧 Fixing", "ORANGE", "Sent back to the builder after validation"),
    ("milestone", "🗺️ Milestone under way", "BLUE", "Approved; agents build it in slices and you get one PR"),
    ("wip", "🤖 Agent working", "BLUE", "An agent is on it now"),
    ("now", "⏩ Next", "BLUE", "Jumps the queue"),
    ("ready", "📋 Queued", "GRAY", "Approved, waiting for the runner"),
    ("spec", "✏️ Writing spec", "GRAY", "An agent writes the spec"),
]
OPTION_NAME = {s: name for s, name, _, _ in OPTIONS}


def gql(query: str, **variables):
    out = ak.api("POST", "graphql", {"query": query, "variables": variables})
    if out and out.get("errors"):
        raise ak.GitHubError("graphql: " + json.dumps(out["errors"])[:500])
    return (out or {}).get("data") or {}


def plan(items: list[dict], existing: dict) -> dict:
    """What to change. items: open agent items ({node_id, state, ...}); existing: content node id ->
    {item_id, option (name or None), archived}. Returns {"add": [...], "set": [(item, option)], "archive": [...],
    "unarchive": [...]} where add/set entries are the items and archive/unarchive are project item ids."""
    want = {i["node_id"]: i for i in items if i["state"] in OPTION_NAME}
    out = {"add": [], "set": [], "archive": [], "unarchive": []}
    for node, item in want.items():
        option = OPTION_NAME[item["state"]]
        have = existing.get(node)
        if not have:
            out["add"].append(item)
            out["set"].append((item, option))
            continue
        if have["archived"]:
            out["unarchive"].append(have["item_id"])
        if have["option"] != option:
            out["set"].append((item, option))
    for node, have in existing.items():
        if node not in want and have["option"] and not have["archived"]:
            out["archive"].append(have["item_id"])  # ours (it has an Agent value) and no longer an open agent item
    return out


def open_items(repos: list[str]) -> list[dict]:
    items = []
    for repo in repos:
        for raw in ak.api_list(f"repos/{repo}/issues", {"state": "open"}):
            item = ak.classify(repo, raw)
            if item["state"] != "other":
                item["node_id"] = raw["node_id"]
                items.append(item)
    return items


PROJECT_FIELDS = """id number url title
  fields(first: 50) { nodes { ... on ProjectV2SingleSelectField { id name options { id name } } } }"""


def find_or_create_project(title: str) -> dict:
    data = gql("query { viewer { id login projectsV2(first: 100) { nodes { " + PROJECT_FIELDS + " } } } }")
    viewer = data["viewer"]
    for p in viewer["projectsV2"]["nodes"]:
        if p and p["title"] == title:
            return p
    made = gql("mutation($owner: ID!, $title: String!) { createProjectV2(input: {ownerId: $owner, title: $title}) "
               "{ projectV2 { " + PROJECT_FIELDS + " } } }", owner=viewer["id"], title=title)
    print(f"agent-board: created the project {title!r}")
    return made["createProjectV2"]["projectV2"]


def ensure_field(project: dict) -> dict:
    """The Agent field, with every option. Returns {"id": ..., "options": {name: id}}."""
    options = [{"name": name, "color": colour, "description": desc} for _, name, colour, desc in OPTIONS]
    field = next((f for f in project["fields"]["nodes"] if f and f.get("name") == FIELD), None)
    if field is None:
        made = gql("mutation($p: ID!, $o: [ProjectV2SingleSelectFieldOptionInput!]) { createProjectV2Field(input: "
                   "{projectId: $p, dataType: SINGLE_SELECT, name: \"" + FIELD + "\", singleSelectOptions: $o}) "
                   "{ projectV2Field { ... on ProjectV2SingleSelectField { id name options { id name } } } } }",
                   p=project["id"], o=options)
        field = made["createProjectV2Field"]["projectV2Field"]
    elif {o["name"] for o in field["options"]} != {o["name"] for o in options}:
        # keeps nothing of the old options' values; the next lines set every item again
        made = gql("mutation($f: ID!, $o: [ProjectV2SingleSelectFieldOptionInput!]) { updateProjectV2Field(input: "
                   "{fieldId: $f, singleSelectOptions: $o}) { projectV2Field { ... on ProjectV2SingleSelectField "
                   "{ id name options { id name } } } } }", f=field["id"], o=options)
        field = made["updateProjectV2Field"]["projectV2Field"]
    return {"id": field["id"], "options": {o["name"]: o["id"] for o in field["options"]}}


def existing_items(project_id: str) -> dict:
    out, after = {}, None
    while True:
        data = gql("query($p: ID!, $after: String) { node(id: $p) { ... on ProjectV2 { items(first: 100, after: $after) "
                   "{ pageInfo { hasNextPage endCursor } nodes { id isArchived content { ... on Issue { id } "
                   "... on PullRequest { id } } fieldValueByName(name: \"" + FIELD + "\") { "
                   "... on ProjectV2ItemFieldSingleSelectValue { name } } } } } } }", p=project_id, after=after)
        page = data["node"]["items"]
        for n in page["nodes"]:
            content = (n.get("content") or {}).get("id")
            if content:
                out[content] = {"item_id": n["id"], "archived": n["isArchived"],
                                "option": (n.get("fieldValueByName") or {}).get("name")}
        if not page["pageInfo"]["hasNextPage"]:
            return out
        after = page["pageInfo"]["endCursor"]


def apply(project: dict, field: dict, changes: dict) -> None:
    pid = project["id"]
    ids = {}
    for item in changes["add"]:
        made = gql("mutation($p: ID!, $c: ID!) { addProjectV2ItemById(input: {projectId: $p, contentId: $c}) "
                   "{ item { id } } }", p=pid, c=item["node_id"])
        ids[item["node_id"]] = made["addProjectV2ItemById"]["item"]["id"]
    for item_id in changes["unarchive"]:
        gql("mutation($p: ID!, $i: ID!) { unarchiveProjectV2Item(input: {projectId: $p, itemId: $i}) "
            "{ item { id } } }", p=pid, i=item_id)
    for item, option in changes["set"]:
        item_id = ids.get(item["node_id"]) or item["item_id"]
        gql("mutation($p: ID!, $i: ID!, $f: ID!, $o: String!) { updateProjectV2ItemFieldValue(input: {projectId: $p, "
            "itemId: $i, fieldId: $f, value: {singleSelectOptionId: $o}}) { projectV2Item { id } } }",
            p=pid, i=item_id, f=field["id"], o=field["options"][option])
    for item_id in changes["archive"]:
        gql("mutation($p: ID!, $i: ID!) { archiveProjectV2Item(input: {projectId: $p, itemId: $i}) "
            "{ item { id } } }", p=pid, i=item_id)


def main() -> int:
    cfg = json.loads((ROOT / "projects.json").read_text())
    repos = [p["repo"] for p in cfg["projects"] if p.get("status", "active") == "active"]
    project = find_or_create_project(os.environ.get("AGENT_BOARD_TITLE") or "Agents")
    field = ensure_field(project)
    existing = existing_items(project["id"])
    items = open_items(repos)
    changes = plan(items, existing)
    for item, _ in changes["set"]:  # items already on the board carry their project item id
        item.setdefault("item_id", (existing.get(item["node_id"]) or {}).get("item_id"))
    apply(project, field, changes)
    line = (f"agent-board: {len(items)} open agent item(s) across {len(repos)} repo(s); added {len(changes['add'])}, "
            f"moved {len(changes['set']) - len(changes['add'])}, archived {len(changes['archive'])} · {project['url']}")
    print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(line + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ak.GitHubError as e:
        sys.exit(f"agent-board: {e}")
