"""The queue runner's decisions (kit/managed/scripts/agent/agent-run) and the spec helpers in agentkit.
Everything here is plain code, so a fake GitHub stands in for the real one."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "kit" / "managed" / "scripts" / "agent"
sys.path.insert(0, str(AGENT_DIR))
import agentkit as ak  # noqa: E402

loader = importlib.machinery.SourceFileLoader("agent_run", str(AGENT_DIR / "agent-run"))
ar = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_run", loader))
loader.exec_module(ar)

REPO = "me/proj"
OPTS = {"review_budget": 3, "max_wip": 1, "max_turns": dict(ar.MAX_TURNS), "groom": 2, "max_runs_per_day": 12}
CRITERIA = "## Acceptance criteria\n- [ ] AC1: `x --help` prints usage\n"
HUMAN, BOT = {"login": "me", "type": "User"}, {"login": "github-actions[bot]", "type": "Bot"}


def raw(n, labels, kind="issue", body="", created="2026-12-01T00:00:00Z", updated=None):
    r = {"number": n, "title": f"t{n}", "labels": [{"name": x} for x in labels], "created_at": created,
         "updated_at": updated or ak.now_utc().isoformat(), "body": body, "html_url": f"https://github.com/{REPO}/issues/{n}",
         "user": {"login": "me"}, "author_association": "OWNER"}
    if kind == "pr":
        r["pull_request"] = {}
    return r


class FakeGitHub(ar.GitHub):
    def __init__(self, raws, comments=None, events=None, prs=None, files=None):
        super().__init__(REPO)
        self._files = files or {}
        self.raws = {r["number"]: r for r in raws}
        self._comments, self._events, self._prs = comments or {}, events or {}, prs or {}
        self.log = []

    def items(self):
        return [i for i in (ak.classify(REPO, r) for r in self.raws.values()) if i["state"] != "other"]

    def comments(self, n):
        return self._comments.setdefault(n, [])

    def events(self, n):
        return self._events.get(n, [])

    def pr(self, n):
        return self._prs[n]

    def issue(self, n):
        return self.raws[n]

    def open_prs(self):
        return list(self._prs.values())

    def pr_files(self, n):
        return self._files.get(n, [])

    def comment(self, n, body):
        self.comments(n).append({"body": body, "created_at": ak.now_utc().isoformat().replace("+00:00", "Z"), "user": BOT})
        self.log.append(("comment", n, body))

    def label(self, n, add=(), remove=()):
        cur = {x["name"] for x in self.raws[n]["labels"]}
        cur = (cur - set(remove)) | set(add)
        self.raws[n]["labels"] = [{"name": x} for x in sorted(cur)]
        self.log.append(("label", n, sorted(add), sorted(remove)))

    def ready_for_review(self, n):
        self.log.append(("ready", n))

    def dispatch(self, ref, number, mode):
        self.log.append(("dispatch", str(number), mode))

    review = None
    runs_today = 0

    def review_issue(self):
        return self.review

    def agent_runs_today(self, stop_at):
        return min(self.runs_today, stop_at)

    def labels(self, n):
        return {x["name"] for x in self.raws[n]["labels"]}


def pr(n, ref="claude/issue-3-x", head_repo=REPO, labels=(), body="Closes #3"):
    return {"number": n, "head": {"ref": ref, "repo": {"full_name": head_repo}}, "labels": [{"name": x} for x in labels],
            "body": body, "node_id": f"PR_{n}"}


class SpecHelpersTest(unittest.TestCase):
    def test_criteria_need_real_text(self):
        self.assertTrue(ak.has_criteria(CRITERIA))
        self.assertFalse(ak.has_criteria("### Acceptance criteria\n\n- [ ] AC1: \n- [ ] AC2: \n"))  # the form's placeholders
        self.assertFalse(ak.has_criteria("Please add X"))
        self.assertFalse(ak.has_criteria("### Acceptance criteria\n\n- [ ] \n## Notes\n- [ ] not a criterion"))

    def test_a_spec_comment_makes_an_issue_ready(self):
        spec = {"body": ak.SPEC_TAG + "\n## Goal\n…"}
        self.assertTrue(ak.is_specified("vague", [{"body": "hi"}, spec]))
        self.assertFalse(ak.is_specified("vague", [{"body": "a spec pasted mid-text " + ak.SPEC_TAG}]))

    def test_only_people_count_as_approval(self):
        ev = [{"event": "labeled", "label": {"name": "agent:ready"}, "actor": HUMAN, "created_at": "2026-12-02T00:00:00Z"},
              {"event": "labeled", "label": {"name": "agent:ready"}, "actor": BOT, "created_at": "2026-12-03T00:00:00Z"}]
        self.assertEqual(ak.last_human_label_at(ev, ("agent:ready", "agent:now")), "2026-12-02T00:00:00Z")

    def test_states(self):
        self.assertEqual(ak.classify(REPO, raw(1, ["agent:validate"], "pr"))["state"], "validate")
        self.assertEqual(ak.classify(REPO, raw(2, ["agent:spec"]))["state"], "spec")
        self.assertEqual(ak.classify(REPO, raw(3, ["agent:needs-plan"]))["state"], "spec")  # the kit-1.2 label
        self.assertEqual(ak.classify(REPO, raw(4, ["agent:validate", "agent:wip"], "pr"))["state"], "wip")


class PlanTest(unittest.TestCase):
    def test_order_validate_fix_spec_work(self):
        gh = FakeGitHub([raw(1, ["agent:ready"], body=CRITERIA), raw(2, ["agent:spec"]),
                         raw(5, ["agent:fix"], "pr"), raw(6, ["agent:validate"], "pr")],
                        prs={5: pr(5, "claude/issue-9-a"), 6: pr(6, "claude/issue-8-b")})
        modes = [(m, n) for m, n, _, _ in ar.candidates(gh, OPTS)]
        self.assertEqual(modes, [("validate", 6), ("fix", 5), ("spec", 2), ("work", 1)])
        d = ar.decide(gh, OPTS)
        self.assertEqual((d["mode"], d["number"], d["ref"], d["prompt"]), ("validate", "6", "claude/issue-8-b", "/validate 6"))

    def test_the_validator_is_read_only_and_answers_in_a_schema(self):
        gh = FakeGitHub([raw(6, ["agent:validate"], "pr")], prs={6: pr(6)})
        args = ar.decide(gh, OPTS)["claude_args"]
        self.assertIn("--disallowedTools Edit,Write,MultiEdit,NotebookEdit", args)
        schema = json.loads(args.split("--json-schema '", 1)[1].rstrip("'"))
        self.assertEqual(schema["properties"]["verdict"]["enum"], ["pass", "fail"])

    def test_every_mode_runs_in_auto_mode(self):
        # allowed_bots turns off the action's default auto mode, so the plan sets it
        gh = FakeGitHub([raw(6, ["agent:validate"], "pr"), raw(3, ["agent:ready"], body=CRITERIA)], prs={6: pr(6)})
        self.assertTrue(ar.decide(gh, OPTS)["claude_args"].startswith("--permission-mode auto "))
        for n, mode in ((6, "validate"), (3, "work")):
            out = ar.decide(gh, OPTS, n, mode)
            self.assertIn("--permission-mode auto", out.get("claude_args", ""), (n, mode, out))

    def test_forks_and_foreign_branches_are_never_run(self):
        gh = FakeGitHub([raw(5, ["agent:fix"], "pr"), raw(6, ["agent:validate"], "pr")],
                        prs={5: pr(5, head_repo="stranger/proj"), 6: pr(6, ref="feature/mine")})
        self.assertEqual(ar.decide(gh, OPTS)["mode"], "none")

    def test_no_contract_means_a_spec_first(self):
        gh = FakeGitHub([raw(1, ["agent:now"], body="make it faster")])
        d = ar.decide(gh, OPTS)
        self.assertEqual((d["mode"], d["prompt"]), ("spec", "/spec 1"))
        gh = FakeGitHub([raw(1, ["agent:now"], body="make it faster")], comments={1: [{"body": ak.SPEC_TAG + "\n…"}]})
        self.assertEqual(ar.decide(gh, OPTS)["prompt"], "/next-task 1")

    def test_review_budget_stops_new_work_only(self):
        waiting = [raw(10 + i, ["agent:review"], "pr") for i in range(3)]
        gh = FakeGitHub(waiting + [raw(1, ["agent:ready"], body=CRITERIA)])
        d = ar.decide(gh, OPTS)
        self.assertEqual(d["mode"], "none")
        self.assertIn("review budget full: 3 PRs", d["reason"])
        gh = FakeGitHub(waiting + [raw(1, ["agent:ready"], body=CRITERIA), raw(2, ["agent:spec"])])
        self.assertEqual(ar.decide(gh, OPTS)["mode"], "spec")  # specs still get written
        self.assertEqual(ar.decide(gh, dict(OPTS, review_budget=5))["mode"], "spec")

    def test_one_item_in_progress_at_a_time(self):
        busy = raw(7, ["agent:wip"])
        gh = FakeGitHub([busy, raw(1, ["agent:ready"], body=CRITERIA)])
        self.assertIn("busy: #7", ar.decide(gh, OPTS)["reason"])
        busy["updated_at"] = "2026-01-01T00:00:00Z"  # stale: the runner resumes it instead
        busy["body"] = CRITERIA
        self.assertEqual(ar.decide(gh, OPTS)["number"], "1")

    def test_items_that_failed_twice_wait_for_a_person(self):
        fails = [{"body": ak.FAILED_TAG + "\n…", "created_at": t} for t in ("2026-12-05T00:00:00Z", "2026-12-06T00:00:00Z")]
        approved = [{"event": "labeled", "label": {"name": "agent:ready"}, "actor": HUMAN, "created_at": "2026-12-04T00:00:00Z"}]
        gh = FakeGitHub([raw(1, ["agent:ready"], body=CRITERIA)], comments={1: list(fails)}, events={1: approved})
        self.assertEqual(ar.decide(gh, OPTS)["mode"], "none")
        approved.append({"event": "labeled", "label": {"name": "agent:ready"}, "actor": HUMAN, "created_at": "2026-12-07T00:00:00Z"})
        gh = FakeGitHub([raw(1, ["agent:ready"], body=CRITERIA)], comments={1: list(fails)}, events={1: approved})
        self.assertEqual(ar.decide(gh, OPTS)["mode"], "work")  # re-approving gives it another two tries

    def test_an_explicit_number_is_honoured_only_when_eligible(self):
        gh = FakeGitHub([raw(1, ["agent:now"], body=CRITERIA), raw(2, ["agent:ready"], body=CRITERIA), raw(3, [])])
        self.assertEqual(ar.decide(gh, OPTS, 2)["number"], "2")
        self.assertEqual(ar.decide(gh, OPTS, 3)["number"], "1")  # #3 isn't approved: fall back to the top
        self.assertEqual(ar.decide(gh, OPTS, 2, "validate")["number"], "1")  # wrong mode for #2

    def test_kit_options(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".claude").mkdir()
            (Path(d) / ".claude" / "agent-kit.json").write_text(json.dumps(
                {"options": {"review_budget": 5, "max_turns": {"work": 200, "bogus": 1}}}))
            o = ar.options(d)
        self.assertEqual((o["review_budget"], o["max_wip"], o["max_turns"]["work"], o["max_turns"]["spec"]), (5, 1, 200, 40))
        self.assertNotIn("bogus", o["max_turns"])


class JudgeTest(unittest.TestCase):
    PASS = {"verdict": "pass", "summary": "ok", "criteria": [{"id": "AC1", "status": "pass", "evidence": "test_x"}], "findings": []}

    def test_the_harness_decides(self):
        self.assertEqual(ar.judge(self.PASS, True), "pass")
        self.assertEqual(ar.judge(self.PASS, False), "fail")  # verify failed: the verdict doesn't matter
        self.assertEqual(ar.judge(dict(self.PASS, findings=[{"severity": "blocking", "problem": "x"}]), True), "fail")
        self.assertEqual(ar.judge(dict(self.PASS, criteria=[{"id": "AC1", "status": "unverified", "evidence": ""}]), True), "fail")
        self.assertEqual(ar.judge(None, True), "fail")


class RunReportTest(unittest.TestCase):
    def test_turns_cost_and_denials(self):
        data = [{"type": "system", "subtype": "init"},
                {"type": "result", "subtype": "success", "num_turns": 7, "duration_ms": 37049, "total_cost_usd": 0.172,
                 "permission_denials": [{"tool_name": "Bash", "tool_use_id": "t1", "tool_input": {"command": "ao sync x"}}]}]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(data, f)
        try:
            lines = ar.run_report(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual(lines[0], "turns 7 · 37s · $0.17 API-equivalent · success")
        self.assertEqual(lines[1], 'denied Bash: {"command":"ao sync x"}')

    def test_missing_or_odd_files_report_nothing(self):
        self.assertEqual(ar.run_report(""), [])
        self.assertEqual(ar.run_report("/nonexistent.json"), [])
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write('{"result": "not a list"}')
        try:
            self.assertEqual(ar.run_report(f.name), [])
        finally:
            os.unlink(f.name)


class GuardNoteTest(unittest.TestCase):
    def test_guard_changes_are_called_out(self):
        self.assertEqual(ar.guard_note(["src/app.py", "docs/x.md"]), "")
        note = ar.guard_note(["kit/managed/scripts/agent/agentkit.py", "stacks/python/guard-patterns", "kit/claude-block.md",
                              "bin/ao"])
        self.assertIn("changes guard code", note)
        for f in ("kit/managed/scripts/agent/agentkit.py", "stacks/python/guard-patterns", "kit/claude-block.md"):
            self.assertIn(f"`{f}`", note)
        self.assertNotIn("bin/ao", note)
        self.assertIn("ao sync", note)
        self.assertIn("changes guard code", ar.guard_note([".github/workflows/ci.yml"]))
        self.assertNotIn("ao sync", ar.guard_note([".github/workflows/ci.yml"]))


class SendBackTest(unittest.TestCase):
    def test_each_kind_of_item_goes_back_to_the_right_step(self):
        self.assertIn("add `agent:spec`", ak.send_back(raw(4, ["agent:spec", "agent:blocked"])))
        self.assertIn("add `agent:spec`", ak.send_back(raw(4, ["agent:needs-plan"])))
        self.assertIn("add `agent:ready`", ak.send_back(raw(4, ["agent:wip"])))
        self.assertIn("add `agent:fix`", ak.send_back(raw(6, ["agent:validate"], "pr")))


class AfterTest(unittest.TestCase):
    ENV = {"RUN_URL": "https://github.com/me/proj/actions/runs/1", "DEFAULT_BRANCH": "main", "STARTED_AT": "2026-12-09T00:00:00Z"}

    def env(self, **kw):
        return dict(self.ENV, **kw)

    def test_a_passing_guard_change_is_flagged_for_the_person(self):
        gh = FakeGitHub([raw(6, ["agent:validate"], "pr")], prs={6: pr(6)}, files={6: ["kit/managed/scripts/agent/agentkit.py"]})
        verdict = json.dumps(JudgeTest.PASS)
        ar.after(gh, self.env(MODE="validate", NUMBER="6", AGENT_OUTCOME="success", STRUCTURED=verdict, VERIFY_EXIT="0"))
        self.assertIn("changes guard code", gh.comments(6)[-1]["body"])

    def test_validation_pass_goes_to_the_person(self):
        gh = FakeGitHub([raw(6, ["agent:validate"], "pr")], prs={6: pr(6)})
        did = ar.after(gh, self.env(MODE="validate", NUMBER="6", AGENT_OUTCOME="success", VERIFY_EXIT="0",
                                    STRUCTURED=json.dumps(JudgeTest.PASS)))
        self.assertEqual(did, ["passed: ready for review"])
        self.assertIn(("ready", 6), gh.log)
        self.assertEqual(gh.labels(6), {"agent:review"})
        self.assertTrue(gh.comments(6)[0]["body"].startswith(ak.VALIDATE_TAG + " pass"))
        self.assertIn(("dispatch", "", "auto"), gh.log)

    def test_validation_fail_goes_back_once_then_to_the_person(self):
        gh = FakeGitHub([raw(6, ["agent:validate"], "pr")], prs={6: pr(6)})
        fail = dict(JudgeTest.PASS, verdict="fail", findings=[{"severity": "blocking", "where": "a.py:3", "problem": "no test", "fix": "add one"}])
        e = self.env(MODE="validate", NUMBER="6", AGENT_OUTCOME="success", VERIFY_EXIT="0", STRUCTURED=json.dumps(fail))
        self.assertEqual(ar.after(gh, e), ["failed: sent back for a fix"])
        self.assertEqual(gh.labels(6), {"agent:fix"})
        self.assertIn(("dispatch", "6", "fix"), gh.log)
        self.assertIn("**blocking** `a.py:3`: no test Fix: add one", gh.comments(6)[0]["body"])
        gh.label(6, add=["agent:validate"], remove=["agent:fix"])  # the fix run hands back to validation
        self.assertEqual(ar.after(gh, e), ["failed again: escalated"])
        self.assertEqual(gh.labels(6), {"agent:blocked"})

    def test_a_failing_verify_overrides_a_passing_verdict(self):
        gh = FakeGitHub([raw(6, ["agent:validate"], "pr")], prs={6: pr(6)})
        ar.after(gh, self.env(MODE="validate", NUMBER="6", AGENT_OUTCOME="success", VERIFY_EXIT="1", STRUCTURED=json.dumps(JudgeTest.PASS)))
        self.assertNotIn(("ready", 6), gh.log)
        self.assertIn("**scripts/verify:** FAILED", gh.comments(6)[0]["body"])

    def test_work_that_opened_a_pr_goes_to_validation(self):
        gh = FakeGitHub([raw(3, ["agent:review"])], prs={9: pr(9, "claude/issue-3-x", labels=["agent:validate"])})
        self.assertEqual(ar.after(gh, self.env(MODE="work", NUMBER="3", AGENT_OUTCOME="success")), ["PR #9 to validation"])
        self.assertIn(("dispatch", "9", "validate"), gh.log)

    def test_work_without_a_hand_off_is_released_then_escalated(self):
        gh = FakeGitHub([raw(3, ["agent:wip"])])
        e = self.env(MODE="work", NUMBER="3", AGENT_OUTCOME="failure")
        self.assertEqual(ar.after(gh, e), ["released for a retry"])
        self.assertEqual(gh.labels(3), {"agent:ready"})
        self.assertNotIn("dispatch", [x[0] for x in gh.log])  # after a failure, wait for the schedule
        self.assertEqual(ar.after(gh, e), ["escalated"])
        self.assertEqual(gh.labels(3), {"agent:blocked"})

    def test_the_usage_limit_pauses_without_counting(self):
        gh = FakeGitHub([raw(3, ["agent:wip"])])
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write('{"result": "Claude usage limit reached. Your limit resets at 5pm"}')
        try:
            e = self.env(MODE="work", NUMBER="3", AGENT_OUTCOME="failure", EXECUTION_FILE=f.name)
            for _ in range(3):
                self.assertEqual(ar.after(gh, e), ["paused (usage limit)"])
        finally:
            os.unlink(f.name)
        self.assertEqual(gh.labels(3), {"agent:ready"})

    def test_a_question_or_a_spec_hands_back_to_the_person(self):
        gh = FakeGitHub([raw(3, ["agent:blocked"])])
        self.assertEqual(ar.after(gh, self.env(MODE="work", NUMBER="3", AGENT_OUTCOME="success")), ["handed back to a person"])
        gh = FakeGitHub([raw(4, ["agent:proposed"])])
        gh._comments[4] = [{"body": ak.SPEC_TAG + "\n…", "created_at": "2026-12-09T01:00:00Z"}]
        self.assertEqual(ar.after(gh, self.env(MODE="spec", NUMBER="4", AGENT_OUTCOME="success")), ["spec posted"])

    def test_a_question_on_a_pr_is_pushed_by_the_runner(self):
        """agent-events only hears issue labels, so the runner pushes when a fix run asks on a PR; on an issue it doesn't."""
        pushed = []
        orig_push, orig_trail = ar.push, ar.ak.agent_trail
        ar.push = lambda *a: pushed.append(a)
        ar.ak.agent_trail = lambda repo, n, body="": {"question": "Keep the old import path?"}
        try:
            gh = FakeGitHub([raw(7, ["agent:blocked"], kind="pr")])
            self.assertEqual(ar.after(gh, self.env(MODE="fix", NUMBER="7", AGENT_OUTCOME="success")), ["handed back to a person"])
            gh = FakeGitHub([raw(3, ["agent:blocked"])])
            ar.after(gh, self.env(MODE="work", NUMBER="3", AGENT_OUTCOME="success"))
        finally:
            ar.push, ar.ak.agent_trail = orig_push, orig_trail
        self.assertEqual(len(pushed), 1)
        self.assertIn("PR #7", pushed[0][0])
        self.assertIn("Keep the old import path?", pushed[0][1])
        self.assertEqual(pushed[0][3], "high")

    def test_a_spec_that_fails_twice_goes_back_to_the_spec_writer(self):
        gh = FakeGitHub([raw(4, ["agent:spec"])])
        e = self.env(MODE="spec", NUMBER="4", AGENT_OUTCOME="failure")
        self.assertEqual(ar.after(gh, e), ["released for a retry"])
        self.assertEqual(ar.after(gh, e), ["escalated"])
        self.assertEqual(gh.labels(4), {"agent:blocked"}, "agent:spec comes off, so adding it again starts a run")
        self.assertIn("add `agent:spec`", gh.comments(4)[-1]["body"])
        self.assertNotIn("agent:ready", gh.comments(4)[-1]["body"])

    def test_an_old_spec_doesnt_count(self):
        gh = FakeGitHub([raw(4, ["agent:spec"])])
        gh._comments[4] = [{"body": ak.SPEC_TAG + "\n…", "created_at": "2026-12-01T00:00:00Z"}]
        self.assertEqual(ar.after(gh, self.env(MODE="spec", NUMBER="4", AGENT_OUTCOME="failure")), ["released for a retry"])
        self.assertIn("agent:spec", gh.labels(4))


