"""Private subprocess worker. Only invoked after explicit user opt-in."""
import json
import os
import re
import sys
from pathlib import Path


def main():
    report_path, root, module, database = sys.argv[1:]
    sys.path.insert(0, root)
    os.environ["DJANGO_SETTINGS_MODULE"] = module
    output = {"status": "ok", "checks": [], "database": None}
    try:
        import django
    except ImportError:
        output["status"] = "django_unavailable"
    else:
        try:
            django.setup()
            from django.core.checks import run_checks

            # Do not export Django's free-form messages or hints: third-party
            # checks may include sensitive settings.
            for check in run_checks(include_deployment_checks=True, databases=[]):
                identifier = check.id if isinstance(check.id, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", check.id) else "unidentified"
                severity = "error" if check.level >= 40 else "warning" if check.level >= 30 else "info"
                output["checks"].append({"id": identifier, "severity": severity})
        except Exception:
            output["status"] = "setup_or_check_failed"
        if database == "1" and output["status"] == "ok":
            try:
                from django.db import connections

                connection = connections["default"]
                connection.ensure_connection()
                connection.close()
                output["database"] = "connected"
            except Exception:
                output["database"] = "failed"
    Path(report_path).write_text(json.dumps(output), encoding="utf-8")


if __name__ == "__main__":
    main()
