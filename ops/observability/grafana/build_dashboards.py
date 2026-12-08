#!/usr/bin/env python3
"""Generate the Grafana dashboards (JSON) from code, so they stay reviewable.

  python3 ops/observability/grafana/build_dashboards.py   → grafana/dashboards/*.json

Colors: the validated dark-mode categorical steps (Grafana's default theme is dark), assigned to fixed
entities (a model or token type keeps its color whatever the filter), and the reserved status palette
only for state tiles, which always say in words what the color means.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "dashboards"
PROM = {"type": "prometheus", "uid": "prom"}
LOKI = {"type": "loki", "uid": "loki"}
S1, S2, S3, S4 = "#338ced", "#e76624", "#00a888", "#d28e05"  # categorical slots 1–4 (dark), validated
GOOD, WARN, CRIT = "#0aac23", "#fbb315", "#dc3c3d"            # status: good / warning / critical
NAME = lambda m: f'{{__name__=~"claude_code_{m}.*"}}'  # prefix match: works with or without unit/_total suffixes


class Grid:
    def __init__(self):
        self.x = self.y = self.row_h = 0
        self.panels, self.next_id = [], 1

    def add(self, panel, w, h):
        if self.x + w > 24:
            self.x, self.y, self.row_h = 0, self.y + self.row_h, 0
        panel.update(id=self.next_id, gridPos={"x": self.x, "y": self.y, "w": w, "h": h})
        self.next_id += 1
        self.x += w
        self.row_h = max(self.row_h, h)
        self.panels.append(panel)

    def row(self, title):
        if self.x:
            self.x, self.y = 0, self.y + self.row_h
        self.panels.append({"type": "row", "title": title, "id": self.next_id, "collapsed": False,
                            "gridPos": {"x": 0, "y": self.y, "w": 24, "h": 1}, "panels": []})
        self.next_id += 1
        self.y += 1
        self.row_h = 0


def target(expr, legend="", instant=False, fmt="time_series", ref="A", interval=None):
    t = {"datasource": PROM, "expr": expr, "refId": ref, "legendFormat": legend, "format": fmt}
    if interval:
        t["interval"] = interval
    t.update({"instant": True, "range": False} if instant else {"range": True, "instant": False})
    return t


def stat(title, expr, unit="short", desc="", status=None, decimals=None, link=None):
    """status=None: neutral tile. status=(warn_at, crit_at): status colors with thresholds."""
    if status:
        steps = [{"color": GOOD, "value": None}]
        if status[0] is not None:
            steps.append({"color": WARN, "value": status[0]})
        if status[1] is not None:
            steps.append({"color": CRIT, "value": status[1]})
        color = {"mode": "thresholds"}
    else:
        steps, color = [{"color": "text", "value": None}], {"mode": "fixed", "fixedColor": "text"}
    p = {"type": "stat", "title": title, "description": desc, "datasource": PROM,
         "targets": [target(expr, instant=True)],
         "fieldConfig": {"defaults": {"unit": unit, "color": color, "thresholds": {"mode": "absolute", "steps": steps},
                                      "noValue": "0", **({"decimals": decimals} if decimals is not None else {}),
                                      **({"links": [{"title": link[0], "url": link[1]}]} if link else {})}, "overrides": []},
         "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "value" if status else "none",
                     "graphMode": "none", "textMode": "value", "justifyMode": "center", "wideLayout": True}}
    return p


def color_overrides(mapping):
    return [{"matcher": {"id": "byRegexp", "options": rx}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": c}}]}
            for rx, c in mapping]


def timeseries(title, targets, unit="short", desc="", stack=False, bars=False, overrides=(), decimals=None):
    custom = {"lineWidth": 2, "fillOpacity": 70 if bars else (25 if stack else 0), "drawStyle": "bars" if bars else "line",
              "showPoints": "never", "pointSize": 8, "spanNulls": True, "axisSoftMin": 0, "gradientMode": "none",
              "stacking": {"mode": "normal" if stack else "none", "group": "A"}, "barAlignment": 0,
              "axisBorderShow": False, "lineInterpolation": "smooth" if not bars else "linear"}
    return {"type": "timeseries", "title": title, "description": desc, "datasource": PROM, "targets": targets,
            "fieldConfig": {"defaults": {"unit": unit, "custom": custom, "color": {"mode": "palette-classic"},
                                         **({"decimals": decimals} if decimals is not None else {})},
                            "overrides": color_overrides(overrides)},
            "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def table(title, targets, columns, desc="", sort=None, link_col="Title", hide=()):
    """columns: {source_field: display_name}; everything else is hidden. `url` powers the link on link_col."""
    order = {name: i for i, name in enumerate(columns)}
    exclude = {f: True for f in ("Time", "__name__", "job", "instance", "repo") + tuple(hide)}
    overrides = [{"matcher": {"id": "byName", "options": "url"}, "properties": [{"id": "custom.hidden", "value": True}]},
                 {"matcher": {"id": "byName", "options": link_col},
                  "properties": [{"id": "links", "value": [{"title": "Open on GitHub", "url": "${__data.fields.url}", "targetBlank": True}]}]},
                 {"matcher": {"id": "byName", "options": "Idle"}, "properties": [{"id": "unit", "value": "h"}, {"id": "decimals", "value": 0},
                                                                                  {"id": "custom.width", "value": 90}]},
                 {"matcher": {"id": "byName", "options": "Project"}, "properties": [{"id": "custom.width", "value": 140}]},
                 {"matcher": {"id": "byName", "options": "#"}, "properties": [{"id": "custom.width", "value": 70}]}]
    return {"type": "table", "title": title, "description": desc, "datasource": PROM, "targets": targets,
            "transformations": [{"id": "merge", "options": {}},
                                {"id": "organize", "options": {"excludeByName": exclude, "indexByName": order,
                                                               "renameByName": dict(columns, url="url")}}],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}, "filterable": False}}, "overrides": overrides},
            "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False},
                        **({"sortBy": [{"displayName": sort[0], "desc": sort[1]}]} if sort else {})}}


def dashboard(uid, title, grid, desc, tags, variables=(), refresh="5m", time_from="now-7d", links=()):
    return {"uid": uid, "title": title, "description": desc, "tags": tags, "editable": False, "graphTooltip": 1,
            "timezone": "browser", "schemaVersion": 39, "version": 1, "refresh": refresh,
            "time": {"from": time_from, "to": "now"}, "panels": grid.panels,
            "templating": {"list": list(variables)}, "annotations": {"list": []},
            "links": [{"title": t, "url": u, "type": "link", "icon": "dashboard"} for t, u in links]}


def var(name, label, query, include_all=True):
    return {"type": "query", "name": name, "label": label, "datasource": PROM, "query": {"query": query, "refId": "v"},
            "definition": query, "refresh": 2, "includeAll": include_all, "multi": True, "allValue": ".*",
            "current": {"selected": True, "text": "All", "value": "$__all"}, "sort": 1}


# --------------------------------------------------------------------------- Agent cockpit
def cockpit():
    g = Grid()
    P = 'project=~"$project"'
    g.row("Right now")
    for title, expr, status, desc in [
        ("Ready to pick up", f'sum(agent_queue_depth{{{P}}})', None, "Approved items (agent:ready / agent:now / agent:fix PRs) an agent would take next"),
        ("In progress", f'sum(agent_items{{{P},state="wip"}})', None, "Claimed by an agent session"),
        ("Blocked on you", f'sum(agent_items{{{P},state="blocked"}})', (None, 1), "An agent asked a question on the issue"),
        ("Stale work", f'sum(agent_items_stale{{{P}}})', (1, None), "agent:wip with no update for 24h+: the run probably died"),
        ("Awaiting your review", f'sum(agent_items{{{P},state=~"review|fix"}}) or vector(0)', None, "Agent PRs open for review (or being fixed)"),
        ("Proposals to triage", f'sum(agent_items{{{P},state=~"proposed|needs-plan"}})', None, "Agent-suggested issues: approve with agent:ready, or close"),
    ]:
        g.add(stat(title, expr, desc=desc, status=status), 4, 4)
    g.add(table("Needs you", [target(f'agent_item_info{{{P},state=~"blocked|proposed|needs-plan"}} or agent_item_info{{{P},state="wip"}} > 24',
                                     instant=True, fmt="table")],
                {"project": "Project", "number": "#", "state": "State", "title": "Title", "Value": "Idle"},
                desc="Blocked questions, proposals to triage, plans to approve and stale work. Click a title to open it.",
                sort=("Idle", True), hide=("kind", "prio", "queue_rank")), 14, 9)
    g.add(table("PRs awaiting review", [target(f'agent_pr_info{{{P}}}', instant=True, fmt="table")],
                {"project": "Project", "number": "#", "ci": "CI", "title": "Title", "Value": "Idle"},
                desc="Open agent PRs (claude/* branches or agent:* labels) with CI state. Merging is always yours.",
                sort=("Idle", True), hide=("branch",)), 10, 9)
    g.add(table("Up next (agent pick order)", [target(f'agent_item_info{{{P}}} and on(project, number) (agent_item_info{{{P},queue_rank!="0"}})',
                                                      instant=True, fmt="table")],
                {"queue_rank": "Order", "project": "Project", "number": "#", "state": "State", "prio": "Priority", "title": "Title"},
                desc="What the next scheduled runs will take, in order: agent:fix PRs, then agent:now, then agent:ready by priority and age.",
                sort=("Order", False), hide=("kind", "Value")), 14, 8)
    g.add(stat("Merged, 7 days", f'sum(agent_prs_merged_7d{{{P}}})', desc="Throughput"), 5, 4)
    g.add(stat("Agent PRs failing CI", f'sum(agent_prs_open{{{P},ci="failure"}})', status=(None, 1)), 5, 4)
    g.x = 14  # second tile row on the right, under the first
    g.add(stat("Since GitHub sync", "(time() - agent_exporter_last_refresh_timestamp_seconds) / 60",
               unit="m", decimals=0, status=(15, 60), desc="The bridge refreshes every 5 minutes"), 5, 4)
    g.add(stat("Projects", "count(agent_project_weight)", desc="Active projects in projects.json"), 5, 4)
    g.row("Trends")
    g.add(timeseries("Queue depth by project", [target(f'sum by (project) (agent_queue_depth{{{P}}})', "{{project}}")],
                     desc="Approved work waiting. Rising = agents can't keep up (or runs are failing)."), 12, 8)
    g.add(timeseries("Open agent items by state", [target(f'sum by (state) (agent_items{{{P},state=~"wip|blocked|review|fix|proposed"}})', "{{state}}")],
                     stack=True, desc="Where work is piling up",
                     overrides=[("wip", S1), ("review", S3), ("fix", S2), ("proposed", S4), ("blocked", CRIT)]), 12, 8)
    return dashboard("agent-cockpit", "Agent cockpit", g, "What agents are doing across every project, and what needs you.",
                     ["agent-ops"], [var("project", "Project", "label_values(agent_project_weight, project)")], refresh="1m",
                     time_from="now-14d", links=[("Claude Code usage", "/d/claude-usage")])


# --------------------------------------------------------------------------- Claude Code usage
def usage():
    g = Grid()
    F = 'project=~"$project", host_kind=~"$host"'
    g.row("This period (dashboard time range)")
    for title, expr, unit, desc, dec in [
        ("Sessions", f'sum(increase({NAME("session_count")[:-1]}, {F}}}[$__range]))', "short", "Claude Code sessions started", 0),
        ("Active time", f'sum(increase({NAME("active_time")[:-1]}, {F}}}[$__range]))', "s", "Time Claude was actually working", None),
        ("Tokens", f'sum(increase({NAME("token_usage")[:-1]}, {F}}}[$__range]))', "short", "All token types, including cache", None),
        ("API-equivalent value", f'sum(increase({NAME("cost_usage")[:-1]}, {F}}}[$__range]))', "currencyUSD",
         "What this usage would cost on the API. On a subscription you pay the flat plan; this shows what you're getting.", 2),
        ("Lines changed", f'sum(increase({NAME("lines_of_code_count")[:-1]}, {F}}}[$__range]))', "short", "Added + removed", 0),
        ("Commits + PRs", f'sum(increase({NAME("commit_count")[:-1]}, {F}}}[$__range])) + sum(increase({NAME("pull_request_count")[:-1]}, {F}}}[$__range]))',
         "short", "Commits and pull requests created by Claude Code", 0),
    ]:
        g.add(stat(title, expr, unit=unit, desc=desc, decimals=dec), 4, 4)
    g.row("Over time")
    g.add(timeseries("Tokens over time, by type",
                     [target(f'sum by (type) (increase({NAME("token_usage")[:-1]}, {F}}}[$__interval]))', "{{type}}", interval="2m")],
                     stack=True, bars=True, desc="Stacked per interval (see the tooltip): input, output, cache reads, cache writes",
                     overrides=[("^input$", S1), ("^output$", S2), ("^cacheRead$", S3), ("^cacheCreation$", S4)]), 12, 8)
    g.add(timeseries("API-equivalent value over time, by model",
                     [target(f'sum by (model) (increase({NAME("cost_usage")[:-1]}, {F}}}[$__interval]))', "{{model}}", interval="2m")],
                     unit="currencyUSD", stack=True, bars=True, decimals=2,
                     overrides=[("/opus/i", S1), ("/sonnet/i", S2), ("/haiku/i", S3), ("/fable/i", S4)]), 12, 8)
    g.add(timeseries("Lines of code over time",
                     [target(f'sum by (type) (increase({NAME("lines_of_code_count")[:-1]}, {F}}}[$__interval]))', "{{type}}", interval="2m")],
                     bars=True, overrides=[("^added$", S1), ("^removed$", S2)]), 12, 7)
    g.add(timeseries("Sessions over time, by where they ran",
                     [target(f'sum by (host_kind) (increase({NAME("session_count")[:-1]}, {F}}}[$__interval]))', "{{host_kind}}", interval="2m")],
                     bars=True, stack=True, overrides=[("^cloud$", S1), ("^mac$", S2), ("^(vps|runner|loop)$", S3), ("^unknown$", S4)]), 12, 7)
    g.row("Breakdown")
    bar = timeseries("", [], unit="short")
    for title, by in [("Tokens by project", "project"), ("Tokens by model", "model")]:
        p = dict(bar, type="bargauge", title=title,
                 targets=[target(f'sort_desc(sum by ({by}) (increase({NAME("token_usage")[:-1]}, {F}}}[$__range])))', f"{{{{{by}}}}}", instant=True)],
                 options={"orientation": "horizontal", "displayMode": "basic", "showUnfilled": True, "valueMode": "text",
                          "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "namePlacement": "top",
                          "sizing": "manual", "minVizHeight": 10, "maxVizHeight": 28, "text": {"titleSize": 12, "valueSize": 13}})
        p["fieldConfig"] = {"defaults": {"unit": "short", "color": {"mode": "fixed", "fixedColor": S1}, "min": 0}, "overrides": []}
        g.add(p, 8, 7)
    g.add(stat("Edits accepted", f'sum(increase({NAME("code_edit_tool_decision")[:-1]}, {F}, decision="accept"}}[$__range])) / '
                                 f'sum(increase({NAME("code_edit_tool_decision")[:-1]}, {F}}}[$__range]))',
               unit="percentunit", decimals=0, desc="Share of proposed edits accepted (in interactive sessions with prompts)"), 8, 7)
    g.row("Agent events (Loki)")
    tools = {"type": "bargauge", "title": "Tool calls", "datasource": LOKI,
             "targets": [{"datasource": LOKI, "refId": "A", "queryType": "range", "legendFormat": "{{tool_name}}",
                          "expr": 'sort_desc(sum by (tool_name) (count_over_time({service_name="claude-code"} | event_name=~".*tool_result" | project=~"$project" [$__range])))'}],
             "fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": S1}, "min": 0}, "overrides": []},
             "options": {"orientation": "horizontal", "displayMode": "basic", "showUnfilled": True, "valueMode": "text", "namePlacement": "top",
                         "sizing": "manual", "minVizHeight": 10, "maxVizHeight": 28, "text": {"titleSize": 12, "valueSize": 13},
                         "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}}}
    g.add(tools, 8, 10)
    g.add({"type": "logs", "title": "Event stream", "datasource": LOKI,
           "description": "Claude Code events: API requests and errors, tool results and decisions. Prompts are redacted unless OTEL_LOG_USER_PROMPTS=1.",
           "targets": [{"datasource": LOKI, "refId": "A", "expr": '{service_name="claude-code"} | event_name=~".*(api_error|tool_result|tool_decision|api_request)" | project=~"$project"'}],
           "options": {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending", "enableLogDetails": True, "dedupStrategy": "none",
                       "prettifyLogMessage": False}}, 16, 10)
    return dashboard("claude-usage", "Claude Code usage", g, "Telemetry from every Claude Code session (cloud, Mac, VPS) via OpenTelemetry.",
                     ["agent-ops"], [var("project", "Project", 'label_values({__name__=~"claude_code_session_count.*"}, project)'),
                                     var("host", "Ran on", 'label_values({__name__=~"claude_code_session_count.*"}, host_kind)')],
                     links=[("Agent cockpit", "/d/agent-cockpit")])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, d in (("agent-cockpit", cockpit()), ("claude-usage", usage())):
        (OUT / f"{name}.json").write_text(json.dumps(d, indent=2) + "\n")
        print(f"wrote {OUT / name}.json ({len(d['panels'])} panels)")
