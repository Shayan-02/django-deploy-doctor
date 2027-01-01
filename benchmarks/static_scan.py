"""Measure static scanning over generated split-settings projects; no execution or network."""
import argparse
import json
import platform
import statistics
import tempfile
import time
from pathlib import Path

from django_deploy_doctor.static import scan


def project(root):
    package = root / "config"
    package.mkdir(parents=True)
    (root / "manage.py").write_text(
        'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.prod")\n',
        encoding="utf-8",
    )
    (package / "base.py").write_text(
        "from pathlib import Path\nBASE_DIR = Path(__file__).resolve().parent.parent\n"
        "STATIC_ROOT = BASE_DIR / 'staticfiles'\nDEBUG = True\n"
        "ALLOWED_HOSTS = ['*']\nMIDDLEWARE = []\n"
        "DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3'}}\n",
        encoding="utf-8",
    )
    (package / "prod.py").write_text(
        "from .base import *\nimport os\nSECRET_KEY = os.getenv('SYNTHETIC_SECRET')\n"
        "DEBUG = False\nALLOWED_HOSTS = ['app.example.test']\n",
        encoding="utf-8",
    )
    (root / "Dockerfile").write_text("FROM python:latest\nUSER root\nCOPY . .\n", encoding="utf-8")


def measure(sizes, repeats):
    rows = []
    with tempfile.TemporaryDirectory(prefix="doctor-benchmark-") as directory:
        root = Path(directory)
        projects = [root / f"project-{i}" for i in range(max(sizes))]
        for path in projects:
            project(path)
        for size in sizes:
            trials = []
            for _ in range(repeats):
                start = time.perf_counter()
                for path in projects[:size]:
                    findings = scan(path, "config.prod", "docker")
                    rules = {finding.code: finding.severity for finding in findings}
                    expected = {"DJD101": "pass", "DJD107": "unknown", "DJD206": "warning"}
                    if not all(rules.get(code) == severity for code, severity in expected.items()):
                        raise RuntimeError(f"Synthetic fixture invariant failed: {rules}")
                trials.append(time.perf_counter() - start)
            median = statistics.median(trials)
            rows.append({"projects": size, "median_seconds": round(median, 5),
                         "projects_per_second": round(size / median, 2),
                         "median_ms_per_project": round(1000 * median / size, 3),
                         "trial_seconds": [round(x, 5) for x in trials]})
    return {"benchmark": "synthetic split-settings static corpus; sequential scan",
            "python": platform.python_version(), "platform": platform.platform(),
            "repeats": repeats, "results": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects", nargs="+", type=int, default=[10, 100, 500])
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if not all(1 <= n <= 2000 for n in args.projects) or not 1 <= args.repeats <= 10:
        parser.error("Use positive bounded corpus sizes and repeats")
    print(json.dumps(measure(args.projects, args.repeats), indent=2))


if __name__ == "__main__":
    main()
