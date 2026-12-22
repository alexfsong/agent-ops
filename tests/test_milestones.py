"""gh-agent's milestone commands (plan, checkpoint, ask, claim, spec --approved), against a fake GitHub and a real git remote."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit" / "managed" / "scripts" / "agent"))
import agentkit as ak  # noqa: E402

_loader = importlib.machinery.SourceFileLoader("gh_agent", str(ROOT / "kit" / "managed" / "scripts" / "agent" / "gh-agent"))
gha = importlib.util.module_from_spec(importlib.util.spec_from_loader("gh_agent", _loader))
_loader.exec_module(gha)

REPO, OWNER = "me/proj", {"login": "me", "type": "User"}
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
PLAN = "## Outcome\nx\n\n## Slices\n- [x] S1: one\n- [ ] S2: two\n"


class FakeApi:
    """Just enough of the REST API: issues with labels and comments, and pulls."""

    def __init__(self):
        self.items = {3: {"number": 3, "title": "Web app", "state": "open", "labels": ["type:milestone", "agent:ready"], "comments": []}}
        self.prs, self.next_id = [], 100

    def raw(self, n):
        i = self.items[n]
        return {**i, "labels": [{"name": x} for x in i["labels"]], "html_url": f"https://x/{n}", "user": OWNER,
                "author_association": "OWNER", "updated_at": ak.now_utc().isoformat()}

    def __call__(self, method, path, body=None, params=None):
        path = path.replace(f"repos/{REPO}/", "")
        if m := re.fullmatch(r"issues/comments/(\d+)", path):
            c = next(c for i in self.items.values() for c in i["comments"] if c["id"] == int(m.group(1)))
            c["body"] = body["body"]
            return c
        if m := re.fullmatch(r"issues/(\d+)/comments", path):
            cs = self.items[int(m.group(1))]["comments"]
            if method == "POST":
                self.next_id += 1
                cs.append({"id": self.next_id, "body": body["body"], "user": OWNER, "author_association": "OWNER",
                           "created_at": ak.now_utc().isoformat()})
            return cs
        if m := re.fullmatch(r"issues/(\d+)", path):
            return self.raw(int(m.group(1)))
        if path == "pulls" and method == "GET":
            return self.prs
        if path == "pulls":
            self.items[9] = {"number": 9, "title": body["title"], "state": "open", "labels": [], "comments": []}
            self.prs.append({"number": 9, "html_url": "https://x/9", **body})
            return self.prs[0]
        if path == "pulls/9":
            if method == "GET":
                return {**self.prs[0], "head": {"ref": self.prs[0]["head"]}}
            self.prs[0].update(body)
            return self.prs[0]
        raise AssertionError((method, path))

    def add(self, repo, n, labels):
        self.items[n]["labels"] = sorted(set(self.items[n]["labels"]) | set(labels))

    def remove(self, repo, n, labels):
        self.items[n]["labels"] = [x for x in self.items[n]["labels"] if x not in labels]


class MilestoneCommandsTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.tmp, self.repo = tmp, tmp / "work"
        self.sh("git", "init", "-q", "--bare", "-b", "main", str(tmp / "origin.git"), cwd=tmp)
        self.sh("git", "clone", "-q", str(tmp / "origin.git"), str(self.repo), cwd=tmp)
        self.sh("git", "checkout", "-q", "-B", "main")
        (self.repo / ".gitignore").write_text(".claude/state/\n")
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-q", "-m", "init")
        self.sh("git", "push", "-q", "origin", "main")
        self.sh("git", "switch", "-q", "-c", "claude/milestone-3-web-app")
        (tmp / "plan.md").write_text(PLAN)
        (tmp / "body.md").write_text("## Try this\n1. Open it\n")
        self.api = FakeApi()
        cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        for name, new in (("api", self.api), ("api_list", lambda p, params=None, limit=0: self.api("GET", p)),
                          ("add_labels", self.api.add), ("remove_labels", self.api.remove), ("repo_slug", lambda cwd=None: REPO),
                          ("comment", lambda r, n, b: self.api("POST", f"repos/{r}/issues/{n}/comments", {"body": b}))):
            p = mock.patch.object(ak, name, new)
            p.start()
            self.addCleanup(p.stop)

    def sh(self, *cmd, cwd=None):
        return subprocess.run(cmd, cwd=cwd or self.repo, check=True, env=ENV, capture_output=True, text=True).stdout

    def gha(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["gh-agent", *args]), contextlib.redirect_stdout(out):
            gha.main()
        return out.getvalue()

    def checkpoint(self):
        return self.gha("checkpoint", "3", "--title", "feat: web app", "--plan-file", str(self.tmp / "plan.md"),
                        "--body-file", str(self.tmp / "body.md"))

    def test_the_whole_hand_over(self):
        self.gha("claim", "3")
        self.assertEqual(self.api.items[3]["labels"], ["agent:milestone", "agent:wip", "type:milestone"])
        self.assertEqual(self.api.items[3]["comments"], [], "a comment per run would be noise")
        self.gha("plan", "3", "--plan-file", str(self.tmp / "plan.md"))
        (self.repo / "a.txt").write_text("1\n")
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-q", "-m", "S1")
        self.assertIn("1 of 2 slices", self.checkpoint())
        pr = self.api.prs[0]
        self.assertTrue(pr["draft"])
        self.assertTrue(pr["body"].startswith("Closes #3"))
        self.assertEqual(self.api.items[9]["labels"], ["agent:validate", "type:milestone"])
        self.assertEqual(self.api.items[3]["labels"], ["agent:milestone", "type:milestone"])
        self.assertIn("claude/milestone-3-web-app", self.sh("git", "ls-remote", "--heads", "origin"))
        self.assertEqual(ak.load_claim(self.repo.resolve())["status"], "checkpoint")
        # the next batch updates the same plan and the same PR
        (self.tmp / "plan.md").write_text(PLAN.replace("- [ ]", "- [x]"))
        self.checkpoint()
        plans = [c for c in self.api.items[3]["comments"] if c["body"].startswith(ak.PLAN_TAG)]
        self.assertEqual((len(plans), len(self.api.prs), ak.plan_progress(plans[0]["body"])), (1, 1, (2, 2)))

    def test_it_refuses_other_branches_dirty_trees_and_plans_without_slices(self):
        (self.repo / "b.txt").write_text("1\n")
        with self.assertRaisesRegex(SystemExit, "commit"):
            self.checkpoint()
        (self.repo / "b.txt").unlink()
        (self.tmp / "plan.md").write_text("## Slices\nsoon\n")
        with self.assertRaisesRegex(SystemExit, "Slices"):
            self.checkpoint()
        self.sh("git", "switch", "-q", "main")
        with self.assertRaisesRegex(SystemExit, "claude/milestone-3"):
            self.checkpoint()
        self.assertEqual(self.api.prs, [])

    def test_a_fix_from_a_session_goes_back_to_the_validator(self):
        self.checkpoint()
        self.api.items[9]["labels"] = ["agent:blocked", "agent:fix", "agent:milestone"]
        with mock.patch.dict(os.environ, {"AGENT_RUNNER": ""}):
            self.assertIn("validation", self.gha("fixed", "9", "--body", "ran it in a browser"))
        self.assertEqual(self.api.items[9]["labels"], ["agent:milestone", "agent:validate"])
        self.api.prs[0]["head"] = "claude/issue-3-x"
        with mock.patch.dict(os.environ, {"AGENT_RUNNER": ""}):
            self.assertIn("review", self.gha("fixed", "9", "--body", "done"))

    def test_questions(self):
        self.gha("claim", "3")
        self.gha("ask", "3", "Mail or not?")
        self.assertNotIn("agent:blocked", self.api.items[3]["labels"])
        self.assertTrue(self.api.items[3]["comments"][-1]["body"].startswith(ak.ASK_TAG))
        self.gha("block", "3", "Which account?")
        self.assertEqual(self.api.items[3]["labels"], ["agent:blocked", "agent:milestone", "type:milestone"])
        self.assertIn("Answer in a comment here", self.api.items[3]["comments"][-1]["body"])
        self.assertFalse(ak.is_answered(self.api.items[3]["comments"]))

    def test_a_spec_for_an_approved_issue_asks_for_nothing(self):
        (self.tmp / "s.md").write_text("## Goal\nx\n")
        self.gha("spec", "3", "--approved", "--body-file", str(self.tmp / "s.md"))
        self.assertNotIn("agent:proposed", self.api.items[3]["labels"])
        self.assertTrue(ak.is_specified("", self.api.items[3]["comments"]))
        self.assertNotIn("To approve", self.api.items[3]["comments"][-1]["body"])


if __name__ == "__main__":
    unittest.main()