class GroomTest(unittest.TestCase):
    STARTED = "2026-12-20T13:47:00Z"

    def env(self, **kw):
        return {"MODE": "groom", "NUMBER": "", "STARTED_AT": self.STARTED, "AGENT_OUTCOME": "success", **kw}

    def test_the_weekly_run_proposes_a_few_issues_in_auto_mode(self):
        out = ar.groom_plan(OPTS)
        self.assertEqual((out["mode"], out["number"], out["prompt"]), ("groom", "", "/groom 2"))
        self.assertIn("--permission-mode auto", out["claude_args"])
        self.assertIn("--max-turns 40", out["claude_args"])

    def test_kit_option_sets_how_many_zero_is_review_only_and_off_is_off(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".claude").mkdir()
            (Path(d) / ".claude" / "agent-kit.json").write_text(json.dumps({"options": {"groom": "off"}}))
            self.assertEqual(ar.groom_plan(ar.options(d))["mode"], "none")
            (Path(d) / ".claude" / "agent-kit.json").write_text(json.dumps({"options": {"groom": 0}}))
            self.assertEqual(ar.groom_plan(ar.options(d))["prompt"], "/groom 0")  # the review issue, no proposals
            (Path(d) / ".claude" / "agent-kit.json").write_text(json.dumps({"options": {"groom": 4}}))
            self.assertEqual(ar.groom_plan(ar.options(d))["prompt"], "/groom 4")
        self.assertEqual(ar.options("/nonexistent")["groom"], ar.GROOM)

    def test_new_proposals_are_reported_and_old_ones_are_not(self):
        gh = FakeGitHub([raw(7, ["agent:proposed"], created="2026-12-20T13:50:00Z"),
                         raw(8, ["agent:proposed"], created="2026-12-20T13:52:00Z"),
                         raw(3, ["agent:proposed"], created="2026-12-01T00:00:00Z"),
                         raw(9, ["agent:ready"], created="2026-12-20T13:55:00Z")])
        gh.review = {"number": 2, "html_url": "https://github.com/me/proj/issues/2", "updated_at": "2026-12-20T13:58:00Z"}
        pushed = []
        orig, ar.push = ar.push, lambda *a: pushed.append(a)
        try:
            self.assertEqual(ar.after(gh, self.env()), ["2 new proposal(s): #7, #8", "review issue updated"])
        finally:
            ar.push = orig
        self.assertEqual(gh.log, [], "grooming changes no labels and starts nothing")
        title, message, url, priority = pushed[0][:4]
        self.assertIn("weekly review", title)
        self.assertIn("#7 t7", message)
        self.assertEqual((url, priority), ("https://github.com/me/proj/issues/2", "default"))

    def test_nothing_new_a_failure_and_the_usage_limit_are_told_apart(self):
        gh = FakeGitHub([raw(3, ["agent:proposed"])])
        self.assertEqual(ar.after(gh, self.env()), ["groomed: nothing new to propose"])
        self.assertIn("failed", ar.after(gh, self.env(AGENT_OUTCOME="failure"))[0])
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump([{"type": "result", "result": "Claude usage limit reached"}], fh)
        try:
            self.assertIn("usage limit", ar.after(gh, self.env(AGENT_OUTCOME="failure", EXECUTION_FILE=fh.name))[0])
        finally:
            os.unlink(fh.name)
        self.assertEqual(gh.log, [])

    def test_the_report_comes_from_the_agents_last_message(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump([{"type": "assistant"}, {"type": "result", "result": " Shipped: #4\n", "num_turns": 9}], fh)
        try:
            self.assertEqual(ar.result_text(fh.name), "Shipped: #4")
        finally:
            os.unlink(fh.name)
        self.assertEqual(ar.result_text(""), "")


class DailyCapTest(unittest.TestCase):
    def test_the_cap_stops_runs_but_not_one_you_start_by_hand(self):
        gh = FakeGitHub([])
        planned = {"mode": "work", "number": "4", "ref": "", "reason": "top of the queue"}
        gh.runs_today = 11
        self.assertEqual(ar.apply_daily_cap(dict(planned), gh, OPTS, False)["mode"], "work")
        gh.runs_today = 12
        out = ar.apply_daily_cap(dict(planned), gh, OPTS, False)
        self.assertEqual(out["mode"], "none")
        self.assertIn("daily cap", out["reason"])
        self.assertEqual(ar.apply_daily_cap(dict(planned), gh, OPTS, True)["mode"], "work")
        self.assertEqual(ar.apply_daily_cap(dict(planned), gh, dict(OPTS, max_runs_per_day=0), False)["mode"], "work")

    def test_only_runs_whose_agent_step_ran_count(self):
        ran = [{"steps": [{"name": "Plan", "conclusion": "success"}, {"name": "Agent", "conclusion": "failure"}]}]
        idle = [{"steps": [{"name": "Plan", "conclusion": "success"}, {"name": "Agent", "conclusion": "skipped"}]}]
        runs = [{"id": 1, "status": "completed", "conclusion": "success", "jobs": ran},
                {"id": 2, "status": "completed", "conclusion": "success", "jobs": idle},
                {"id": 3, "status": "completed", "conclusion": "skipped", "jobs": ran},
                {"id": 4, "status": "completed", "conclusion": "failure", "jobs": ran}]
        self.assertEqual(ar.count_agent_runs(runs, lambda r: r["jobs"], 10), 2)
        self.assertEqual(ar.count_agent_runs(runs, lambda r: r["jobs"], 1), 1)

    def test_one_push_when_the_cap_is_reached(self):
        pushed = []
        orig, ar.push = ar.push, lambda *a: pushed.append(a)
        try:
            for before in (10, 11, 12):
                ar.after_cap({"RUNS_TODAY": str(before), "MAX_RUNS": "12", "GITHUB_REPOSITORY": REPO})
            ar.after_cap({})
        finally:
            ar.push = orig
        self.assertEqual(len(pushed), 1)
        self.assertIn("daily cap", pushed[0][0])


class WorkflowTest(unittest.TestCase):
    TEXT = (ROOT / "kit" / "managed" / ".github" / "workflows" / "agent-run.yml").read_text()

    def test_guards_in_the_workflow(self):
        t = self.TEXT
        self.assertIn("vars.AGENT_RUNNER == 'on'", t)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", t)  # no forks
        self.assertIn("group: agent-run", t)
        self.assertIn("timeout-minutes: 75", t)  # the agent step
        self.assertIn("persist-credentials: false", t)
        self.assertIn('"$RUNNER_TEMP/agent-kit/agent-run" plan', t)  # decisions from the default branch's copy
        self.assertIn('"$RUNNER_TEMP/agent-kit/agent-run" after', t)
        # the Claude login reaches only the agent step; no event text is ever interpolated into a script
        self.assertEqual(t.count("secrets.CLAUDE_CODE_OAUTH_TOKEN }}"), 1)
        for bad in ("github.event.issue.title", "github.event.issue.body", "github.event.comment", "github.event.pull_request.title"):
            self.assertNotIn(bad, t)

    def test_the_weekly_grooming_schedule_matches_the_runner(self):
        self.assertIn(f'- cron: "{ar.GROOM_SCHEDULE}"', self.TEXT)
        self.assertIn("SCHEDULE: ${{ github.event.schedule }}", self.TEXT)
        self.assertIn("options: [auto, spec, work, fix, validate, groom]", self.TEXT)
        self.assertIn("RUNS_TODAY: ${{ steps.plan.outputs.runs_today }}", self.TEXT)
        self.assertIn("      - name: Agent\n", self.TEXT)  # the daily cap counts runs by this step's name

    def test_only_the_runners_own_bot_may_start_the_agent(self):
        import re
        bots = re.findall(r"^\s*allowed_bots:\s*(\S+)", self.TEXT, re.M)
        self.assertEqual(bots, ["github-actions"])  # never '*', never another bot
        self.assertNotIn("allowed_non_write_users", self.TEXT)


if __name__ == "__main__":
    unittest.main()
