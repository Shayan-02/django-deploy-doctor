"""Run opt-in Django checks in a time-bounded subprocess."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .model import Finding
from .safe_files import read_bounded

MAX_REPORT_BYTES = 1_000_000
MAX_CHECKS = 1000


def _valid_check(item):
    return (isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", item["id"]) is not None
            and isinstance(item.get("severity"), str)
            and item["severity"] in {"error", "warning", "info"})


def run_runtime(root: Path, module: str, database: bool, timeout: float) -> list[Finding]:
    worker = Path(__file__).with_name("runtime_worker.py").resolve()
    with TemporaryDirectory(prefix="django-doctor-") as directory:
        report = Path(directory) / "report.json"
        try:
            result = subprocess.run(
                [sys.executable, str(worker), str(report), str(root), module, "1" if database else "0"],
                cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            return [Finding("DJD301", "error", "Django runtime checks timed out.", "Inspect startup hooks and adjust --timeout if necessary.")]
        except OSError:
            return [Finding("DJD301", "error", "Could not launch the runtime worker.")]
        if result.returncode or not report.exists():
            return [Finding("DJD301", "error", "Django runtime worker did not produce a report.", "Run Django's native checks locally for details.")]
        try:
            data = json.loads(read_bounded(Path(directory), report, MAX_REPORT_BYTES))
        except (OSError, ValueError, RecursionError):
            return [Finding("DJD301", "error", "Runtime report could not be read.")]
    if (not isinstance(data, dict) or not isinstance(data.get("checks"), list)
            or len(data["checks"]) > MAX_CHECKS or not all(_valid_check(item) for item in data["checks"])):
        return [Finding("DJD301", "error", "Runtime report had an invalid shape.")]
    if data.get("status") == "django_unavailable":
        return [Finding("DJD301", "error", "Django is not importable in this Python environment.", "Run the command inside the project's virtual environment.")]
    if data.get("status") != "ok":
        return [Finding("DJD301", "error", "Django setup or deployment checks failed.", "Run python manage.py check --deploy locally in a trusted environment.")]
    findings = [Finding("DJD301", "pass", "Django setup and deployment checks completed.")]
    for check in data["checks"]:
        findings.append(Finding("DJD302", check["severity"], f"Django check: {check['id']}.",
                                "See Django's system check reference or run manage.py check --deploy locally."))
    if database:
        connected = data.get("database") == "connected"
        findings.append(Finding("DJD303", "pass" if connected else "error",
                                "Default database connection established and closed." if connected else "Default database connection failed.",
                                "" if connected else "Verify credentials, network access, driver, and database availability."))
    return findings
