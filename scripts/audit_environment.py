"""Audit the resolved current environment using an isolated scanner.

The project is not yet on PyPI, so only the local project itself may be
skipped; all other unknown packages, scanner failures and advisories fail CI.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile
import venv


def main():
    output = Path(sys.argv[1]).resolve()
    paths = sorted({sysconfig.get_path("purelib"), sysconfig.get_path("platlib")})
    with tempfile.TemporaryDirectory(prefix="doctor-audit-") as root:
        venv.EnvBuilder(with_pip=True).create(root)
        python = Path(root) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run([str(python), "-I", "-m", "pip", "install", "pip-audit==2.10.1"], check=True)
        cmd = [str(python), "-I", "-m", "pip_audit", "--format", "json", "--output", str(output)]
        for path in paths:
            cmd += ["--path", path]
        result = subprocess.run(cmd, check=False)
    if not output.is_file():
        return result.returncode or 1
    report = json.loads(output.read_text(encoding="utf-8"))
    deps = report.get("dependencies", [])
    unknown = [d["name"] for d in deps if d.get("skip_reason") and
               d["name"].lower().replace("_", "-") != "django-deploy-doctor"]
    vulnerabilities = sum(len(d.get("vulns", [])) for d in deps)
    print(f"Audited {len(deps)} distributions; {vulnerabilities} advisories; unexpected skips: {unknown}")
    if not deps or unknown or vulnerabilities:
        return 1
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
