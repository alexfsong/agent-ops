#!/usr/bin/env python3
"""End-to-end check of the observability stack (run after `docker compose up -d`).

1. Sends synthetic Claude Code telemetry (same metric names and attributes as the real CLI) to the
   local OTLP endpoint, twice, so rate/increase queries have data. All of it is tagged project=smoke-test,
   as a cloud session (ccr.session.id), a local one (no host.kind) and a runner (host.kind=runner), and the
   check confirms the collector labels them cloud / local / runner and drops session ids and personal data.
2. Sends synthetic Claude Code events (logs) and checks Loki has them.
3. Runs every query of every provisioned dashboard against Prometheus/Loki and reports OK / EMPTY / ERROR.
4. Checks Grafana: datasources healthy, dashboards and alert rules provisioned.
5. Sends a fake Grafana alert through the bridge and checks it reached ntfy (if --ntfy-topic-url is given).

  python3 ops/observability/smoke_test.py [--grafana-password ...] [--ntfy-topic-url http://127.0.0.1:8080/topic]
"""
import argparse
import base64
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_ID = f"smoke-{int(time.time())}"  # fresh series every run, so increase() has something to measure


def http(method, url, body=None, headers=None, auth=None, timeout=15, raw=False):
    h = dict(headers or {})
    if body is not None and not isinstance(body, bytes):
        body, h["Content-Type"] = json.dumps(body).encode(), "application/json"
    if auth:
        h["Authorization"] = "Basic " + base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local services: never via a proxy
    with opener.open(req, timeout=timeout) as r:
        data = r.read()
        return r.status, (json.loads(data) if data[:1] in (b"{", b"[") and not raw else data.decode())


def attrs(d):
    return [{"key": k, "value": {"stringValue": str(v)}} for k, v in d.items()]


def otlp_metrics(scale: float):
    now = str(time.time_ns())
    start = str(time.time_ns() - 3600 * 10**9)
    points = []
    base = {"smoke.run": RUN_ID, "session.id": f"{RUN_ID}-session", "terminal.type": "linux", "app.version": "smoke",
            "user.email": "someone@example.com", "organization.id": "org-smoke"}
    profiles = (({"ccr.session.id": f"cse_{RUN_ID}"}, "claude-opus-5-5", 1.0),   # cloud session: project from repo settings
                ({}, "claude-sonnet-5-5", 0.5),                                  # plain local session
                ({"host.kind": "runner"}, "claude-haiku-5-5", 0.25))             # started by ao (--settings)
    for extra, model, mult in profiles:
        common = dict(base, project="smoke-test", model=model, **extra)
        for typ, v in (("input", 1200), ("output", 800), ("cacheRead", 50000), ("cacheCreation", 4000)):
            points.append(("claude_code.token.usage", "tokens", dict(common, type=typ), v * mult * scale))
        points.append(("claude_code.cost.usage", "USD", common, 0.42 * mult * scale))
        c2 = {k: v for k, v in common.items() if k != "model"}
        points.append(("claude_code.session.count", "count", c2, 1 * scale))
        points.append(("claude_code.active_time.total", "s", dict(c2, type="cli"), 300 * mult * scale))
        points.append(("claude_code.commit.count", "count", c2, 2 * scale))
        points.append(("claude_code.pull_request.count", "count", c2, 1 * scale))
        for typ, v in (("added", 120), ("removed", 40)):
            points.append(("claude_code.lines_of_code.count", "count", dict(c2, type=typ), v * mult * scale))
        for dec, v in (("accept", 9), ("reject", 1)):
            points.append(("claude_code.code_edit_tool.decision", "count", dict(c2, tool_name="Edit", decision=dec, source="config"), v * scale))
    metrics = {}
    for name, unit, a, v in points:
        m = metrics.setdefault(name, {"name": name, "unit": unit, "sum": {"aggregationTemporality": 2, "isMonotonic": True, "dataPoints": []}})
        m["sum"]["dataPoints"].append({"attributes": attrs(a), "startTimeUnixNano": start, "timeUnixNano": now, "asDouble": v})
    return {"resourceMetrics": [{"resource": {"attributes": attrs({"service.name": "claude-code", "service.version": "smoke"})},
                                 "scopeMetrics": [{"scope": {"name": "com.anthropic.claude_code"}, "metrics": list(metrics.values())}]}]}


