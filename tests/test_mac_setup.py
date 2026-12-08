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
  api*) echo "[]" ;;
esac''',
}


class MacSetupTest(unittest.TestCase):
    def test_full_run_with_defaults_is_idempotent(self):
        tmp = Path(tempfile.mkdtemp())
        home, bin_dir, log = tmp / "home", tmp / "bin", tmp / "stub.log"
        home.mkdir()
        bin_dir.mkdir()
        for name, body in STUBS.items():
            f = bin_dir / name
            f.write_text("#!/usr/bin/env bash\n" + body + "\n")
            f.chmod(f.stat().st_mode | stat.S_IEXEC)
        (home / ".zshrc").write_text("export EDITOR=vim\n")
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ['PATH']}", STUB_LOG=str(log),
                   AO_SETUP_ANY_OS="1", AO_OBS_ENV=str(tmp / "obs.env"))
        env.pop("AGENT_NTFY_URL", None)
        run = lambda: subprocess.run([str(ROOT / "ops" / "mac" / "setup.sh"), "--yes", "--skip-docker"], env=env,
                                     capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        r = run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        settings = json.loads((home / ".claude" / "settings.json").read_text())["env"]
        self.assertRegex(settings["AGENT_NTFY_URL"], r"^https://ntfy\.sh/agent-ops-[0-9a-f]{24}$")
        self.assertEqual(settings["OTEL_EXPORTER_OTLP_ENDPOINT"], "http://localhost:4318")
        self.assertNotIn("OTEL_RESOURCE_ATTRIBUTES", settings)
        self.assertTrue((home / ".local" / "bin" / "ao").resolve().samefile(ROOT / "bin" / "ao"))
        rc = (home / ".zshrc").read_text()
        self.assertTrue(rc.startswith("export EDITOR=vim\n"))
        self.assertEqual(rc.count(">>> agent-ops >>>"), 1)
        obs = (tmp / "obs.env").read_text()
        self.assertEqual(oct((tmp / "obs.env").stat().st_mode & 0o777), "0o600")
        self.assertNotIn("change-me", obs)
        self.assertIn(f"NTFY_URL={settings['AGENT_NTFY_URL']}", obs)
        calls = log.read_text()
        self.assertIn("curl", calls)  # the test notification
        self.assertNotIn("security add-generic-password", calls)  # Keychain steps default to "no"
        # Second run: nothing new is written, the ntfy topic is kept.
        before = ((home / ".zshrc").read_text(), obs, settings["AGENT_NTFY_URL"])
        r = run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = json.loads((home / ".claude" / "settings.json").read_text())["env"]
        self.assertEqual(before, ((home / ".zshrc").read_text(), (tmp / "obs.env").read_text(), after["AGENT_NTFY_URL"]))
        self.assertIn("already exporting", r.stdout)


if __name__ == "__main__":
    unittest.main()
