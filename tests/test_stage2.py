import ast
import tempfile
import unittest
from pathlib import Path

from django_deploy_doctor.static import UNKNOWN, inspect_settings, load_snapshot, scan


class StageTwoTests(unittest.TestCase):
    def test_static_paths_and_list_composition(self):
        tree = ast.parse("""
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_ROOT = BASE_DIR / 'staticfiles'
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware']
MIDDLEWARE += ['django.middleware.csrf.CsrfViewMiddleware']
""")
        from django_deploy_doctor.rules import analyze_snapshot
        results = {r.code: r.severity for r in analyze_snapshot(inspect_settings(tree))}
        self.assertEqual(results["DJD106"], "pass")
        self.assertEqual(results["DJD111"], "pass")
        self.assertEqual(results["DJD112"], "pass")

    def test_star_import_respects_all(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "config").mkdir()
            (root / "config/base.py").write_text(
                "__all__ = ['DEBUG']\nDEBUG = False\nALLOWED_HOSTS = ['internal']\n"
            )
            (root / "config/prod.py").write_text(
                "ALLOWED_HOSTS = ['public']\nfrom .base import *\n"
            )
            snap = load_snapshot(root, "config.prod")
            self.assertIs(snap.get("DEBUG"), False)
            self.assertEqual(snap.get("ALLOWED_HOSTS"), ["public"])
            (root / "config/base.py").write_text("__all__ = make_exports()\nDEBUG = False")
            snap = load_snapshot(root, "config.prod")
            self.assertIs(snap.get("ALLOWED_HOSTS"), UNKNOWN)

    def test_docker_findings_and_no_secret_echo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "Dockerfile").write_text(
                "FROM python:latest\nCOPY . .\nENV SECRET=never-print-me\nUSER 0\n"
            )
            findings = {f.code: f for f in scan(root, None, "docker")}
            self.assertEqual(findings["DJD206"].severity, "warning")
            self.assertEqual(findings["DJD207"].line, 1)
            self.assertEqual(findings["DJD208"].severity, "warning")
            self.assertNotIn("never-print-me", str(findings))

    def test_nginx_comment_and_source_line(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "nginx.conf"
            path.write_text("# proxy_set_header X-Forwarded-Proto $scheme;\n")
            finding = next(f for f in scan(root, None, "nginx") if f.code == "DJD209")
            self.assertEqual(finding.severity, "unknown")
            path.write_text("location / {\n proxy_set_header X-Forwarded-Proto $scheme;\n}\n")
            finding = next(f for f in scan(root, None, "nginx") if f.code == "DJD209")
            self.assertEqual((finding.severity, finding.line), ("info", 2))

    def test_docker_symlink_escape_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            target = Path(outside) / "Dockerfile"
            target.write_text("FROM python:latest\nUSER root\n")
            try:
                (root / "Dockerfile").symlink_to(target)
            except OSError:
                self.skipTest("symlinks are unavailable")
            self.assertFalse(any(f.code in {"DJD206", "DJD207"} for f in scan(root, None, "docker")))

    def test_project_root_alias_has_stable_relative_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            real = parent / "real"
            (real / "config").mkdir(parents=True)
            (real / "config/settings.py").write_text("DEBUG = False")
            alias = parent / "alias"
            try:
                alias.symlink_to(real, target_is_directory=True)
            except OSError:
                self.skipTest("directory symlinks are unavailable")
            snap = load_snapshot(alias, "config.settings")
            self.assertIs(snap.get("DEBUG"), False)
            self.assertEqual(snap.locations["DEBUG"], ("config/settings.py", 1))
            self.assertTrue(any(f.code == "DJD101" and f.path == "config/settings.py"
                                for f in scan(alias, "config.settings", "generic")))
