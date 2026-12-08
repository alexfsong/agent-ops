#!/usr/bin/env python3
"""agent-ops bridge: the GitHub side of the dashboard, plus phone alerts.

1. Prometheus exporter (GET /metrics): the agent work queue for every project in projects.json:
   items by state, an info series per item (title + link, for Grafana tables), PR CI states,
   merged PRs (7 days), stale work.
2. Event notifications to ntfy: when an item becomes blocked, a PR is ready for review, CI fails on an
   agent PR, work goes stale, an agent proposes an issue, or a PR merges. The bridge diffs each refresh
   against the previous one (state kept in /data) and sends one message per change, with a link.
3. Alert relay (POST /alert): accepts Grafana webhook alerts and forwards them to ntfy, formatted.

Reuses agent-ops' own code (bin/ao + agentkit), mounted read-only at /agent-ops.
Env: GH_TOKEN (fine-grained, read-only: Issues, Pull requests, Checks, Commit statuses, Metadata),
     NTFY_URL (topic URL), NTFY_TOKEN (optional), REFRESH_SECONDS (default 300), PORT (default 9101).
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import sys
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AO_DIR = Path(os.environ.get("AO_DIR", "/agent-ops"))
sys.path.insert(0, str(AO_DIR / "kit" / "managed" / "scripts" / "agent"))
_loader = importlib.machinery.SourceFileLoader("ao", str(AO_DIR / "bin" / "ao"))
ao = importlib.util.module_from_spec(importlib.util.spec_from_loader("ao", _loader))
_loader.exec_module(ao)
ak = ao.ak

REFRESH = int(os.environ.get("REFRESH_SECONDS", "300"))
STATE_FILE = Path(os.environ.get("STATE_FILE", "/data/bridge-state.json"))
NTFY_URL = os.environ.get("NTFY_URL", "")
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "")
_metrics = {"text": "# no data yet\n", "lock": threading.Lock()}


# --------------------------------------------------------------------------- ntfy
def ntfy(title: str, message: str, priority: str = "default", tags: str = "robot", click: str | None = None) -> bool:
    if not NTFY_URL:
        print(f"[ntfy disabled] {title}: {message[:120]}", flush=True)
        return False
    headers = {"Title": title, "Priority": priority, "Tags": tags}
    if click:
        headers["Click"] = click
    if os.environ.get("NTFY_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
    # HTTP headers must be latin-1: use ntfy's RFC 2047 support for anything else
    for k in ("Title",):
        try:
            headers[k].encode("latin-1")
        except UnicodeEncodeError:
            import base64
            headers[k] = "=?UTF-8?B?" + base64.b64encode(headers[k].encode()).decode() + "?="
    try:
        req = urllib.request.Request(NTFY_URL, data=message.encode()[:4000], headers=headers, method="POST")
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"ntfy error: {e}", flush=True)
        return False


# --------------------------------------------------------------------------- metrics
def _esc(v) -> str:
    return str(v).replace("\\", "\\\\").replace("\n", " ").replace('"', '\\"')


def render(cfg: dict, items: list[dict], prs: dict, errors: list[str], took: float) -> str:
    out: list[str] = []

    def metric(name, help_, samples, typ="gauge"):
        out.append(f"# HELP {name} {help_}")
        out.append(f"# TYPE {name} {typ}")
        for labels, value in samples:
            lab = ",".join(f'{k}="{_esc(v)}"' for k, v in labels.items())
            out.append(f"{name}{{{lab}}} {value}")

    ps = ao.projects(cfg)
    states = ak.STATES
    metric("agent_items", "Open agent items by state", [
        ({"project": p["name"], "repo": p["repo"], "state": s},
         sum(1 for i in items if i["project"] == p["name"] and i["state"] == s)) for p in ps for s in states])
    queue = ak.build_queue(items)
    metric("agent_queue_depth", "Items an agent would pick up now", [
        ({"project": p["name"]}, sum(1 for i in queue if i["project"] == p["name"])) for p in ps])
    metric("agent_items_stale", "agent:wip items with no update for 24h+", [
        ({"project": p["name"]}, sum(1 for i in items if i["project"] == p["name"] and i.get("stale"))) for p in ps])
    rank = {(i["project"], i["number"]): n for n, i in enumerate(queue, 1)}
    metric("agent_item_info", "One series per open agent item (value = hours since last update)", [
        ({"project": i["project"], "number": i["number"], "kind": i["kind"], "state": i["state"], "prio": f"p{i['prio']}",
          "title": i["title"][:120], "url": i["url"], "queue_rank": rank.get((i["project"], i["number"]), 0)}, i["idle_h"])
        for i in items])
    ci_samples, merged_samples, pr_info = [], [], []
    for p in ps:
        pr = prs.get(p["name"], {"open": [], "merged_7d": []})
        for ci in ("success", "failure", "pending", "none"):
            ci_samples.append(({"project": p["name"], "ci": ci}, sum(1 for x in pr["open"] if x["ci"] == ci)))
        merged_samples.append(({"project": p["name"]}, len(pr["merged_7d"])))
        pr_info += [({"project": p["name"], "number": x["number"], "title": x["title"][:120], "url": x["url"], "ci": x["ci"],
                      "branch": x["branch"]}, x["idle_h"]) for x in pr["open"]]
    metric("agent_prs_open", "Open agent PRs (claude/* branches or agent:* labels) by CI state", ci_samples)
    metric("agent_pr_info", "One series per open agent PR (value = hours since last update)", pr_info)
    metric("agent_prs_merged_7d", "Agent PRs merged in the last 7 days", merged_samples)
    metric("agent_project_weight", "Project weight from projects.json", [({"project": p["name"]}, p["weight"]) for p in ps])
    metric("agent_exporter_errors", "Projects that failed to refresh", [({}, len(errors))])
    metric("agent_exporter_up", "1 if the last refresh reached GitHub", [({}, 0 if errors and len(errors) == len(ps) else 1)])
    metric("agent_exporter_last_refresh_timestamp_seconds", "Unix time of the last refresh", [({}, int(time.time()))])
    metric("agent_exporter_refresh_duration_seconds", "How long the last refresh took", [({}, round(took, 2))])
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- change events
def snapshot(items: list[dict], prs: dict) -> dict:
    snap = {"items": {f"{i['project']}#{i['number']}": {"state": i["state"], "stale": i.get("stale", False), "title": i["title"],
                                                        "url": i["url"], "kind": i["kind"]} for i in items},
            "prs": {}, "merged": []}
    for proj, v in prs.items():
        for x in v["open"]:
            snap["prs"][f"{proj}#{x['number']}"] = {"ci": x["ci"], "title": x["title"], "url": x["url"]}
        snap["merged"] += [f"{proj}#{x['number']}" for x in v["merged_7d"]]
    return snap


def diff_events(old: dict, new: dict) -> list[dict]:
    """Messages for changes between two snapshots. An empty `old` (first run) produces none."""
    if not old:
        return []
    ev = []
    for key, it in new["items"].items():
        before = old["items"].get(key, {})
        if it["state"] != before.get("state"):
            msg = {"blocked": ("⛔ needs your answer", "high", "no_entry"),
                   "review": ("👀 PR ready for review", "default", "eyes"),
                   "proposed": ("💡 agent proposed an issue", "low", "bulb"),
                   "fix": None, "wip": None}.get(it["state"])
            if it["state"] == "wip" and before.get("state") in ("ready", "now", "fix"):
                msg = ("🏗️ agent started", "min", "construction")
            if msg:
                ev.append({"title": f"{key} {msg[0]}", "message": it["title"], "priority": msg[1], "tags": msg[2], "click": it["url"]})
        if it.get("stale") and not before.get("stale"):
            ev.append({"title": f"{key} ⚠️ agent work went stale", "message": f"{it['title']}\nNo update for 24h: the run may have died.",
                       "priority": "high", "tags": "warning", "click": it["url"]})
    for key, pr in new["prs"].items():
        if pr["ci"] == "failure" and old["prs"].get(key, {}).get("ci") != "failure":
            ev.append({"title": f"{key} ❌ CI failing on agent PR", "message": pr["title"], "priority": "high", "tags": "x", "click": pr["url"]})
    for key in set(new["merged"]) - set(old.get("merged", [])):
        ev.append({"title": f"{key} ✅ merged", "message": "Shipped.", "priority": "min", "tags": "white_check_mark", "click": None})
    return ev


# --------------------------------------------------------------------------- loop
def refresh_once() -> None:
    cfg = ao.load_config()
    t0 = time.time()
    items, prs, errors = ao.gather(ao.projects(cfg), with_prs=True)
    for e in errors:
        print(f"refresh error: {e}", flush=True)
    with _metrics["lock"]:
        _metrics["text"] = render(cfg, items, prs, errors, time.time() - t0)
    if errors and not items:
        return  # don't diff against an empty snapshot: it would re-announce everything later
    new = snapshot(items, prs)
    old = ak.read_json(STATE_FILE) or {}
    for e in diff_events(old, new):
        ntfy(e["title"], e["message"], e["priority"], e["tags"], e["click"] or DASHBOARD_URL or None)
    ak.write_json(STATE_FILE, new)


def loop() -> None:
    while True:
        try:
            refresh_once()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        time.sleep(REFRESH)


# --------------------------------------------------------------------------- HTTP
def format_grafana(payload: dict) -> dict:
    status = payload.get("status", "firing")
    alerts = payload.get("alerts", [])
    name = (payload.get("commonLabels") or {}).get("alertname") or (alerts[0]["labels"].get("alertname") if alerts else "alert")
    lines = []
    for a in alerts[:10]:
        ann = a.get("annotations") or {}
        lines.append(("✅ " if a.get("status") == "resolved" else "• ") + (ann.get("summary") or ann.get("description") or a["labels"].get("alertname", "")))
    sev = (payload.get("commonLabels") or {}).get("severity", "warning")
    return {"title": ("Resolved: " if status == "resolved" else "🔥 ") + name, "message": "\n".join(lines) or payload.get("message", ""),
            "priority": "default" if status == "resolved" else ("urgent" if sev == "critical" else "high"),
            "tags": "white_check_mark" if status == "resolved" else "rotating_light",
            "click": (alerts[0].get("generatorURL") if alerts else None) or payload.get("externalURL")}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: str, ctype="text/plain; version=0.0.4"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/metrics"):
            with _metrics["lock"]:
                self._send(200, _metrics["text"])
        elif self.path.startswith("/healthz"):
            self._send(200, "ok\n")
        else:
            self._send(404, "try /metrics\n")

    def do_POST(self):
        if not self.path.startswith("/alert"):
            return self._send(404, "POST /alert\n")
        try:
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            m = format_grafana(payload)
            ok = ntfy(m["title"], m["message"], m["priority"], m["tags"], m["click"])
            self._send(200 if ok or not NTFY_URL else 502, "forwarded\n" if ok else "not forwarded\n")
        except Exception as e:  # noqa: BLE001
            self._send(400, f"bad payload: {e}\n")

    def log_message(self, fmt, *args):
        if "/metrics" not in (args[0] if args else ""):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main():
    if "--once" in sys.argv:
        refresh_once()
        print(_metrics["text"])
        return
    threading.Thread(target=loop, daemon=True).start()
    port = int(os.environ.get("PORT", "9101"))
    print(f"bridge listening on :{port} (refresh every {REFRESH}s, ntfy {'on' if NTFY_URL else 'off'})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
