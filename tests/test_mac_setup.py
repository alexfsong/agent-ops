"""ops/mac/setup.sh, run against a throwaway HOME with stand-ins for brew, gh, claude, security and curl."""
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUBS = {
    "brew": 'echo "brew $*" >> "$STUB_LOG"',
    "security": 'echo "security $*" >> "$STUB_LOG"',
    "curl": 'echo "curl $*" >> "$STUB_LOG"',
    "claude": 'echo "9.9.9 (Claude Code)"',
    "gh": '''echo "gh $*" >> "$STUB_LOG"
case "$1 $2" in
  "auth status"|"auth setup-git") exit 0 ;;
  "api user") echo tester ;;
  "repo clone") mkdir -p "$4/.git" ;;
  "secret set") echo "gh stdin: $(cat)" >> "$STUB_LOG" ;;
  api*) echo "[]" ;;
esac''',
}


class MacSetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tmp = Path(tempfile.mkdtemp())
        self.home, bin_dir, self.log = tmp / "home", tmp / "bin", tmp / "stub.log"
        self.home.mkdir()
        bin_dir.mkdir()
        for name, body in STUBS.items():
            f = bin_dir / name
            f.write_text("#!/usr/bin/env bash\n" + body + "\n")
            f.chmod(f.stat().st_mode | stat.S_IEXEC)
        (self.home / ".zshrc").write_text("export EDITOR=vim\n")
        self.env = dict(os.environ, HOME=str(self.home), PATH=f"{bin_dir}:{os.environ['PATH']}", STUB_LOG=str(self.log),
                        AO_SETUP_ANY_OS="1")
        self.env.pop("AGENT_NTFY_URL", None)

    def run_setup(self, *args):
        r = subprocess.run([str(ROOT / "ops" / "mac" / "setup.sh"), "--yes", *args], env=self.env,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def settings(self):
        return json.loads((self.home / ".claude" / "settings.json").read_text())["env"]

    def test_setup_is_idempotent(self):
        r = self.run_setup()
        env = self.settings()
        self.assertRegex(env["AGENT_NTFY_URL"], r"^https://ntfy\.sh/agent-ops-[0-9a-f]{24}$")
        self.assertNotIn("OTEL_EXPORTER_OTLP_ENDPOINT", env)
        self.assertTrue((self.home / ".local" / "bin" / "ao").resolve().samefile(ROOT / "bin" / "ao"))
        rc = (self.home / ".zshrc").read_text()
        self.assertTrue(rc.startswith("export EDITOR=vim\n"))
        self.assertEqual(rc.count(">>> agent-ops >>>"), 1)
        calls = self.log.read_text()
        self.assertIn("curl", calls)  # the test notification
        self.assertNotIn("docker", calls)
        self.assertNotIn("security add-generic-password", calls)
        # Phone pushes: the topic goes to every active project's Actions secrets, on stdin, never on a command line.
        topic = env["AGENT_NTFY_URL"]
        sets = [ln for ln in calls.splitlines() if ln.startswith("gh secret set")]
        cfg = json.loads((ROOT / "projects.json").read_text())
        status = cfg.get("defaults", {}).get("status", "active")
        active = [p for p in cfg["projects"] if p.get("status", status) == "active"]
        self.assertEqual(len(sets), len(active))
        self.assertTrue(all(topic not in ln for ln in sets))
        self.assertIn(f"gh stdin: {topic}", calls)
        # Second run: nothing new is written, the ntfy topic is kept.
        before = ((self.home / ".zshrc").read_text(), topic)
        self.run_setup()
        self.assertEqual(before, ((self.home / ".zshrc").read_text(), self.settings()["AGENT_NTFY_URL"]))

    def test_stops_exporting_to_the_retired_local_dashboard(self):
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"env": {
            "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318", "CLAUDE_CODE_ENABLE_TELEMETRY": "1", "KEEP_ME": "1"}}))
        self.run_setup()
        env = self.settings()
        self.assertNotIn("OTEL_EXPORTER_OTLP_ENDPOINT", env)
        self.assertNotIn("CLAUDE_CODE_ENABLE_TELEMETRY", env)
        self.assertEqual(env["KEEP_ME"], "1")


if __name__ == "__main__":
    unittest.main()
