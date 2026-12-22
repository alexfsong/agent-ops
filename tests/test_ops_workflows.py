"""agent-ops' own workflows that hold AGENT_OPS_TOKEN: the board mirror and the kit sync."""
import importlib.machinery
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows"


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(WF / "lib" / f"{name}.py"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


board, kit_sync, setup = load("board"), load("kit_sync"), load("project_setup")


def item(node, state):
    return {"node_id": node, "state": state, "repo": "me/a", "number": 1}


class BoardPlanTest(unittest.TestCase):
    def test_new_items_are_added_with_their_column(self):
        out = board.plan([item("I1", "review"), item("I2", "blocked")], {})
        self.assertEqual([i["node_id"] for i in out["add"]], ["I1", "I2"])
        self.assertEqual([(i["node_id"], o) for i, o in out["set"]], [("I1", "👀 Review & merge"), ("I2", "⛔ Needs you")])
        self.assertEqual(out["archive"], [])

    def test_moves_only_what_changed(self):
        existing = {"I1": {"item_id": "P1", "option": "👀 Review & merge", "archived": False},
                    "I2": {"item_id": "P2", "option": "📋 Queued", "archived": False}}
        out = board.plan([item("I1", "review"), item("I2", "wip")], existing)
        self.assertEqual(out["add"], [])
        self.assertEqual([(i["node_id"], o) for i, o in out["set"]], [("I2", "🤖 Agent working")])

    def test_closed_items_are_archived_but_hand_added_ones_stay(self):
        existing = {"I1": {"item_id": "P1", "option": "👀 Review & merge", "archived": False},
                    "X": {"item_id": "PX", "option": None, "archived": False},
                    "I3": {"item_id": "P3", "option": "📋 Queued", "archived": True}}
        out = board.plan([], existing)
        self.assertEqual(out["archive"], ["P1"])

    def test_an_item_that_comes_back_is_unarchived(self):
        existing = {"I3": {"item_id": "P3", "option": "📋 Queued", "archived": True}}
        out = board.plan([item("I3", "ready")], existing)
        self.assertEqual(out["unarchive"], ["P3"])
        self.assertEqual(out["set"], [])

    def test_every_state_has_a_column(self):
        import agentkit as ak
        self.assertEqual(set(board.OPTION_NAME), set(ak.STATES))


class KitSyncTest(unittest.TestCase):
    def run_(self, name, status="completed", conclusion="success"):
        return {"name": name, "status": status, "conclusion": conclusion}

    def test_merge_only_after_verify_has_run(self):
        v = kit_sync.checks_verdict
        self.assertEqual(v([]), "pending")
        self.assertEqual(v([self.run_("GitGuardian Security Checks")]), "pending", "verify hasn't appeared yet")
        self.assertEqual(v([self.run_("GitGuardian Security Checks"), self.run_("verify", "in_progress", None)]), "pending")
        self.assertEqual(v([self.run_("GitGuardian Security Checks"), self.run_("verify")]), "pass")
        self.assertEqual(v([self.run_("verify"), self.run_("agent-run", conclusion="skipped")]), "pass")
        self.assertEqual(v([self.run_("verify", "in_progress", None), self.run_("lint", conclusion="failure")]), "fail")

    def test_branch_name(self):
        self.assertEqual(kit_sync.branch_name("1.3.4", "abcdef1234"), "agent-kit/1.3.4-abcdef1")

    def test_version_comes_from_the_kit_being_synced(self):
        with tempfile.TemporaryDirectory() as d:
            for where, v in (("scripts/agent", "1.0.0"), ("kit/managed/scripts/agent", "1.1.0")):
                (Path(d) / where).mkdir(parents=True)
                (Path(d) / where / "agentkit.py").write_text(f'KIT_VERSION = "{v}"\n')
            self.assertEqual(kit_sync.kit_version(Path(d)), "1.1.0")


class ProjectSetupTest(unittest.TestCase):
    CFG = {"control_repo": "me/ops", "projects": [{"name": "ops", "repo": "me/ops"}, {"name": "a", "repo": "me/a"},
                                                  {"name": "old", "repo": "me/old", "status": "paused"}]}
    ENV = {"CLAUDE_CODE_OAUTH_TOKEN": "c", "AGENT_NTFY_URL": "u"}

    def test_runner_on_hands_out_the_claude_login(self):
        self.assertEqual(setup.plan({"repo": "me/a"}, "me/ops", "on", self.ENV),
                         {"secrets": ["AGENT_NTFY_URL", "CLAUDE_CODE_OAUTH_TOKEN"], "runner": "on"})

    def test_keep_and_off_never_copy_the_claude_login(self):
        for runner, want in (("keep", None), ("off", "off")):
            self.assertEqual(setup.plan({"repo": "me/a"}, "me/ops", runner, self.ENV),
                             {"secrets": ["AGENT_NTFY_URL"], "runner": want})

    def test_agent_ops_itself_only_gets_the_variable(self):
        self.assertEqual(setup.plan({"repo": "me/ops"}, "me/ops", "on", self.ENV), {"secrets": [], "runner": "on"})

    def test_no_login_to_hand_out_stops_it(self):
        with self.assertRaises(SystemExit):
            setup.plan({"repo": "me/a"}, "me/ops", "on", {"AGENT_NTFY_URL": "u"})

    def test_choosing_projects(self):
        self.assertEqual([p["name"] for p in setup.choose(self.CFG, "all")], ["ops", "a"])
        self.assertEqual([p["name"] for p in setup.choose(self.CFG, "")], ["ops", "a"])
        self.assertEqual([p["name"] for p in setup.choose(self.CFG, "a old")], ["a", "old"])
        with self.assertRaises(SystemExit):
            setup.choose(self.CFG, "nope")


class WorkflowGuardsTest(unittest.TestCase):
    def test_the_token_never_meets_untrusted_triggers_or_event_text(self):
        for name in ("agent-board.yml", "kit-sync.yml", "project-setup.yml"):
            t = (WF / name).read_text()
            triggers = t.split("\npermissions:")[0]
            for bad in ("pull_request", "issue_comment", "issues:", "pull_request_target"):
                self.assertNotIn(bad, triggers, (name, bad))
            self.assertNotRegex(t, r"\$\{\{\s*github\.event\.", name)
            self.assertIn("persist-credentials: false", t)
            # the token only reaches the one step that needs it, through env
            self.assertEqual(len(re.findall(r"secrets\.AGENT_OPS_TOKEN", t)), 1, name)

    def test_inputs_reach_the_script_through_env_only(self):
        t = (WF / "kit-sync.yml").read_text() + (WF / "project-setup.yml").read_text()
        run_blocks = re.findall(r"run: \|\n((?:\s{10}.*\n)+)", t)
        self.assertTrue(run_blocks)
        for block in run_blocks:
            self.assertNotIn("${{", block)

    def test_the_scripts_are_guardrail_files(self):
        import agentkit as ak
        for f in ("board.py", "kit_sync.py", "project_setup.py"):
            self.assertTrue(ak.KIT_PATH_RE.search(f".github/workflows/lib/{f}"))


if __name__ == "__main__":
    unittest.main()
