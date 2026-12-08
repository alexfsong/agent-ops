"""`ao board`: the rows behind the Agent sessions dashboard. Sessions as list_sessions/get_session give them, joined with
the GitHub side (the agent's issue, its PR and CI, the queue)."""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


ao = load("ao_board", ROOT / "bin" / "ao")
NOW = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc)
CFG = {"projects": [{"name": "a", "repo": "me/a", "weight": 1}, {"name": "b", "repo": "me/b", "weight": 1}]}


def ago(hours):
    return (NOW - dt.timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


def sess(sid, title, bucket, hours=1, **kw):
    status = kw.pop("session_status", "SESSION_STATUS_RUNNING" if bucket == "WORKING" else "SESSION_STATUS_IDLE")
    return {"id": sid, "title": title, "status_bucket": f"SESSION_STATUS_BUCKET_{bucket}", "session_status": status,
            "created_at": ago(hours + 2), "updated_at": ago(hours), "origin": "web_claude_ai",
            "environment_kind": "anthropic_cloud", **kw}


def item(project, number, state, kind="issue", session_id="", question="", stale=False, hours=1):
    url = f"https://github.com/me/{project}/{'pull' if kind == 'pr' else 'issues'}/{number}"
    i = {"project": project, "repo": f"me/{project}", "number": number, "kind": kind, "state": state, "title": f"t{number}",
         "url": url, "prio": 2, "weight": 1, "created_at": ago(48), "updated_at": ago(hours), "stale": stale, "idle_h": hours}
    if state in ao.ACTIVE:
        i.update(session_id=session_id, session_url=f"https://claude.ai/code/{session_id}" if session_id else "", question=question)
    return i


class NormSessionTest(unittest.TestCase):
    def test_get_session_shape(self):
        raw = {"id": "session_1", "title": "  Build\nthe thing ", "status_bucket": "SESSION_STATUS_BUCKET_COMPLETED",
               "session_status": "SESSION_STATUS_IDLE", "origin": "ios", "environment_kind": "bridge",
               "session_context": {"sources": [{"git_repository": {"url": "https://github.com/me/a.git"}}]},
               "post_turn_summary": {"status_detail": "pushed the fix", "recent_action": "PR 4 is open"},
               "external_metadata": {"post_turn_summary": {"needs_action": "Merge it?"}, "last_served_model": "claude-opus-5-5",
                                     "context_usage": {"used_tokens": 154178, "max_tokens": 400000}, "usage": {"cost_usd": 3.04944}}}
        s = ao.norm_session(raw)
        self.assertEqual((s["title"], s["bucket"], s["state"], s["origin"], s["where"]),
                         ("Build the thing", "COMPLETED", "IDLE", "phone", "on your computer"))
        self.assertEqual((s["repo"], s["model"], s["context_pct"], s["cost_usd"]), ("me/a", "Opus 5.5", 39, 3.05))
        self.assertEqual((s["status_detail"], s["recent_action"], s["needs_action"]), ("pushed the fix", "PR 4 is open", "Merge it?"))

    def test_flat_shape_and_model_names(self):
        s = ao.norm_session({"id": "session_2", "repo": "me/b", "model": "claude-sonnet-4-5-20250929", "needs_action": "Which?"})
        self.assertEqual((s["repo"], s["model"], s["needs_action"], s["context_pct"], s["cost_usd"]), ("me/b", "Sonnet 4.5", "Which?", None, None))
        self.assertEqual(ao.norm_session({"model": "claude-opus-4-20250514"})["model"], "Opus 4")


class StatusTest(unittest.TestCase):
    def test_matrix(self):
        cases = [("WORKING", "blocked", "working"), ("BLOCKED", None, "needs-you"), ("COMPLETED", "blocked", "needs-you"),
                 ("FAILED", None, "stopped"), ("COMPLETED", "wip", "stopped"), ("", "wip", "working"),
                 ("COMPLETED", "ready", "queued"), ("", "fix", "queued"), ("COMPLETED", "review", "review"),
                 ("REVIEW_READY", None, "review"), ("COMPLETED", None, "done"), ("COMPLETED", "proposed", "done")]
        for bucket, state, want in cases:
            it = {"state": state} if state else None
            self.assertEqual(ao.board_status(bucket, it), want, (bucket, state))
        self.assertEqual(ao.board_status("", {"state": "wip", "stale": True}), "stopped")


class BoardRowsTest(unittest.TestCase):
    def setUp(self):
        self.sessions = [
            sess("session_done", "Explain React hooks", "COMPLETED", hours=30, recent_action="Covered useEffect"),
            sess("session_fleet", "a#5 Add X", "WORKING", task_summary="writing tests; 12 Bash calls so far"),
            sess("session_ask", "Model benchmarks", "BLOCKED", hours=3, post_turn_summary={"needs_action": "Which one?"}, unread=True),
            sess("session_b7", "b#7 Fix Y", "COMPLETED", hours=2),
            sess("session_b7_old", "b#7 Fix Y", "COMPLETED", hours=20),
            sess("session_failed", "Try Z", "FAILED", hours=5),
            sess("session_archived", "Old", "COMPLETED", session_status="SESSION_STATUS_ARCHIVED"),
            sess("session_ancient", "Older", "COMPLETED", hours=24 * 9),
            sess("session_self", "fleet refresh", "WORKING"),
        ]
        self.gh = {
            "items": [item("a", 5, "wip", session_id="session_fleet"),
                      item("b", 7, "blocked", session_id="session_b7", question="Use 10M or 1M?"),
                      item("a", 9, "review", kind="pr", session_id="session_gone"),
                      item("b", 3, "wip", session_id="", stale=True, hours=30),
                      item("b", 11, "ready")],
            "prs": {"a": {"open": [{"number": 6, "url": "https://github.com/me/a/pull/6", "branch": "claude/issue-5-add-x", "ci": "success"},
                                   {"number": 9, "url": "https://github.com/me/a/pull/9", "branch": "claude/issue-8-z", "ci": "failure"}],
                          "merged_7d": []}},
        }
        self.gh["queue"] = [i for i in self.gh["items"] if i["number"] in (11, 3)]
        self.rows = ao.board_rows(self.sessions, self.gh, CFG, 7, NOW, "session_self")
        self.by = {r["key"]: r for r in self.rows}

    def test_window_archive_and_self_are_left_out(self):
        for k in ("session_archived", "session_ancient", "session_self"):
            self.assertNotIn(k, self.by)

    def test_grouped_in_order_newest_first(self):
        self.assertEqual([r["key"] for r in self.rows],
                         ["session_b7", "session_ask", "session_failed", "b#3", "session_fleet", "a#9", "b#11",
                          "session_b7_old", "session_done"])

    def test_a_fleet_session_gets_its_item_pr_and_ci(self):
        r = self.by["session_fleet"]
        self.assertEqual((r["status"], r["project"], r["item"], r["item_url"], r["pr"], r["ci"]),
                         ("working", "a", "#5", "https://github.com/me/a/issues/5", "PR 6", "success"))
        self.assertEqual((r["summary"], r["url"], r["as_of"]), ("writing tests; 12 Bash calls so far",
                                                                "https://claude.ai/code/session_fleet", "2026-12-08T12:00:00Z"))

    def test_the_question_comes_from_the_issue_for_its_newest_session_only(self):
        self.assertEqual((self.by["session_b7"]["status"], self.by["session_b7"]["needs"]), ("needs-you", "Use 10M or 1M?"))
        old = self.by["session_b7_old"]
        self.assertEqual((old["status"], old["needs"], old["item"]), ("done", "", "#7"))

    def test_plain_sessions(self):
        ask = self.by["session_ask"]
        self.assertEqual((ask["status"], ask["needs"], ask["unread"], ask["project"], ask["item"]),
                         ("needs-you", "Which one?", True, "", ""))
        self.assertEqual(self.by["session_failed"]["status"], "stopped")
        self.assertEqual((self.by["session_done"]["status"], self.by["session_done"]["latest"]), ("done", "Covered useEffect"))

    def test_work_only_github_knows(self):
        pr = self.by["a#9"]
        self.assertEqual((pr["status"], pr["item"], pr["pr"], pr["ci"], pr["url"]),
                         ("review", "PR 9", "", "failure", "https://claude.ai/code/session_gone"))
        self.assertEqual((self.by["b#3"]["status"], self.by["b#11"]["status"], self.by["b#11"]["url"]), ("stopped", "queued", ""))

    def test_a_session_on_an_issue_branch_takes_that_issue(self):
        s = sess("session_br", "Fix the thing", "COMPLETED", session_context={
            "sources": [{"git_repository": {"url": "https://github.com/me/B"}}],
            "outcomes": [{"git_repository": {"git_info": {"repo": "me/B", "branches": ["claude/issue-7-fix-y"]}}}]})
        gh = {"items": [item("b", 7, "review", session_id="")], "prs": {}, "queue": []}
        rows = ao.board_rows([s], gh, CFG, 7, NOW)
        self.assertEqual([(r["key"], r["status"], r["project"], r["item"], r["branch"]) for r in rows],
                         [("session_br", "review", "b", "#7", "claude/issue-7-fix-y")])
        cur = ao.norm_session({"external_metadata": {"current_branches": {"": "claude/issue-2"}}})
        self.assertEqual(cur["branch"], "claude/issue-2")

    def test_project_from_the_session_repo(self):
        rows = ao.board_rows([sess("session_r", "Docs", "COMPLETED", repo="me/b"), sess("session_x", "Other", "COMPLETED", repo="you/zed")],
                             None, CFG, 7, NOW)
        self.assertEqual([(r["project"], r["repo"]) for r in rows], [("b", "me/b"), ("zed", "you/zed")])


class BoardCommandTest(unittest.TestCase):
    def test_writes_rows_and_meta_and_leaves_itself_out(self):
        now = dt.datetime.now(dt.timezone.utc)
        iso = lambda h: (now - dt.timedelta(hours=h)).isoformat().replace("+00:00", "Z")  # noqa: E731
        listed = {"ccr": {"data": [
            {"id": "session_01ME", "title": "this one", "status_bucket": "SESSION_STATUS_BUCKET_WORKING", "updated_at": iso(0)},
            {"id": "session_01AB", "title": "Model benchmarks", "status_bucket": "SESSION_STATUS_BUCKET_BLOCKED",
             "session_status": "SESSION_STATUS_IDLE", "created_at": iso(5), "updated_at": iso(1),
             "post_turn_summary": {"needs_action": "Which one?"}}]}}
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d, "s.json"), Path(d, "board.json")
            src.write_text(json.dumps(listed))
            env = {**os.environ, "CLAUDE_CODE_REMOTE_SESSION_ID": "cse_01ME"}
            r = subprocess.run([sys.executable, str(ROOT / "bin" / "ao"), "board", "--sessions", str(src), "--out", str(out), "--no-github"],
                               capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("1 row(s)", r.stdout)
            data = json.loads(out.read_text())
        self.assertEqual([x["key"] for x in data["rows"]], ["session_01AB"])
        self.assertEqual(data["rows"][0]["needs"], "Which one?")
        meta = {m["label"]: m for m in data["meta"]}
        self.assertTrue(meta["Snapshot taken"]["value"].endswith("Z"))
        self.assertIn("leaves itself out", meta["Sessions"]["value"])
        self.assertEqual((meta["ao board"]["type"], meta["ao board"]["lang"]), ("code", "python"))
        self.assertIn("def board_rows", meta["ao board"]["value"])
        self.assertNotIn("NaN", json.dumps(data))


if __name__ == "__main__":
    unittest.main()
