"""The Python stack's scripts/verify must run the tests wherever they live. It once skipped them, and still said OK."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

VERIFY = Path(__file__).resolve().parents[1] / "stacks" / "python" / "verify"


class PythonVerify(unittest.TestCase):
    def run_verify(self, *files, pytest_exit=0):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "scripts" / "agent").mkdir(parents=True)
            (root / ".venv" / "bin").mkdir(parents=True)
            shutil.copy(VERIFY, root / "scripts" / "verify")
            for name in ("scripts/agent/setup", ".venv/bin/python"):
                body = "exit 0" if name.endswith("setup") else f'[ "$2" = pytest ] && exit {pytest_exit}; exit 1'
                (root / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
                (root / name).chmod(0o755)
            for name in ("secret-scan", "agentkit.py"):
                (root / "scripts" / "agent" / name).write_text("")
            for f in files:
                (root / f).parent.mkdir(parents=True, exist_ok=True)
                (root / f).write_text("")
            return subprocess.run(["bash", str(root / "scripts" / "verify")], capture_output=True, text=True,
                                  env={**os.environ, "LC_ALL": "C"})

    def test_runs_tests_wherever_they_live(self):
        for f in ("tests/test_a.py", "test/test_a.py", "test_a.py"):
            with self.subTest(f):
                self.assertIn("== pytest", self.run_verify(f).stdout)

    def test_a_failing_test_fails_verify(self):
        r = self.run_verify("tests/test_a.py", pytest_exit=1)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("verify: OK", r.stdout)

    def test_no_tests_is_fine(self):
        r = self.run_verify("app.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("== pytest", r.stdout)


if __name__ == "__main__":
    unittest.main()
