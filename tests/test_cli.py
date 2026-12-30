import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from django_deploy_doctor.cli import main
from django_deploy_doctor.model import Finding


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(list(args))
        return code, json.loads(buf.getvalue())

    def test_json_and_error_exit(self):
        root = Path(__file__).resolve().parents[1] / "examples/sample_project"
        code, report = self.run_cli("check", "--path", str(root), "--hosting", "cpanel", "--format", "json")
        self.assertEqual(code, 1)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(sum(report["summary"].values()), len(report["findings"]))
        self.assertEqual(report["mode"], "static")
        self.assertIn("DJD203", [f["code"] for f in report["findings"]])

    def test_strict_on_unknown(self):
        with tempfile.TemporaryDirectory() as root:
            code, _ = self.run_cli("check", "--path", root, "--format", "json")
            self.assertEqual(code, 0)
            code, _ = self.run_cli("check", "--path", root, "--format", "json", "--strict")
            self.assertEqual(code, 1)

    def test_database_requires_runtime(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(["check", "--database"])
        self.assertEqual(exc.exception.code, 2)

    def test_runtime_only_called_when_requested(self):
        root = Path(__file__).resolve().parents[1] / "examples/sample_project"
        with patch("django_deploy_doctor.cli.run_runtime", return_value=[Finding("DJD301", "pass", "Done")]) as runtime:
            self.run_cli("check", "--path", str(root), "--format", "json")
            runtime.assert_not_called()
            _, report = self.run_cli("check", "--path", str(root), "--format", "json", "--runtime", "--database")
            runtime.assert_called_once_with(root.resolve(), "config.settings", True, 30)
            self.assertEqual(report["mode"], "runtime")

    def test_invalid_module(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["check", "--settings", "../outside"])


if __name__ == "__main__":
    unittest.main()
