"""Run opt-in Django checks in a time-bounded subprocess."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .model import Finding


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
        if result.returncode or not report.is_file():
            return [Finding("DJD301", "error", "Django runtime worker did not produce a report.", "Run Django's native checks locally for details.")]
        try:
            data = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return [Finding("DJD301", "error", "Runtime report could not be read.")]
    if not isinstance(data, dict) or not isinstance(data.get("checks"), list) or not all(isinstance(item, dict) and isinstance(item.get("id"), str) and item.get("severity") in {"error", "warning", "info"} for item in data["checks"]):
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
