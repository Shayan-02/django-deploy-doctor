<p align="center">
  <img src="docs/assets/brand.svg" alt="Django Deploy Doctor — deployment diagnostics" width="850">
</p>

# Django Deploy Doctor

[![CI](https://github.com/Shayan-02/django-deploy-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/Shayan-02/django-deploy-doctor/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-78ddb1)](LICENSE)
[![Status](https://img.shields.io/badge/status-alpha-orange)](CHANGELOG.md)

**Catch common Django deployment misconfigurations before shipping.**
Read-only static diagnostics inspect settings and hosting artifacts without
importing the target project. The tool complements Django's excellent
`manage.py check --deploy`; it does not replace runtime or staging validation.

[Quick start](#quick-start) · [Demo report](#explore-the-demo) · [Rule reference](#rule-reference) · [Features](#features) · [CI integration](#ci-integration) · [Documentation](#documentation)

## Quick start

Python 3.10+; no third-party runtime dependencies for static analysis.
Download the reviewed wheel or source distribution from [GitHub Releases](https://github.com/Shayan-02/django-deploy-doctor/releases), or install from source. PyPI publishing is not presumed. If evaluating an open PR, check out that preview branch before installation:

```bash
git clone https://github.com/Shayan-02/django-deploy-doctor.git
cd django-deploy-doctor
python -m pip install .
django-deploy-doctor check --path /path/to/your/project --settings config.settings
```

The compatibility command `django-doctor` also works. Static checks run on
Linux, macOS and Windows; trusted runtime checks need Django in the target
virtual environment. For this preview, install a reviewed branch or the verified
Actions build artifact; do not assume the package is published to PyPI.

For artifacts, extract the wheel/sdist and `SHA256SUMS` into the same directory;
verify checksums before installing the wheel (`sha256sum -c SHA256SUMS` on Linux,
`shasum -a 256 -c SHA256SUMS` on macOS, or `Get-FileHash -Algorithm SHA256`
on Windows). [Verification details](docs/releasing.md).

## Explore the demo

Run the scanner on its included intentionally insecure synthetic project:

```bash
django-deploy-doctor check --path examples/sample_project --hosting cpanel --format html > report.html
```

The example intentionally returns exit code 1. Open `report.html` in your
browser to filter findings by severity or search rule IDs and source files.
The report is standalone, offline, and does not include literal secret values.

The [offline walkthrough](docs/index.html) introduces three representative findings
and their limitations. Download the `docs` folder to use it locally; Pages-ready
assets are included but a public Pages deployment is not assumed.

A generated [demo HTML report](docs/demo.html) and its [JSON data](docs/demo-report.json)
are also included in the repository. Download the HTML and open it locally;
GitHub's file viewer may show source rather than render the interactive page.

![Real offline diagnostics report captured in Chromium with the synthetic fixture](docs/assets/doctor-report.png)

## Features

| Area | Static (default) | Trusted runtime (opt-in) |
| --- | --- | --- |
| Security | DEBUG, hosts, HTTPS cookies, headers, literal secrets | Django's native deployment check IDs |
| Settings | Bounded split settings, explicit exports, literal lists/path expressions | Effective installed Django settings |
| Database | Engine and literal credential findings | Optional default database connectivity |
| Hosting | WSGI, ASGI, cPanel, Dockerfile and Nginx heuristics | Django app initialization |
| Reporting | Text, versioned JSON, standalone HTML, SARIF | Same formats |

Dynamic or unsupported settings are reported as **unknown**, not silently
assumed secure. Runtime mode executes trusted project code and is not sandboxed.

## Rule reference

```bash
django-deploy-doctor rules
django-deploy-doctor rules DJD101
django-deploy-doctor rules DJD107 --format json
```

The catalog describes every built-in identifier without reading a project. A rule
may report pass, warning, error, unknown, or info depending on the inspected source.

## CI integration

```yaml
- uses: Shayan-02/django-deploy-doctor@REPLACE_WITH_REVIEWED_COMMIT_SHA
  with:
    settings: config.settings.production
    format: sarif
    report: django-deploy-report.sarif
```

The composite GitHub Action runs static diagnostics only. Use `--strict`
to fail on warnings and unknowns in addition to errors. Exit codes: 0 = no
blocking findings, 1 = blocking findings, 2 = invalid arguments.

## Benchmarks

The scanner processed **500 small synthetic projects in 0.259 s** (median of
three sequential scans, about 0.52 ms/project). This excludes CLI startup and
report generation; real project complexity and host performance vary.

[Reproduce the benchmark and review raw measurements](docs/benchmarks.md).

## FAQ and feedback

- **No Django installed?** Static mode needs only Python. Trusted runtime mode needs your project's installed Django.
- **Unknown finding?** Inspect effective settings in a trusted environment; do not assume unknown means insecure or safe.
- **Exit code 1 on the sample?** This is intentional; the fixture contains deployment errors.
- **False positive or missing rule?** [Open an issue](https://github.com/Shayan-02/django-deploy-doctor/issues) with a minimized synthetic reproduction, never production secrets.

## Documentation

- [User guide and runtime safety](docs/guide.md) · [Report schema](docs/report-format.md)
- [Deployment rules](docs/deployment-rules.md) · [Roadmap](docs/roadmap.md)
- [Benchmark method and data](docs/benchmarks.md) · [Release checklist](docs/releasing.md) · [Launch checklist](docs/launch.md)
- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md)

This is an alpha diagnostic aid, not a security certification or an automatic
deployment tool. Verify effective configuration, TLS, migrations, secrets and
hosting infrastructure in a trusted staging environment.

MIT · Maintained by Shayan Shahbazi.
