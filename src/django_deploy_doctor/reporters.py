"""Portable report formats. Never serialize setting values."""
from collections import Counter
import html
import json
from urllib.parse import quote

from . import __version__

SEVERITIES = ("error", "warning", "unknown", "info", "pass")


def report(findings, mode):
    counts = Counter(f.severity for f in findings)
    return {"schema_version": 1, "tool_version": __version__, "mode": mode,
            "summary": {s: counts[s] for s in SEVERITIES},
            "findings": [f.to_dict() for f in findings]}


def sarif(findings):
    """SARIF 2.1 diagnostic results with source location when known."""
    rules = {}
    results = []
    for finding in findings:
        if finding.severity == "pass":
            continue
        rules.setdefault(finding.code, {"id": finding.code, "shortDescription": {"text": finding.code}})
        result = {"ruleId": finding.code,
                  "level": {"error": "error", "warning": "warning"}.get(finding.severity, "note"),
                  "message": {"text": " ".join(filter(None, (finding.message, finding.recommendation)))},
                  "properties": {"severity": finding.severity}}
        if finding.path:
            loc = {"artifactLocation": {"uri": quote(finding.path, safe="/"), "uriBaseId": "%SRCROOT%"}}
            if finding.line:
                loc["region"] = {"startLine": finding.line}
            result["locations"] = [{"physicalLocation": loc}]
        results.append(result)
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "Django Deploy Doctor", "version": __version__,
                                         "rules": list(rules.values())}}, "results": results}]}


def html_report(data):
    rows = []
    for item in data["findings"]:
        fields = [item["severity"], item["code"], item["message"], item["recommendation"],
                  f'{item["path"] or ""}:{item["line"] or ""}' if item["path"] else ""]
        rows.append("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in fields) + "</tr>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><title>Django Deploy Doctor</title>"
            "<style>body{font:16px system-ui;margin:2rem;color:#17233a}table{border-collapse:collapse}"
            "td,th{padding:.75rem;border:1px solid #ccd3de;text-align:left}th{background:#edf1f7}</style>"
            "<h1>Django Deploy Doctor</h1><p>Diagnostics only; unknown findings require review.</p>"
            "<table><thead><tr><th>Severity</th><th>Rule</th><th>Finding</th><th>Recommendation</th><th>Source</th></tr></thead>"
            "<tbody>" + "".join(rows) + "</tbody></table></html>")
