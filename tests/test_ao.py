"""The ao CLI: kit install/sync, settings merge, telemetry labels, runner command. `python3 -m unittest discover tests`"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


class TelemetryLabelTest(unittest.TestCase):
    def test_settings_arg(self):
        flag, value = ao._settings_arg(PROJECT, "loop")
        self.assertEqual(flag, "--settings")
        self.assertEqual(json.loads(value), {"env": {"OTEL_RESOURCE_ATTRIBUTES": "project=demo,host.kind=loop"}})

    def test_telemetry_env_sets_no_labels(self):
        env = ao.telemetry_env("http://localhost:4318")
        self.assertNotIn("OTEL_RESOURCE_ATTRIBUTES", env)
        self.assertEqual(env["OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE"], "cumulative")


class RunnerCommandTest(unittest.TestCase):
    def run_cmd(self, environ, network_exists=True, home=None):
        home = Path(home or tempfile.mkdtemp())
        inspect = mock.Mock(returncode=0 if network_exists else 1)
        with mock.patch.dict(os.environ, environ, clear=True), mock.patch.object(ao.Path, "home", return_value=home), \
                mock.patch.object(ao.subprocess, "run", return_value=inspect), mock.patch.object(ao.sys, "platform", "linux"):
            return ao.runner_command(PROJECT, 7, 99, "agent-runner:latest")

    def test_secrets_only_by_name_and_local_collector_via_network(self):
        cmd, env = self.run_cmd({"CLAUDE_CODE_OAUTH_TOKEN": "tok-secret", "AGENT_RUNNER_GH_TOKEN": "gh-secret",
                                 "CLAUDE_CODE_ENABLE_TELEMETRY": "1", "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318"})
        joined = " ".join(cmd)
        self.assertNotIn("tok-secret", joined)
        self.assertNotIn("gh-secret", joined)
        self.assertEqual(env["GH_TOKEN"], "gh-secret")
        self.assertIn("--network agent-ops_default", joined)
        self.assertEqual(env["OTEL_EXPORTER_OTLP_ENDPOINT"], "http://otel-collector:4318")
        self.assertEqual(env["EXTRA_ALLOWED_HOSTS"], "otel-collector")
        self.assertEqual(env["OTEL_RESOURCE_ATTRIBUTES"], "project=demo,host.kind=runner")
        self.assertEqual((env["ITEM"], env["MAX_TURNS"], env["REPO"]), ("7", "99", "someone/demo"))
        self.assertEqual(cmd[-1], "agent-runner:latest")

    def test_telemetry_from_user_settings_and_skipped_without_collector(self):
        home = Path(tempfile.mkdtemp())
        (home / ".claude").mkdir()
        (home / ".claude" / "settings.json").write_text(json.dumps({"env": ao.telemetry_env("http://localhost:4318")}))
        cmd, env = self.run_cmd({"CLAUDE_CODE_OAUTH_TOKEN": "t", "GH_TOKEN": "g"}, network_exists=False, home=home)
        self.assertNotIn("OTEL_EXPORTER_OTLP_ENDPOINT", cmd)
        self.assertNotIn("--network", cmd)
        cmd, env = self.run_cmd({"CLAUDE_CODE_OAUTH_TOKEN": "t", "GH_TOKEN": "g"}, network_exists=True, home=home)
        self.assertIn("OTEL_EXPORTER_OTLP_ENDPOINT", cmd)
        self.assertEqual(env["OTEL_EXPORTER_OTLP_ENDPOINT"], "http://otel-collector:4318")

    def test_remote_collector_host_is_allowed_through_firewall(self):
        cmd, env = self.run_cmd({"CLAUDE_CODE_OAUTH_TOKEN": "t", "GH_TOKEN": "g", "EXTRA_ALLOWED_HOSTS": "example.org",
                                 "OTEL_EXPORTER_OTLP_ENDPOINT": "https://otel.example.net"})
        self.assertEqual(env["EXTRA_ALLOWED_HOSTS"], "example.org otel.example.net")
        self.assertNotIn("--network", cmd)

    def test_missing_tokens_exit(self):
        with self.assertRaises(SystemExit):
            self.run_cmd({"GH_TOKEN": "g"})


if __name__ == "__main__":
    unittest.main()
