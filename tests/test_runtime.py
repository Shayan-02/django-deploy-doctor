import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from django_deploy_doctor.runtime import run_runtime


class RuntimeTests(unittest.TestCase):
    def test_timeout(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("django_deploy_doctor.runtime.subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 1)):
                findings = run_runtime(Path(root), "config.settings", False, 1)
        self.assertEqual(findings[0].severity, "error")
        self.assertIn("timed out", findings[0].message)

    def test_worker_failure(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("django_deploy_doctor.runtime.subprocess.run", return_value=subprocess.CompletedProcess("worker", 1)):
                findings = run_runtime(Path(root), "config.settings", False, 1)
        self.assertEqual(findings[0].severity, "error")

    def test_subprocess_does_not_export_check_messages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            django = root / "django"
            core = django / "core"
            core.mkdir(parents=True)
            (django / "__init__.py").write_text("def setup(): pass")
            (core / "__init__.py").write_text("")
            (core / "checks.py").write_text(
                "class Check:\n"
                "    id = 'security.W001'\n"
                "    level = 30\n"
                "    msg = 'secret-marker-never-export'\n"
                "def run_checks(**kwargs): return [Check()]\n"
            )
            findings = run_runtime(root, "config.settings", False, 5)
            self.assertEqual(findings[0].severity, "pass")
            self.assertEqual(findings[1].severity, "warning")
            self.assertIn("security.W001", findings[1].message)
            self.assertNotIn("secret-marker", repr(findings))

    @unittest.skipUnless(importlib.util.find_spec("django"), "Django integration requires Django")
    def test_real_django_and_sqlite(self):
        root = Path(__file__).resolve().parents[1] / "examples/sample_project"
        with patch.dict("os.environ", {"DJANGO_SECRET_KEY": "synthetic-only-test-key-not-for-production-0123456789"}):
            findings = run_runtime(root, "config.settings", True, 30)
        status = {f.code: f.severity for f in findings}
        self.assertEqual(status["DJD301"], "pass")
        self.assertEqual(status["DJD303"], "pass")
        self.assertIn("DJD302", status)


if __name__ == "__main__":
    unittest.main()
