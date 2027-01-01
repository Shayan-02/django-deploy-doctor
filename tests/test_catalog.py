"""Catalog stays aligned with all built-in rule IDs."""
import contextlib
import io
import json
from pathlib import Path
import re
import unittest

from django_deploy_doctor.catalog import RULES
from django_deploy_doctor.cli import main


class RuleCatalogTests(unittest.TestCase):
    def test_all_scanner_ids_are_documented(self):
        package = Path(__import__("django_deploy_doctor").__file__).parent
        ids = set()
        for name in ("rules.py", "static.py", "deployment.py", "runtime.py"):
            ids.update(re.findall(r"DJD\d{3}", (package / name).read_text(encoding="utf-8")))
        self.assertEqual(ids, set(RULES))

    def test_list_and_explain(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["rules", "--format", "json"]), 0)
        self.assertEqual({row["code"] for row in json.loads(out.getvalue())}, set(RULES))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["rules", "djd101"]), 0)
        self.assertIn("DEBUG", out.getvalue())

    def test_invalid_rule(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                main(["rules", "DJD999"])
        self.assertEqual(exc.exception.code, 2)
