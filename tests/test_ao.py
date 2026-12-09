"""The ao CLI: kit install/sync and settings merge. `python3 -m unittest discover tests`"""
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
_loader = importlib.machinery.SourceFileLoader("ao", str(ROOT / "bin" / "ao"))
_spec = importlib.util.spec_from_loader("ao", _loader)
ao = importlib.util.module_from_spec(_spec)
_loader.exec_module(ao)

PROJECT = {"name": "demo", "repo": "someone/demo", "weight": 1}


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)

    def test_install_is_idempotent_and_tags_project(self):
        first = ao.install(self.tmp, "generic", "demo")
        self.assertIn("CLAUDE.md", first)
        self.assertIn(".claude/settings.json", first)
        self.assertEqual(ao.install(self.tmp, "generic", "demo", check=True), [], "a second install should change nothing")
        settings = json.loads((self.tmp / ".claude" / "settings.json").read_text())
        self.assertEqual(settings["env"]["OTEL_RESOURCE_ATTRIBUTES"], "project=demo")
        for event in ("SessionStart", "PreToolUse", "Stop", "Notification"):
            self.assertIn(event, settings["hooks"])
        self.assertTrue(os.access(self.tmp / "scripts" / "agent" / "gh-agent", os.X_OK))

    def test_sync_keeps_user_settings_and_replaces_kit_hooks(self):
        claude = self.tmp / ".claude"
        claude.mkdir()
        mine = {"permissions": {"allow": ["Bash(make test)"]},
                "env": {"OTEL_RESOURCE_ATTRIBUTES": "project=old,team=me", "FOO": "1"},
                "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]},
                                   {"hooks": [{"type": "command", "command": "python3 x/.claude/hooks/kit/old.py"}]}]}}
        (claude / "settings.json").write_text(json.dumps(mine))
        ao.install(self.tmp, "generic", "demo")
        s = json.loads((claude / "settings.json").read_text())
        self.assertIn("Bash(make test)", s["permissions"]["allow"])
        self.assertEqual(s["env"]["FOO"], "1")
        self.assertEqual(s["env"]["OTEL_RESOURCE_ATTRIBUTES"], "project=demo,team=me")
        stop = [h["command"] for g in s["hooks"]["Stop"] for h in g["hooks"]]
        self.assertIn("echo mine", stop)
        self.assertFalse(any("old.py" in c for c in stop), "stale kit hooks should be replaced")
        self.assertTrue(any("stop_gate.py" in c for c in stop))

    def test_claude_md_block_is_replaced_not_duplicated(self):
        (self.tmp / "CLAUDE.md").write_text(f"# Mine\n\nnotes\n\n{ao.BLOCK_START} old -->\nold block\n{ao.BLOCK_END}\n\ntail\n")
        ao.install(self.tmp, "generic", "demo")
        text = (self.tmp / "CLAUDE.md").read_text()
        self.assertEqual(text.count(ao.BLOCK_START), 1)
        self.assertNotIn("old block", text)
        self.assertTrue(text.startswith("# Mine") and text.rstrip().endswith("tail"))


if __name__ == "__main__":
    unittest.main()