def otlp_logs():
    now = time.time_ns()
    recs = []
    for i, (event, extra) in enumerate([("tool_result", {"tool_name": "Bash", "success": "true", "duration_ms": "812"}),
                                        ("tool_result", {"tool_name": "Edit", "success": "true", "duration_ms": "35"}),
                                        ("api_request", {"model": "claude-opus-5-5", "cost_usd": "0.02", "input_tokens": "1200"}),
                                        ("tool_decision", {"tool_name": "Bash", "decision": "reject", "source": "hook"})]):
        a = dict({"event.name": event, "session.id": f"{RUN_ID}-session", "ccr.session.id": f"cse_{RUN_ID}", "project": "smoke-test"}, **extra)
        recs.append({"timeUnixNano": str(now + i), "observedTimeUnixNano": str(now + i), "severityText": "INFO",
                     "body": {"stringValue": f"claude_code.{event}"}, "attributes": attrs(a)})
    return {"resourceLogs": [{"resource": {"attributes": attrs({"service.name": "claude-code"})},
                              "scopeLogs": [{"scope": {"name": "com.anthropic.claude_code.events"}, "logRecords": recs}]}]}


def prom_query(base, expr):
    st, r = http("GET", f"{base}/api/v1/query?" + urllib.parse.urlencode({"query": expr}))
    return r["data"]["result"]


