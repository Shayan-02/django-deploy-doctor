"""Portable report formats. Never serialize setting values."""
from collections import Counter
import base64
import hashlib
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
    """Self-contained, escaped, filterable report with no external assets."""
    def escape(value):
        return html.escape(str(value if value is not None else ""))

    rows = []
    summary = []
    for severity in SEVERITIES:
        summary.append(
            f'<div class="stat"><span class="severity {severity}">{severity.upper()}</span>'
            f'<strong>{int(data["summary"].get(severity, 0))}</strong></div>'
        )
    for item in data["findings"]:
        severity = item["severity"] if item["severity"] in SEVERITIES else "unknown"
        source = f'{item["path"]}:{item["line"] or 1}' if item["path"] else ""
        rows.append(
            f'<tr data-severity="{severity}"><td><span class="severity {severity}">'
            f'{escape(severity)}</span></td><td><code>{escape(item["code"])}</code></td>'
            f'<td><strong>{escape(item["message"])}</strong>'
            f'<p>{escape(item["recommendation"])}</p></td>'
            f'<td><code>{escape(source)}</code><small>{escape(item.get("confidence"))}</small></td></tr>'
        )
    options = '<option value="">All severities</option>' + "".join(
        f'<option value="{severity}">{severity.title()}</option>' for severity in SEVERITIES
    )
    script = """
"use strict";
const query=document.getElementById("query"), severity=document.getElementById("severity");
const rows=Array.from(document.querySelectorAll("#findings tr"));
function filter(){
  const term=query.value.trim().toLowerCase(), level=severity.value;
  let count=0;
  for(const row of rows){
    row.hidden=!( (!level||row.dataset.severity===level) && row.textContent.toLowerCase().includes(term) );
    if(!row.hidden) count++;
  }
  document.getElementById("visible-count").textContent=count+" of "+rows.length+" findings";
  document.getElementById("no-results").hidden=count!==0;
}
query.addEventListener("input",filter);severity.addEventListener("change",filter);
filter();
"""
    script_hash = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Django Deploy Doctor · Diagnostics</title>
<meta name="color-scheme" content="dark light">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-""" + script_hash + """'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>
:root{color-scheme:light;--surface:#fff;--bg:#f4f7f6;--ink:#172722;--muted:#50665d;--line:#dce7e1;--accent:#166b54}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif}
main{width:min(1120px,100%);margin:auto;padding:36px 24px 60px}header{display:flex;align-items:center;gap:14px}
.mark{display:grid;place-items:center;background:var(--accent);color:white;width:44px;height:44px;border-radius:12px;font-weight:800;font-size:20px}
h1{font-size:clamp(23px,4vw,36px);line-height:1.15;letter-spacing:-.04em;margin:0}header p{margin:4px 0;color:var(--muted)}
.notice{padding:12px 16px;border:1px solid var(--line);border-left:4px solid var(--accent);background:var(--surface);border-radius:8px;margin:24px 0}
.summary{display:grid;grid-template-columns:repeat(5,minmax(100px,1fr));gap:12px;margin:0 0 24px}
.stat{background:var(--surface);border:1px solid var(--line);padding:16px;border-radius:10px}.stat strong{font-size:30px;display:block;font-variant-numeric:tabular-nums}
.panel{border:1px solid var(--line);border-radius:12px;background:var(--surface);overflow:hidden}
.toolbar{display:flex;align-items:end;gap:12px;flex-wrap:wrap;padding:16px;border-bottom:1px solid var(--line)}
.toolbar label{display:grid;gap:4px;font-size:13px;font-weight:600}.toolbar input,.toolbar select{font:inherit;border:1px solid var(--line);border-radius:7px;background:var(--surface);color:var(--ink);padding:8px 12px;min-height:42px}
.toolbar label:first-child{flex:1;min-width:180px}.toolbar p{margin:0;color:var(--muted)}.table-wrap{overflow:auto}
table{width:100%;border-collapse:collapse;min-width:650px;text-align:left}th,td{padding:14px 16px;vertical-align:top;border-bottom:1px solid var(--line)}th{background:var(--bg);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
td p,td small{color:var(--muted);margin:5px 0 0;display:block}td code{overflow-wrap:anywhere}td:nth-child(2){min-width:100px;white-space:nowrap}td:nth-child(2) code{overflow-wrap:normal}td:nth-child(4){min-width:235px}
.severity{display:inline-block;font-size:12px;font-weight:700;border-radius:6px;padding:3px 8px;white-space:nowrap}
.error{background:#ffdfdf;color:#8b1919}.warning{background:#ffedc7;color:#714200}.unknown{background:#e5e9f4;color:#36476e}.info{background:#daedf9;color:#175374}.pass{background:#dbf2e4;color:#176339}
[hidden]{display:none!important}footer{margin-top:20px;font-size:13px;color:var(--muted)}
@media(max-width:650px){main{padding:22px 12px}.summary{grid-template-columns:repeat(2,1fr)}.stat:last-child{grid-column:span 2}}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--surface:#172721;--bg:#101c17;--ink:#ecf4ef;--muted:#afc5b8;--line:#2e483b;--accent:#21795f}}
</style></head><body><main>
<header><div class="mark" aria-hidden="true">D+</div><div><h1>Django Deploy Doctor</h1><p>""" + escape(data["mode"].title()) + " diagnostics · v" + escape(data["tool_version"]) + """</p></div></header>
<p class="notice">Diagnostics only. Review errors and warnings; unknown findings require trusted runtime or staging verification. No overall security certification is implied.</p>
<section class="summary" aria-label="Finding counts">""" + "".join(summary) + """</section>
<section class="panel" aria-label="Findings">
<div class="toolbar"><label for="query">Search findings<input id="query" type="search" placeholder="Rule, finding, source"></label>
<label for="severity">Severity<select id="severity">""" + options + """</select></label>
<p id="visible-count" role="status" aria-live="polite">""" + str(len(rows)) + """ findings</p></div>
<div class="table-wrap"><table><thead><tr><th scope="col">Severity</th><th scope="col">Rule</th><th scope="col">Finding &amp; recommendation</th><th scope="col">Source / confidence</th></tr></thead>
<tbody id="findings">""" + "".join(rows) + """</tbody></table></div><p id="no-results" hidden>No findings match the selected filters.</p>
</section><footer>Generated locally · No project setting values or network requests are included in this report.</footer>
</main><script>""" + script + """</script></body></html>"""
