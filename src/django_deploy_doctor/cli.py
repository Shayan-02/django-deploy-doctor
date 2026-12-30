"""Command line interface with human and machine-readable reports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from collections import Counter

from . import __version__
from .runtime import run_runtime
from .static import discover_module, scan

SEVERITIES = ("error", "warning", "unknown", "info", "pass")


def make_parser():
    parser = argparse.ArgumentParser(prog="django-doctor", description="Inspect Django deployment readiness.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Run deployment diagnostics")
    check.add_argument("--path", type=Path, default=Path.cwd(), help="Project root (default: current directory)")
    check.add_argument("--settings", help="Dotted Django settings module")
    check.add_argument("--hosting", choices=["generic", "cpanel"], default="generic")
    check.add_argument("--format", choices=["text", "json"], default="text")
    check.add_argument("--strict", action="store_true", help="Fail on warnings or unknown results too")
    check.add_argument("--runtime", action="store_true", help="Execute trusted Django project setup and native deployment checks")
    check.add_argument("--database", action="store_true", help="Attempt an actual default DB connection (requires --runtime)")
    check.add_argument("--timeout", type=float, default=30, help="Runtime timeout in seconds (default: 30)")
    return parser


def main(argv=None):
    parser = make_parser()
    args = parser.parse_args(argv)
    root = args.path.resolve()
    if not root.is_dir():
        parser.error("--path must be an existing directory")
    if args.database and not args.runtime:
        parser.error("--database requires --runtime")
    if not 0 < args.timeout <= 600:
        parser.error("--timeout must be greater than 0 and at most 600")
    if args.settings is not None and not all(p.isidentifier() for p in args.settings.split(".")):
        parser.error("--settings must be a dotted Python module name")
    module = args.settings or discover_module(root)
    if args.runtime and not module:
        parser.error("--runtime requires a settings module; supply --settings")
    findings = scan(root, module, args.hosting)
    if args.runtime:
        findings.extend(run_runtime(root, module, args.database, args.timeout))
    counts = Counter(f.severity for f in findings)
    summary = {severity: counts[severity] for severity in SEVERITIES}
    if args.format == "json":
        print(json.dumps({"schema_version": 1, "tool_version": __version__,
                          "mode": "runtime" if args.runtime else "static",
                          "summary": summary, "findings": [f.to_dict() for f in findings]}, indent=2))
    else:
        print(f"Django Deploy Doctor {__version__} | {'runtime' if args.runtime else 'static'}")
        print("-" * 60)
        for finding in findings:
            print(f"[{finding.severity.upper():7}] {finding.code} {finding.message}")
            if finding.recommendation:
                print(f"          {finding.recommendation}")
        print("\n" + " | ".join(f"{key}: {value}" for key, value in summary.items()))
        print("Diagnostics only; unknown results and untested deployment layers require review.")
    return int(bool(counts["error"] or (args.strict and (counts["warning"] or counts["unknown"]))))