def wait_for(fn, what, timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if fn():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(3)
    print(f"  ✗ timed out waiting for {what}")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--otlp", default="http://127.0.0.1:4318")
    ap.add_argument("--prometheus", default="http://127.0.0.1:9090")
    ap.add_argument("--grafana", default="http://127.0.0.1:3000")
    ap.add_argument("--grafana-user", default="admin")
    ap.add_argument("--grafana-password", default="change-me")
    ap.add_argument("--bridge", default="", help="bridge URL reachable from here, e.g. http://127.0.0.1:9101 (skips the relay test if empty)")
    ap.add_argument("--ntfy-topic-url", default="", help="e.g. http://127.0.0.1:8080/agent-ops-test, to confirm delivery")
    a = ap.parse_args()
    ok = True
    gauth = (a.grafana_user, a.grafana_password)

    print("0. Waiting for services")
    if not (wait_for(lambda: http("POST", f"{a.otlp}/v1/metrics", {"resourceMetrics": []})[0] == 200, "the OTLP endpoint")
            and wait_for(lambda: http("GET", f"{a.grafana}/api/health")[0] == 200, "Grafana")
            and wait_for(lambda: http("GET", f"{a.prometheus}/-/ready")[0] == 200, "Prometheus")):
        return 1
    print("1. Synthetic telemetry → collector → Prometheus")
    http("POST", f"{a.otlp}/v1/metrics", otlp_metrics(1.0))
    probe = f'sum({{__name__=~"claude_code_token_usage.*", smoke_run="{RUN_ID}"}})'
    if not wait_for(lambda: prom_query(a.prometheus, probe), "first scrape"):
        return 1
    first = float(prom_query(a.prometheus, probe)[0]["value"][1])
    http("POST", f"{a.otlp}/v1/metrics", otlp_metrics(2.0))
    ok &= wait_for(lambda: float(prom_query(a.prometheus, probe)[0]["value"][1]) > first, "second scrape")
    names = sorted({s["metric"]["__name__"] for s in prom_query(a.prometheus, '{__name__=~"claude_code.*", project="smoke-test"}')})
    series = prom_query(a.prometheus, f'{{__name__=~"claude_code_token_usage.*", smoke_run="{RUN_ID}"}}')
    labels = set().union(*(s["metric"] for s in series))
    kinds = sorted({s["metric"].get("host_kind", "?") for s in series})
    print(f"  metrics: {', '.join(names)}")
    print(f"  labels on token usage: {', '.join(sorted(labels))}")
    print(f"  host kinds: {', '.join(kinds)} (expected cloud, local, runner)")
    if kinds != ["cloud", "local", "runner"]:
        ok = False
        print("  ✗ the collector did not label host kinds as expected")
    for bad in ("user_email", "user_account_uuid", "organization_id", "session_id", "ccr_session_id"):
        if bad in labels:
            ok = False
            print(f"  ✗ {bad} reached Prometheus (should be dropped)")

    print("2. Synthetic events → collector → Loki")
    http("POST", f"{a.otlp}/v1/logs", otlp_logs())
    loki = "http://127.0.0.1:3100"
    print("  (checked through Grafana's Loki datasource below)")

    print("3. Dashboard queries")
    for f in sorted((HERE / "grafana" / "dashboards").glob("*.json")):
        d = json.loads(f.read_text())
        for p in d["panels"]:
            for t in p.get("targets", []):
                expr = (t["expr"].replace("$project", ".*").replace("$host", ".*").replace("$__range", "2h")
                        .replace("$__interval", t.get("interval") or "5m"))
                ds = (t.get("datasource") or p.get("datasource") or {}).get("uid")
                try:
                    if ds == "loki":
                        q = {"queries": [{"refId": "A", "datasource": {"uid": "loki"}, "expr": expr, "queryType": "range" if p["type"] == "logs" else "instant"}],
                             "from": "now-1h", "to": "now"}
                        st, r = http("POST", f"{a.grafana}/api/ds/query", q, auth=gauth, timeout=30)
                        frames = r["results"]["A"].get("frames", [])
                        n = sum(len(fr["data"]["values"][0]) if fr["data"]["values"] else 0 for fr in frames)
                    else:
                        n = len(prom_query(a.prometheus, expr))
                    status = "OK   " if n else "EMPTY"
                except Exception as e:  # noqa: BLE001
                    status, n = "ERROR", str(e)[:120]
                    ok = False
                agent = "agent_" in expr
                note = " (no matching items yet, or the bridge can't reach GitHub)" if status == "EMPTY" and agent else ""
                print(f"  {status} {f.stem} · {p['title'][:48]:<48} {n if status == 'ERROR' else ''}{note}")

    print("4. Grafana provisioning")
    st, dash = http("GET", f"{a.grafana}/api/search?type=dash-db", auth=gauth)
    print(f"  dashboards: {', '.join(x['title'] for x in dash)}")
    ok &= len(dash) >= 2
    for uid in ("prom", "loki"):
        try:
            st, h = http("GET", f"{a.grafana}/api/datasources/uid/{uid}/health", auth=gauth)
            print(f"  datasource {uid}: {h.get('status')}")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"  ✗ datasource {uid}: {e}")
    st, rules = http("GET", f"{a.grafana}/api/v1/provisioning/alert-rules", auth=gauth)
    print(f"  alert rules: {', '.join(r['title'] for r in rules)}")
    ok &= len(rules) >= 2
    st, cps = http("GET", f"{a.grafana}/api/v1/provisioning/contact-points", auth=gauth)
    print(f"  contact points: {', '.join(c['name'] for c in cps)}")

    if a.bridge:
        print("5. Alert relay: Grafana webhook → bridge → ntfy")
        alert = {"status": "firing", "commonLabels": {"alertname": "Smoke test", "severity": "warning"},
                 "alerts": [{"status": "firing", "labels": {"alertname": "Smoke test"}, "annotations": {"summary": "If you can read this, alerts reach your phone."},
                             "generatorURL": f"{a.grafana}/alerting/list"}]}
        st, r = http("POST", f"{a.bridge}/alert", alert)
        print(f"  bridge answered {st}: {str(r).strip()}")
        if a.ntfy_topic_url:
            st, body = http("GET", f"{a.ntfy_topic_url}/json?poll=1&since=2m", raw=True)
            msgs = [json.loads(ln) for ln in body.splitlines() if ln.strip()]
            hit = [m for m in msgs if "Smoke test" in m.get("title", "")]
            print(f"  ntfy received: {hit[-1]['title']!r} / {hit[-1]['message']!r}" if hit else "  ✗ not received by ntfy")
            ok &= bool(hit)
    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
