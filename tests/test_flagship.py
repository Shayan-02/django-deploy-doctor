import ast
import tempfile
import unittest
from pathlib import Path

from django_deploy_doctor.static import inspect_settings, analyze_snapshot, load_snapshot, scan, UNKNOWN
from django_deploy_doctor.reporters import report, sarif, html_report
from django_deploy_doctor.model import Finding


class FlagshipTests(unittest.TestCase):
    def test_split_settings_and_partial_dictionary(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            settings = root / "config/settings"
            settings.mkdir(parents=True)
            (settings / "base.py").write_text(
                "DEBUG = True\nALLOWED_HOSTS = ['example.test']\n"
                "DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'PASSWORD': os.getenv('DB_PASSWORD')}}\n")
            (settings / "production.py").write_text("from .base import *\nDEBUG = False\nSECRET_KEY = os.getenv('KEY')\n")
            results = {f.code: f for f in scan(root, "config.settings.production", "generic")}
            self.assertEqual(results["DJD101"].severity, "pass")
            self.assertEqual(results["DJD101"].path, "config/settings/production.py")
            self.assertEqual(results["DJD101"].line, 2)
            self.assertEqual(results["DJD102"].path, "config/settings/base.py")
            self.assertEqual(results["DJD108"].severity, "info")
            self.assertIn("environment-backed", results["DJD107"].message)

    def test_cyclic_import_is_conservative(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            p = root / "config"
            p.mkdir()
            (p / "base.py").write_text("DEBUG = False\nfrom .production import *")
            (p / "production.py").write_text("from .base import *")
            self.assertIs(load_snapshot(root, "config.production").get("DEBUG"), UNKNOWN)

    def test_static_does_not_evaluate_dict_expression(self):
        snapshot = inspect_settings(ast.parse("DATABASES = {'default': {'ENGINE': vendor(), 'PASSWORD': 'marker-secret'}}"))
        results = {f.code: f for f in analyze_snapshot(snapshot)}
        self.assertEqual(results["DJD108"].severity, "unknown")
        self.assertEqual(results["DJD109"].severity, "error")
        self.assertNotIn("marker-secret", repr(results))

    def test_reports_and_html_escaping(self):
        findings = [Finding("DJD101", "error", "<script>", "Review", "settings.py", 4)]
        data = sarif(findings)
        self.assertEqual(data["version"], "2.1.0")
        loc = data["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
        self.assertEqual(loc["region"]["startLine"], 4)
        self.assertEqual(loc["artifactLocation"]["uri"], "settings.py")
        rendered = html_report(report(findings, "static"))
        self.assertEqual(rendered.count("<script>"), 1)  # fixed offline filter script only
        self.assertIn("Content-Security-Policy", rendered)
        self.assertIn("&lt;script&gt;", rendered)

    def test_symlink_settings_escape(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            root = Path(a)
            outside = Path(b) / "settings.py"
            outside.write_text("DEBUG = False")
            try:
                (root / "settings.py").symlink_to(outside)
            except OSError:
                self.skipTest("symlinks unavailable")
            self.assertIsNone(load_snapshot(root, "settings"))
