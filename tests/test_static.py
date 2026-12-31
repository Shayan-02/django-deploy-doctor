import ast
import tempfile
import unittest
from pathlib import Path

from django_deploy_doctor.static import (
    UNKNOWN, PathExpression, analyze_snapshot, discover_module, inspect_settings, resolve_settings, scan
)


class StaticTests(unittest.TestCase):
    def evaluate(self, source):
        return {f.code: f for f in analyze_snapshot(inspect_settings(ast.parse(source)))}

    def test_literal_production_checks(self):
        findings = self.evaluate("""
DEBUG = False
ALLOWED_HOSTS = ["example.test"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
STATIC_ROOT = "/srv/static"
""")
        for code in ("DJD101", "DJD102", "DJD103", "DJD104", "DJD105", "DJD106"):
            self.assertEqual(findings[code].severity, "pass")

    def test_insecure_literal_settings(self):
        results = self.evaluate('DEBUG = True\nALLOWED_HOSTS = ["*"]\n')
        self.assertEqual(results["DJD101"].severity, "error")
        self.assertEqual(results["DJD102"].severity, "warning")

    def test_dynamic_values_and_imports(self):
        snapshot = inspect_settings(ast.parse("""
from pathlib import Path
DEBUG = False
SECRET_KEY = os.getenv("MY_KEY")
STATIC_ROOT = Path("static")
"""))
        self.assertIs(snapshot.get("SECRET_KEY"), UNKNOWN)
        self.assertIsInstance(snapshot.get("STATIC_ROOT"), PathExpression)
        self.assertIs(snapshot.get("DEBUG"), False)

    def test_branch_and_mutation_invalidate_prior_literals(self):
        results = self.evaluate("DEBUG = False\nif condition:\n    DEBUG = True\n")
        self.assertEqual(results["DJD101"].severity, "unknown")
        results = self.evaluate("ALLOWED_HOSTS = ['host.test']\nALLOWED_HOSTS.append('*')\n")
        self.assertEqual(results["DJD102"].severity, "unknown")

    def test_wildcard_import_invalidates(self):
        results = self.evaluate("DEBUG = False\nfrom .other import *\n")
        self.assertEqual(results["DJD101"].severity, "unknown")

    def test_reassignment_overrides_unknown(self):
        results = self.evaluate("from .other import *\nDEBUG = False\n")
        self.assertEqual(results["DJD101"].severity, "pass")

    def test_secrets_not_leaked(self):
        results = self.evaluate("""
SECRET_KEY = "secret-marker-123"
DATABASES = {"default": {"ENGINE": "django.db.backends.mysql", "PASSWORD": "secret-marker-456"}}
""")
        self.assertEqual(results["DJD107"].severity, "error")
        self.assertEqual(results["DJD109"].severity, "error")
        self.assertNotIn("secret-marker", repr(results))

    def test_database_engine_missing(self):
        self.assertEqual(self.evaluate("DATABASES = {'default': {}}")["DJD108"].severity, "error")

    def test_scan_never_executes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "manage.py").write_text('os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")')
            (root / "config").mkdir()
            (root / "config/settings.py").write_text("raise RuntimeError('must never execute')\nDEBUG = True")
            module = discover_module(root)
            self.assertEqual(module, "config.settings")
            self.assertEqual(resolve_settings(root, module), (root / "config/settings.py").resolve())
            self.assertTrue(any(f.code == "DJD101" and f.severity == "error" for f in scan(root, module, "generic")))

    def test_syntax_error_redacted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "settings.py").write_text("SECRET_KEY = 'secret-marker")
            results = scan(root, "settings", "generic")
            self.assertTrue(any(f.code == "DJD002" and f.severity == "error" for f in results))
            self.assertNotIn("secret-marker", repr(results))

    def test_cpanel_entrypoint(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "passenger_wsgi.py").write_text("from config.wsgi import application")
            result = scan(root, None, "cpanel")
            self.assertTrue(any(f.code == "DJD203" and f.severity == "pass" for f in result))
            (root / "passenger_wsgi.py").write_text("broken syntax !!")
            self.assertTrue(any(f.code == "DJD203" and f.severity == "error" for f in scan(root, None, "cpanel")))


if __name__ == "__main__":
    unittest.main()
