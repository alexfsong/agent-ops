"""Cloud-first pieces: agent trails on items, the fleet plan, the cockpit's session links, `ao secrets`, and the
agent-events script that sends phone pushes from GitHub Actions."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "kit" / "managed" / "scripts" / "agent"
sys.path.insert(0, str(AGENT_DIR))
import agentkit as ak  # noqa: E402


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


AO_PATH = ROOT / "bin" / "ao"
ao = load("ao_fleet", AO_PATH)
ev = load("agent_events", AGENT_DIR / "agent-events")

S1, S2 = "https://claude.ai/code/session_01AAA", "https://claude.ai/code/session_01BBB"
FOOT = f"\n\n{ak.FOOTER_TAG}\n_🤖 Agent session: "


def item(project, number, state, created="2026-12-01T00:00:00Z", kind="issue", stale=False, weight=1):
    return {"project": project, "repo": f"me/{project}", "number": number, "kind": kind, "state": state, "title": f"t{number}",
            "url": f"https://github.com/me/{project}/issues/{number}", "prio": 2, "weight": weight, "created_at": created,
            "stale": stale, "idle_h": 1.0, "labels": []}


class TrailTest(unittest.TestCase):
    def test_newest_agent_session_and_open_question(self):
        comments = [
            {"body": "🤖 **Claimed by an agent.**" + FOOT + S1 + "_"},
            {"body": f"{ak.BLOCK_HEADER}\n\nUse A or B?\n\n_To send it back: answer here, ..._" + FOOT + S2 + "_"},
            {"body": f"I pasted {S1} but I'm a human"},
        ]
        t = ak.trail_from(comments)
        self.assertEqual(t, {"session_url": S2, "session_id": "session_01BBB", "question": "Use A or B?"})

    def test_falls_back_to_the_body_and_ignores_human_links(self):
        self.assertEqual(ak.trail_from([{"body": S1}])["session_url"], "")
        self.assertEqual(ak.trail_from([], "PR body" + FOOT + S1 + "_")["session_id"], "session_01AAA")


class FleetPlanTest(unittest.TestCase):
    CFG = {"cloud_environment": "Default", "fleet": {"max_parallel": 2, "per_project": 1},
           "projects": [{"name": "a", "repo": "me/a", "weight": 2, "status": "active"},
                        {"name": "b", "repo": "me/b", "weight": 1, "status": "active", "environment": "b-env"}]}

    def items(self):
        return [item("a", 1, "ready", "2026-12-01T00:00:00Z", weight=2), item("a", 2, "ready", "2026-12-02T00:00:00Z", weight=2),
                item("b", 3, "now"), item("b", 4, "wip"), item("b", 5, "ready")]

    def test_fills_free_slots_one_agent_per_project(self):
        plan = ao.fleet_plan(self.CFG, self.items())
        self.assertEqual([i["number"] for i in plan["running"]], [4])
        self.assertEqual([(i["project"], i["number"]) for i in plan["start"]], [("a", 1)])  # b is busy; 1 free slot
        s = plan["start"][0]
        self.assertEqual((s["prompt"], s["session_title"], s["source_url"], s["environment"]),
                         ("/next-task 1", "a#1 t1", "https://github.com/me/a", "Default"))
        self.assertEqual({(i["project"], i["number"]) for i in plan["waiting"]}, {("a", 2), ("b", 3), ("b", 5)})

    def test_explicit_count_and_per_project(self):
        plan = ao.fleet_plan(self.CFG, self.items(), max_new=5, per_project=2)
        self.assertEqual([(i["project"], i["number"]) for i in plan["start"]], [("b", 3), ("a", 1), ("a", 2)])
        self.assertEqual(plan["start"][0]["environment"], "b-env")
        only_b = ao.fleet_plan(self.CFG, self.items(), max_new=5, per_project=3, names=["b"])
        self.assertEqual([i["number"] for i in only_b["start"]], [3, 5])

    def test_stale_work_is_resumed_and_does_not_count_as_running(self):
        items = [item("a", 1, "wip", stale=True), item("a", 2, "ready")]
        plan = ao.fleet_plan(self.CFG, items)
        self.assertEqual(plan["running"], [])
        self.assertEqual([i["number"] for i in plan["start"]], [2])  # fresh work first; a is then at its limit
        self.assertEqual([i["number"] for i in ao.fleet_plan(self.CFG, items, per_project=2)["start"]], [2, 1])


class CockpitTest(unittest.TestCase):
    def test_blocked_item_links_to_its_session_with_the_question(self):
        blocked = dict(item("a", 7, "blocked"), session_url=S1, question="Which API key\nname should I use?")
        wip = dict(item("a", 8, "wip"), session_url=S2)
        data = {"items": [blocked, wip], "prs": {}, "errors": [], "projects": ["a"], "queue": []}
        text = ao.cockpit_text(data)
        self.assertIn(f"answer: {S1}", text)
        self.assertIn("“Which API key name should I use?”", text)
        self.assertIn(S2, text.split("IN PROGRESS")[1])

    def test_search_links_quote_label_names(self):
        links = ao.search_links("me")
        self.assertIn("user%3Ame", links["needs your answer"])
        self.assertIn("label%3A%22agent%3Ablocked%22", links["needs your answer"])


class SecretsTest(unittest.TestCase):
    CFG = {"control_repo": "me/ops", "projects": [{"name": "a", "repo": "me/a", "weight": 1, "status": "active"}]}

    def run_cmd(self, argv, env_values, inputs=()):
        calls = []

        def fake_run(cmd, **kw):
            calls.append((cmd, kw.get("input")))
            return subprocess.CompletedProcess(cmd, 0, "", "")
        a = mock.Mock(names=[], check=False, claude="--claude" in argv,
                      runner_off="--runner-off" in argv, ops_token="--ops-token" in argv)
        with mock.patch.object(ao, "load_config", return_value=json.loads(json.dumps(self.CFG))), \
                mock.patch.object(ao, "user_env", side_effect=lambda n: env_values.get(n)), \
                mock.patch.object(ao.shutil, "which", return_value="/usr/bin/gh"), \
                mock.patch.object(ao.subprocess, "run", side_effect=fake_run), \
                mock.patch("builtins.input", side_effect=list(inputs)), \
                mock.patch("getpass.getpass", return_value="tok-123"):
            ao.cmd_secrets(a)
        return calls

    def test_values_go_through_stdin_only(self):
        calls = self.run_cmd([], {"AGENT_NTFY_URL": "https://ntfy.sh/secret-topic"})
        self.assertEqual(calls, [(["gh", "secret", "set", "AGENT_NTFY_URL", "-R", "me/a"], "https://ntfy.sh/secret-topic")])

    def test_claude_token_turns_the_runner_on(self):
        calls = self.run_cmd(["--claude"], {})
        secret = [c for c in calls if c[0][:3] == ["gh", "secret", "set"]]
        self.assertEqual(secret, [(["gh", "secret", "set", "CLAUDE_CODE_OAUTH_TOKEN", "-R", "me/a"], "tok-123")])
        self.assertTrue(all("tok-123" not in " ".join(c[0]) for c in calls))  # never on a command line
        var = [c for c in calls if "actions/variables/AGENT_RUNNER" in " ".join(c[0])]
        self.assertEqual(json.loads(var[0][1]), {"name": "AGENT_RUNNER", "value": "on"})

    def test_ops_token_goes_to_the_control_repo_only(self):
        calls = self.run_cmd(["--ops-token"], {})
        self.assertEqual(calls, [(["gh", "secret", "set", "AGENT_OPS_TOKEN", "-R", "me/ops"], "tok-123")])

    def test_runner_off(self):
        calls = self.run_cmd(["--runner-off"], {})
        self.assertEqual([json.loads(c[1]) for c in calls], [{"name": "AGENT_RUNNER", "value": "off"}])

    def test_routine_flag_is_gone(self):
        self.assertEqual(ao.EVENT_SECRETS, ("AGENT_NTFY_URL", "AGENT_NTFY_TOKEN"))
        self.assertFalse(hasattr(ao, "FIRE_URL_RE"))
        r = subprocess.run([sys.executable, str(AO_PATH), "secrets", "x", "--routine"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("unrecognized arguments", r.stderr)
        h = subprocess.run([sys.executable, str(AO_PATH), "secrets", "-h"], capture_output=True, text=True)
        self.assertNotIn("--routine", h.stdout)

    def test_routines_sheet_has_only_weekly_review(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ao.cmd_routines(mock.Mock())
        self.assertIn("## weekly review", out.getvalue())
        self.assertNotIn("## worker", out.getvalue())
        self.assertFalse((Path(ao.AO_HOME) / "routines" / "worker.md").exists())


class DecideTest(unittest.TestCase):
    R = "me/proj"

    def issue_ev(self, label, **extra):
        return {"action": "labeled", "label": {"name": label},
                "issue": {"number": 12, "title": "Add X", "html_url": "https://github.com/me/proj/issues/12", "body": "", **extra}}

    def pr_ev(self, label, head="me/proj"):
        return {"action": "labeled", "label": {"name": label}, "pull_request": {
            "number": 7, "title": "Fix Y", "html_url": "https://github.com/me/proj/pull/7", "body": "", "head": {"repo": {"full_name": head}}}}

    def test_labels(self):
        d = ev.decide("issues", self.issue_ev("agent:blocked"), self.R)["push"]
        self.assertEqual((d["title"], d["priority"], d["number"], d["trail"]), ("proj #12 ⛔ needs your answer", "high", 12, True))
        self.assertIsNone(ev.decide("issues", self.issue_ev("agent:review"), self.R))  # the PR's own label pushes instead
        self.assertEqual(ev.decide("pull_request_target", self.pr_ev("agent:review"), self.R)["push"]["title"], "proj PR7 👀 PR ready for review")
        p = ev.decide("issues", self.issue_ev("agent:proposed"), self.R)["push"]
        self.assertEqual(p["priority"], "default")  # it needs you: it shouldn't arrive silently
        self.assertIn("agent:ready", p["message"])
        self.assertIsNone(ev.decide("issues", self.issue_ev("agent:ready"), self.R))
        self.assertIsNone(ev.decide("issues", dict(self.issue_ev("agent:blocked"), action="unlabeled"), self.R))

    def test_a_milestone_is_quiet_until_it_needs_a_person(self):
        def with_labels(label):
            e = self.issue_ev(label)
            e["issue"]["labels"] = [{"name": "agent:milestone"}, {"name": label}]
            return ev.decide("issues", e, self.R)
        self.assertIsNone(with_labels("agent:wip"))
        self.assertIn("needs your answer", with_labels("agent:blocked")["push"]["title"])

    def test_now_and_fix_labels_do_nothing(self):
        self.assertIsNone(ev.decide("issues", self.issue_ev("agent:now"), self.R))
        self.assertIsNone(ev.decide("pull_request_target", self.pr_ev("agent:fix"), self.R))

    def test_ci(self):
        run = lambda c, b: {"workflow_run": {"name": "agent-verify", "conclusion": c, "head_branch": b, "html_url": "u",
                                             "pull_requests": [{"number": 7}]}}
        d = ev.decide("workflow_run", run("failure", "claude/issue-12-x"), self.R)["push"]
        self.assertEqual((d["title"], d["url"]), ("proj PR7 ❌ CI failing", "https://github.com/me/proj/pull/7"))
        self.assertIsNone(ev.decide("workflow_run", run("success", "claude/issue-12-x"), self.R))
        self.assertIsNone(ev.decide("workflow_run", run("failure", "main"), self.R))
        self.assertIsNone(ev.decide("workflow_run", run("failure", "claude/milestone-3-x"), self.R))  # the runner fixes it

    def test_ntfy_request(self):
        req = ev.ntfy_request({"title": "proj #12 ⛔ needs your answer", "message": "q", "priority": "high", "tags": "no_entry",
                               "url": "https://github.com/me/proj/issues/12", "session_url": S1, "label": "agent:blocked"}, "http://n/t", "tk")
        h = dict(req.header_items())
        self.assertTrue(h["Title"].startswith("=?UTF-8?B?"))
        self.assertEqual(h["Click"], S1)
        self.assertEqual(h["Actions"], f"view, Session, {S1}; view, GitHub, https://github.com/me/proj/issues/12")
        self.assertEqual(h["Authorization"], "Bearer tk")


class Fake(BaseHTTPRequestHandler):
    """GitHub's comments API and ntfy, both on one local port."""
    got: list = []

    def do_GET(self):
        if "/comments" in self.path:
            body = [{"body": f"{ak.BLOCK_HEADER}\n\nShould the cap be 1M or 10M?\n\n_To send it back: ..._" + FOOT + S1 + "_"}]
            self.reply(200, body)
        else:
            self.reply(404, {})

    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        Fake.got.append((self.path, dict(self.headers), data))
        self.reply(200, {})

    def reply(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class AgentEventsScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def run_script(self, name, event, **secrets):
        Fake.got = []
        tmp = Path(tempfile.mkdtemp())
        (tmp / "event.json").write_text(json.dumps(event))
        env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
        env.update(GITHUB_EVENT_NAME=name, GITHUB_EVENT_PATH=str(tmp / "event.json"), GITHUB_REPOSITORY="me/proj",
                   GITHUB_API_URL=self.base, AGENTKIT_NO_GH="1", GH_TOKEN="gh-test", NO_PROXY="127.0.0.1", **secrets)
        r = subprocess.run([sys.executable, str(AGENT_DIR / "agent-events")], env=env, capture_output=True, text=True, timeout=60)
        return r, Fake.got

    def test_blocked_push_carries_the_question_and_opens_the_session(self):
        r, got = self.run_script("issues", DecideTest().issue_ev("agent:blocked"), AGENT_NTFY_URL=self.base + "/topic")
        self.assertEqual(r.returncode, 0, r.stderr)
        (path, headers, body), = got
        self.assertEqual(path, "/topic")
        self.assertIn("Should the cap be 1M or 10M?", body)
        self.assertEqual(headers["Click"], S1)

    def test_stale_routine_secrets_are_ignored(self):
        for name, event in (("issues", DecideTest().issue_ev("agent:now")), ("pull_request_target", DecideTest().pr_ev("agent:fix"))):
            r, got = self.run_script(name, event, AGENT_NTFY_URL=self.base + "/topic",
                                     AGENT_ROUTINE_FIRE_URL=self.base + "/fire", AGENT_ROUTINE_TOKEN="rt")
            self.assertEqual((r.returncode, got), (0, []), r.stderr)

    def test_without_secrets_it_does_nothing_and_passes(self):
        r, got = self.run_script("issues", DecideTest().issue_ev("agent:blocked"))
        self.assertEqual((r.returncode, got), (0, []), r.stderr)
        self.assertIn("phone pushes are off", r.stdout)


class KitInstallTest(unittest.TestCase):
    def test_events_workflow_and_script_ship_with_the_kit(self):
        tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(tmp)], check=True)
        ao.install(tmp, "generic", "demo")
        wf = (tmp / ".github" / "workflows" / "agent-events.yml").read_text()
        triggers = wf.split("\non:\n")[1].split("\npermissions:")[0]
        self.assertNotIn("pull_request_target", triggers)  # never started on GitHub; PR pushes come from agent-run
        self.assertIn("issues:", wf)
        self.assertIn("workflow_run:", wf)
        self.assertNotIn("${{ github.event", wf.split("steps:")[1].replace("${{ github.event.repository.default_branch }}", ""))
        self.assertTrue(os.access(tmp / "scripts" / "agent" / "agent-events", os.X_OK))


if __name__ == "__main__":
    unittest.main()
