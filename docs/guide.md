# Django Deploy Doctor

Read-only **static** deployment diagnostics for Django applications, with optional
runtime deployment checks and a cPanel/Passenger profile.

Django already provides an excellent `manage.py check --deploy` command.
Deploy Doctor complements it by inspecting project files without importing them,
flagging common deployment misconfigurations, and providing a structured report for CI.
It is an early alpha, not a security audit or an automatic deployment tool.

## Installation

Python 3.10+; the static scanner requires no third-party runtime dependencies.
Install from a local checkout (PyPI release automation is provided; publication requires maintainer configuration):

```bash
git clone https://github.com/Shayan-02/django-deploy-doctor.git
cd django-deploy-doctor
python -m pip install .
django-doctor --version
```

## Quick start

From the directory that contains your Django project's manage.py:

```bash
django-doctor check
django-doctor check --path /path/to/project --settings config.settings
django-doctor check --path /path/to/project --hosting cpanel
django-doctor check --format json --strict
```

Try the included deliberately insecure fixture from the repository root:

```bash
django-doctor check --path examples/sample_project --hosting cpanel
```

Example findings (abbreviated):

```text
[PASS   ] DJD002 Settings source parsed without importing it.
[ERROR  ] DJD101 DEBUG is not the literal False.
[WARNING] DJD102 ALLOWED_HOSTS is empty, invalid, or includes a wildcard.
[UNKNOWN] DJD107 SECRET_KEY origin could not be verified.
[PASS   ] DJD203 Passenger startup file parsed; application binding found.
```

## Features

| Area | Static mode | Opt-in runtime |
| --- | --- | --- |
| Settings | Literal checks; dynamic values reported as unknown | Native Django deployment checks |
| Security | DEBUG, allowed hosts, HTTPS cookies, literal secrets | Django's system check IDs |
| Static files | Literal or recognized pathlib STATIC_ROOT | Native checks only |
| Database | Engine presence, literal password | Attempt connection to default database |
| Hosting | WSGI/ASGI, cPanel, bounded Docker/Nginx heuristics | Django initialization |
| Output | Text, JSON, HTML and SARIF | Same output format |

### Optional trusted runtime checks

Run inside the **target project's virtual environment**:

```bash
django-doctor check --runtime --settings config.settings
django-doctor check --runtime --database --timeout 45
```

**Only enable runtime mode for trusted project code.** Django setup, app hooks,
native checks, and optional database connection may run code, use the network, or
have effects beyond this tool's control. The worker is time-bounded, not a sandbox; process descendants and project
side effects are not controlled.
It does not intentionally run migrations, modify source files, or query application
data. Runtime check output contains identifiers rather than raw third-party
diagnostic text. Inspect detailed errors locally with Django's own diagnostic commands.

### Rule lookup

Use `django-deploy-doctor rules` to list built-in identifiers, or
`django-deploy-doctor rules DJD101 --format json` to inspect one. No project is
read and no code is executed; the catalog is reference metadata, not a finding.

## CI and exit codes

Use `django-doctor check --strict --format json` for a conservative gate.
A static "pass" means that particular literal check passed, not that the app is safe.

- **0:** no error-level findings (in strict mode, no warnings or unknown findings either).
- **1:** error(s); also warnings/unknown results when strict.
- **2:** invalid CLI arguments.

JSON output exposes `schema_version`, `tool_version`, `mode`, `summary`,
and `findings`. See [report format](report-format.md).

## Scope and limitations

- Static mode inspects an inferred/selected settings module and bounded local imports; it does not
  evaluate environment variables, execute arbitrary Python, or resolve complex settings layering.
  It recognizes bounded literal list composition, common pathlib path expressions, and local
  wildcard imports with a literal __all__. Side effects can invalidate literal assumptions.
- No network requests, secret-store requests, or target project execution in static mode.
- Reports do not include literal credential values or raw exceptions.
- A nonliteral setting is not automatically insecure; inspect it in a trusted environment.
- The cPanel profile is heuristic and does not change hosting settings or verify a live
  Passenger deployment. It does not validate DNS, actual TLS, proxy behavior,
  database migrations, or the real web server.
- Review all findings; production readiness remains the operator's responsibility.

## Development

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
# Optional real Django integration test:
python -m pip install 'Django>=5.2,<5.3'
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](../CONTRIBUTING.md), [roadmap](roadmap.md),
and [security policy](../SECURITY.md).

## License

MIT. Maintained by Shayan Shahbazi.

## Advanced usage (0.2.0 preview)

This development release adds conservative local split-settings resolution, partial
dictionary analysis, location-aware findings, and HTML/SARIF reporting. Environment
references remain **unknown** unless the effective value can be verified; the
tool does not read or print secrets. A Docker or nginx hosting profile identifies
project-local configuration, not a live container or proxy. The Docker profile reports explicit
root USER, mutable latest tags, and broad COPY without a readable .dockerignore. The Nginx
profile identifies a simple X-Forwarded-Proto directive, not trusted proxy behavior. Complex
syntax, includes and effective settings require review.

Use the unambiguous command name (`django-doctor` remains a compatibility alias):

```bash
django-deploy-doctor check --settings config.settings.production --format sarif > report.sarif
django-deploy-doctor check --hosting cpanel --format html > report.html
django-deploy-doctor check --hosting docker --strict
```

Local composite GitHub Action (check out this repository or reference a published
commit SHA); the action only performs static scanning:

```yaml
- uses: Shayan-02/django-deploy-doctor@REPLACE_WITH_COMMIT_SHA
  with:
    settings: config.settings.production
    format: sarif
    report: django-deploy-report.sarif
```

The composite Action runs its installer and static scanner in Python isolated
mode. The project path and report destination must stay inside the GitHub
workspace. The report's parent directory must exist; symlink and non-regular
report destinations are refused. Diagnostics that find errors still write the
report and return exit code 1. Pin a reviewed Action commit and do not provide
production credentials to untrusted pull request workflows.

Upload that report with your repository's configured SARIF integration if needed.
PyPI release automation is available but the maintainer must configure the
protected `pypi` environment and a PyPI trusted publisher before tagging a release.
No package availability is implied by this configuration.

### Limitations

This is a diagnostic aid, not a security certification. Static evaluation only
supports a small subset of Python and bounded local imports; arbitrary side
effects, complex settings layering, actual TLS and proxy behavior still require
a trusted runtime or staging review. The included sample fixture is intentionally
insecure. Never run runtime mode against untrusted projects.
