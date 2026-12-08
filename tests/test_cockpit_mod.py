"""The agent-cockpit mod (plugins/agent-cockpit): its manifest is sound, and its own tests pass under the engine.

The engine checks need the `claude` CLI. They are skipped where it isn't installed (CI, a stock Mac without Claude Code)."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "plugins" / "agent-cockpit"


class ManifestTest(unittest.TestCase):
    def test_manifest_and_module_are_where_the_engine_looks(self):
        manifest = json.loads((MOD / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(manifest["name"], "agent-cockpit")
        self.assertTrue((MOD / manifest["types"]).is_file())
        hooks = json.loads((MOD / "hooks" / "hooks.json").read_text())
        for module in hooks["modules"]:
            self.assertTrue((MOD / "hooks" / module).is_file(), module)

    def test_it_only_talks_to_the_session_tools(self):
        source = (MOD / "hooks" / "register.tsx").read_text()
        self.assertIn("const SERVER = 'claude-code-remote'", source)
        for call in ("$.http", "$.fs.", "$.process", "$.model", "$.prompt.submit"):
            self.assertNotIn(call, source)


@unittest.skipUnless(shutil.which("claude"), "the claude CLI isn't installed here")
class EngineTest(unittest.TestCase):
    def run_claude(self, *args):
        return subprocess.run(["claude", "plugin", *args, str(MOD)], capture_output=True, text=True, timeout=300)

    def test_validates(self):
        r = self.run_claude("validate")
        self.assertNotIn("Validation failed", r.stdout + r.stderr, r.stdout[-3000:])
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-3000:])

    def test_its_tests_pass(self):
        r = self.run_claude("test")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out[-3000:])
        self.assertRegex(out, r"\b\d+ pass\b")
        self.assertRegex(out, r"\b0 fail\b")


if __name__ == "__main__":
    unittest.main()
