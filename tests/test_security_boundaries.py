"""Synthetic regressions for static, runtime-report and CI boundaries."""
import ast
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from django_deploy_doctor.action_runner import run
from django_deploy_doctor.runtime import MAX_REPORT_BYTES, run_runtime
from django_deploy_doctor.static import UNKNOWN, analyze_snapshot, discover_module, inspect_settings, scan


class SecurityBoundaryTests(unittest.TestCase):
    def test_list_alias_mutation_is_not_false_pass(self):
        tree = ast.parse("ALLOWED_HOSTS = ['example.test']\nALIAS = ALLOWED_HOSTS\nALIAS += ['*']")
        snapshot = inspect_settings(tree)
        result = {f.code: f for f in analyze_snapshot(snapshot)}
        self.assertEqual(result["DJD102"].severity, "warning")
        self.assertEqual(snapshot.get("ALLOWED_HOSTS"), ["example.test", "*"])

    def test_dynamic_list_mutation_invalidates_alias(self):
        tree = ast.parse("ALLOWED_HOSTS = ['example.test']\nALIAS = ALLOWED_HOSTS\nALIAS += environment()")
        snapshot = inspect_settings(tree)
        self.assertIs(snapshot.get("ALLOWED_HOSTS"), UNKNOWN)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO requires POSIX")
    def test_cli_does_not_block_on_nonregular_manage_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            os.mkfifo(root / "manage.py")
            result = subprocess.run(
                [sys.executable, "-m", "django_deploy_doctor", "check", "--path", temp, "--format", "json"],
                timeout=15, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0)
            report = json.loads(result.stdout)
            self.assertTrue(any(f["code"] == "DJD002" and f["severity"] == "unknown" for f in report["findings"]))

    def test_cyclic_symlinks_are_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            try:
                for name in ("manage.py", "settings.py", "wsgi.py", "passenger_wsgi.py"):
                    (root / name).symlink_to(root / name)
            except OSError:
                self.skipTest("symlinks are unavailable")
            self.assertIsNone(discover_module(root))
            results = {f.code: f for f in scan(root, "settings", "cpanel")}
            self.assertEqual(results["DJD002"].severity, "unknown")
            self.assertNotEqual(results["DJD203"].severity, "pass")

    def test_invalid_detected_module_not_used(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "manage.py").write_text("os.environ.setdefault('DJANGO_SETTINGS_MODULE', '../outside')")
            self.assertIsNone(discover_module(root))

    def test_runtime_rejects_malformed_and_oversized_reports(self):
        bad_reports = [
            json.dumps({"status": "ok", "checks": [{"id": "test.id", "severity": []}]}).encode(),
            json.dumps({"status": "ok", "checks": [{"id": "marker\\nforbidden", "severity": "warning"}]}).encode(),
            json.dumps({"status": "ok", "checks": [{"id": "test.id", "severity": "warning"}] * 1001}).encode(),
            b"x" * (MAX_REPORT_BYTES + 1),
        ]
        for data in bad_reports:
            with self.subTest(length=len(data)):
                def worker(args, **kwargs):
                    Path(args[2]).write_bytes(data)
                    return subprocess.CompletedProcess(args, 0)
                with tempfile.TemporaryDirectory() as temp:
                    with patch("django_deploy_doctor.runtime.subprocess.run", side_effect=worker):
                        findings = run_runtime(Path(temp), "config.settings", False, 5)
                self.assertEqual(len(findings), 1)
                self.assertEqual((findings[0].code, findings[0].severity), ("DJD301", "error"))
                self.assertNotIn("marker", repr(findings))

    def test_action_static_fixture_and_report_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "settings.py").write_text("raise RuntimeError('must not execute')\nDEBUG = True\nSECRET_KEY = 'synthetic-secret'")
            env = self.action_env(root)
            self.assertEqual(run(env), 1)
            report = (root / "report.json").read_text()
            self.assertNotIn("synthetic-secret", report)
            parsed = json.loads(report)
            self.assertEqual(parsed["mode"], "static")
            self.assertTrue(any(f["code"] == "DJD101" and f["severity"] == "error" for f in parsed["findings"]))

    def test_action_refuses_outside_workspace_project_and_report(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            env = self.action_env(root)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(run(dict(env, PROJECT_PATH=outside)), 2)
                self.assertEqual(run(dict(env, DJD_REPORT=str(Path(outside) / "report.json"))), 2)
            self.assertFalse((Path(outside) / "report.json").exists())

    def test_action_refuses_symlink_report_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            target = Path(outside) / "guard.txt"
            target.write_text("unchanged")
            try:
                (root / "report.json").symlink_to(target)
            except OSError:
                self.skipTest("symlinks are unavailable")
            with redirect_stderr(io.StringIO()):
                self.assertEqual(run(self.action_env(root)), 2)
            self.assertEqual(target.read_text(), "unchanged")
            self.assertTrue((root / "report.json").is_symlink())

    def action_env(self, root):
        return {"GITHUB_WORKSPACE": str(root), "PROJECT_PATH": ".", "DJD_REPORT": "report.json",
                "DJD_SETTINGS": "settings", "DJD_HOSTING": "generic", "DJD_FORMAT": "json", "DJD_STRICT": "false"}
