"""Per-project kit options (projects.json kit_options → .claude/agent-kit.json): allow_default_push, session_start."""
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
sys.path.insert(0, str(ROOT / "kit" / "managed" / "scripts" / "agent"))
import agentkit as ak  # noqa: E402

_loader = importlib.machinery.SourceFileLoader("ao_opts", str(ROOT / "bin" / "ao"))
_spec = importlib.util.spec_from_loader("ao_opts", _loader)
ao = importlib.util.module_from_spec(_spec)
_loader.exec_module(ao)

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def sh(*cmd, cwd):
    subprocess.run(cmd, cwd=cwd, check=True, env=GIT_ENV, capture_output=True)


class AllowDefaultPushTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.origin, self.repo = tmp / "origin.git", tmp / "work"
        sh("git", "init", "-q", "--bare", "-b", "main", str(self.origin), cwd=tmp)
        sh("git", "clone", "-q", str(self.origin), str(self.repo), cwd=tmp)
        sh("git", "checkout", "-q", "-b", "main", cwd=self.repo)
        (self.repo / "app.py").write_text("print('hi')\n")
        sh("git", "add", "-A", cwd=self.repo)
        sh("git", "commit", "-q", "-m", "init", cwd=self.repo)
        sh("git", "push", "-q", "origin", "main", cwd=self.repo)

    def options(self, opts):
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude" / "agent-kit.json").write_text(json.dumps({"kit_version": "x", "options": opts}))
        sh("git", "add", "-A", cwd=self.repo)
        sh("git", "commit", "-q", "-m", "kit", cwd=self.repo)
        sh("git", "push", "-q", "origin", "main", cwd=self.repo)

    def commit(self, rel, text="x\n"):
        f = self.repo / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        sh("git", "add", "-A", cwd=self.repo)
        sh("git", "commit", "-q", "-m", f"change {rel}", cwd=self.repo)

    def blocked(self, cmd):
        return ak.check_bash(cmd, str(self.repo), [])

    def test_only_listed_paths_go_straight_to_main(self):
        self.options({"allow_default_push": ["digests/**", "state/**"]})
        self.commit("digests/2026-12-08-ai.md")
        self.commit("state/runs/2026-12-08/out.json")
        for cmd in ("git push origin main", "git push", "git push origin HEAD:main", "git push -u origin main"):
            self.assertIsNone(self.blocked(cmd), cmd)
        self.assertTrue(self.blocked("git push --force origin main"))
        self.assertTrue(self.blocked("git push origin +main"))
        self.commit("app.py", "print('changed')\n")
        self.assertTrue(self.blocked("git push origin main"), "a code change must not reach main")
        self.assertTrue(self.blocked("git push"))

    def test_no_option_means_no_exception(self):
        self.commit("digests/a.md")
        self.assertTrue(self.blocked("git push origin main"))

    def test_not_a_fast_forward_is_refused(self):
        self.options({"allow_default_push": ["digests/**"]})
        sh("git", "checkout", "-q", "-b", "other", "HEAD~1", cwd=self.repo)
        self.commit("digests/other.md")
        sh("git", "update-ref", "refs/remotes/origin/main", "HEAD", cwd=self.repo)
        sh("git", "checkout", "-q", "main", cwd=self.repo)
        self.commit("digests/mine.md")
        self.assertTrue(self.blocked("git push origin main"))

    def test_kit_options_file_is_a_guardrail(self):
        self.assertTrue(ak.check_path(str(self.repo / ".claude" / "agent-kit.json"), True))


class GuardExemptTest(unittest.TestCase):
    """agent-ops lets agents edit the kit's source (kit/, stacks/) by PR; its own live copies stay guarded."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        sh("git", "init", "-q", str(self.repo), cwd=self.repo)
        (self.repo / ".claude").mkdir()
        (self.repo / "kit" / "managed" / "scripts" / "agent").mkdir(parents=True)

    def options(self, opts):
        (self.repo / ".claude" / "agent-kit.json").write_text(json.dumps({"kit_version": "x", "options": opts}))

    def write(self, rel):
        return ak.check_tool("Write", {"file_path": str(self.repo / rel)}, str(self.repo), str(self.repo))

    def bash(self, cmd):
        return ak.check_tool("Bash", {"command": cmd}, str(self.repo), str(self.repo))

    def test_without_the_option_kit_copies_are_guarded(self):
        self.assertTrue(self.write("kit/managed/scripts/agent/agentkit.py"))

    def test_exempt_folders_are_writable_and_live_copies_are_not(self):
        self.options({"guard_exempt": ["kit/", "stacks/"]})
        for rel in ("kit/managed/scripts/agent/agentkit.py", "kit/managed/.github/workflows/agent-run.yml",
                    "kit/managed/.claude/hooks/kit/guard.py", "stacks/python/guard-patterns"):
            self.assertIsNone(self.write(rel), rel)
        for rel in ("scripts/agent/agentkit.py", ".github/workflows/agent-run.yml", ".claude/hooks/kit/guard.py",
                    ".claude/settings.json", ".claude/agent-kit.json", "scripts/verify"):
            self.assertTrue(self.write(rel), rel)
        self.assertIsNone(self.bash("sed -i s/a/b/ kit/managed/scripts/agent/gh-agent"))
        self.assertIsNone(self.bash("git mv kit/managed/scripts/agent/a kit/managed/scripts/agent/b"))
        self.assertTrue(self.bash("cp kit/managed/scripts/agent/gh-agent scripts/agent/gh-agent"))
        self.assertTrue(self.bash("echo x > scripts/agent/gh-agent"))

    def test_the_exemption_cant_reach_live_copies(self):
        self.options({"guard_exempt": ["kit/", ".claude", "scripts", "../x"]})
        self.assertTrue(self.write(".claude/hooks/kit/guard.py"))
        self.assertTrue(self.write("scripts/agent/agentkit.py"), "a root folder can't exempt the live copies")
        self.assertTrue(self.write("kit/../scripts/agent/agentkit.py"))
        (self.repo / "kit" / "link").symlink_to(self.repo / "scripts", target_is_directory=True)
        (self.repo / "scripts" / "agent").mkdir(parents=True)
        self.assertTrue(self.write("kit/link/agent/agentkit.py"), "a symlink out of kit/ is still guarded")


class QuietSessionStartTest(unittest.TestCase):
    def run_hook(self, options):
        tmp = Path(tempfile.mkdtemp())
        sh("git", "init", "-q", str(tmp), cwd=tmp)
        ao.install(tmp, "generic", "demo", options=options)
        r = subprocess.run([sys.executable, str(tmp / ".claude" / "hooks" / "kit" / "session_start.py")], input='{"source": "startup"}',
                           capture_output=True, text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=str(tmp), AGENT_REPO="someone/demo"),
                           timeout=60)
        return tmp, r.stdout

    def test_quiet_prints_nothing_without_a_claim(self):
        _, out = self.run_hook({"session_start": "quiet"})
        self.assertEqual(out.strip(), "")

    def test_install_writes_keeps_and_clears_options(self):
        tmp, _ = self.run_hook({"session_start": "quiet"})
        meta = lambda: json.loads((tmp / ".claude" / "agent-kit.json").read_text())
        self.assertEqual(meta()["options"], {"session_start": "quiet"})
        ao.install(tmp, "generic", "demo")  # options=None: keep what the checkout has
        self.assertEqual(meta()["options"], {"session_start": "quiet"})
        ao.install(tmp, "generic", "demo", options={})  # projects.json says none: clear
        self.assertNotIn("options", meta())


if __name__ == "__main__":
    unittest.main()
