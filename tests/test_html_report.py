import base64
import hashlib
import re
import unittest

from django_deploy_doctor.model import Finding
from django_deploy_doctor.reporters import html_report, report


class HtmlReportTests(unittest.TestCase):
    def test_payload_is_escaped_and_filter_script_is_pinned(self):
        malicious = '</script><img src=x onerror="alert(1)">'
        rendered = html_report(report([Finding(
            "TEST", "error", malicious, recommendation=malicious, path=malicious
        )], "static"))
        self.assertNotIn(malicious, rendered)
        self.assertNotIn("<img", rendered)
        self.assertIn("&lt;img", rendered)
        scripts = re.findall(r"<script>(.*?)</script>", rendered, re.DOTALL)
        self.assertEqual(len(scripts), 1)
        digest = base64.b64encode(hashlib.sha256(scripts[0].encode("utf-8")).digest()).decode()
        self.assertIn(f"'sha256-{digest}'", rendered)
        self.assertIn('data-severity="error"', rendered)
        self.assertIn('id="query"', rendered)

    def test_empty_report_still_has_accessible_filters(self):
        rendered = html_report(report([], "static"))
        self.assertIn('id="no-results"', rendered)
        self.assertIn('role="status"', rendered)
        self.assertIn("0 findings", rendered)
