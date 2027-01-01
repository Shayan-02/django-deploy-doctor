"""Generate (or verify) the offline demo from the bundled synthetic project."""
import argparse
import json
from pathlib import Path

from django_deploy_doctor.reporters import html_report, report
from django_deploy_doctor.static import scan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if committed reports are stale")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    fixture = root / "examples/sample_project"
    data = report(scan(fixture, "config.settings", "cpanel"), "static")
    outputs = {
        root / "docs/demo.html": html_report(data) + "\n",
        root / "docs/demo-report.json": json.dumps(data, indent=2) + "\n",
    }
    for path, content in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                parser.error(f"{path.name} is stale; run scripts/build_demo.py")
        else:
            path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()
