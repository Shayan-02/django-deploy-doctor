"""Conservative AST inspection: never import or execute the target project."""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from .model import Finding

UNKNOWN = object()
MISSING = object()


@dataclass
class Snapshot:
    values: dict
    uncertain: bool = False

    def get(self, name: str):
        return self.values.get(name, UNKNOWN if self.uncertain else MISSING)


def parse_file(path: Path) -> ast.Module:
    # Bound input size so accidental scanning of very large files is avoided.
    with path.open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("File exceeds the inspection size limit")
    return ast.parse(raw, filename=path.name)


def discover_module(root: Path) -> str | None:
    try:
        tree = parse_file(root / "manage.py")
    except (OSError, SyntaxError, ValueError):
        return None
    modules = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "setdefault"
            and len(node.args) >= 2
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "DJANGO_SETTINGS_MODULE"
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
        ):
            modules.add(node.args[1].value)
    return next(iter(modules)) if len(modules) == 1 else None


def resolve_settings(root: Path, module: str) -> Path | None:
    if not module or not all(part.isidentifier() for part in module.split(".")):
        return None
    base = root.joinpath(*module.split("."))
    candidates = (base.with_suffix(".py"), base / "__init__.py")
    return next((p for p in candidates if p.is_file()), None)


def inspect_settings(tree: ast.Module) -> Snapshot:
    """Track only directly assigned literals; opaque statements invalidate certainty.

    Only top-level literal assignments are interpreted. Opaque right-hand
    sides remain unknown; arbitrary side effects cannot be resolved.
    """
    values = {}
    uncertain = False
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if all(isinstance(t, ast.Name) for t in targets):
                try:
                    value = ast.literal_eval(stmt.value)
                except (ValueError, TypeError, SyntaxError, RecursionError):
                    value = UNKNOWN
                # Do not evaluate opaque expressions. Retain independent literal
                # settings so ordinary environment-based assignments remain useful.
                for target in targets:
                    values[target.id] = value
                continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue  # module docstring
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) and not any(a.name == "*" for a in stmt.names):
            for alias in stmt.names:
                values[alias.asname or alias.name.split(".")[0]] = UNKNOWN
            continue
        # Wildcard imports, branches, function calls, subscript writes, etc.
        # may invalidate prior assignments. Later direct literals win.
        uncertain = True
        values = {key: UNKNOWN for key in values}
    return Snapshot(values, uncertain)


def _literal_check(snapshot, name, predicate, code, message, advice, severity="warning"):
    value = snapshot.get(name)
    if value is UNKNOWN:
        return Finding(code, "unknown", f"{name} cannot be determined statically.", "Use --runtime in a trusted environment.")
    if value is MISSING:
        return Finding(code, "unknown", f"{name} is not explicitly assigned.", "Confirm the effective Django setting.")
    try:
        ok = predicate(value)
    except (TypeError, ValueError):
        ok = False
    return Finding(code, "pass", f"{name}: literal check passed.") if ok else Finding(code, severity, message, advice)


def analyze_snapshot(snapshot: Snapshot) -> list[Finding]:
    findings = [
        _literal_check(snapshot, "DEBUG", lambda x: x is False, "DJD101",
                       "DEBUG is not the literal False.", "Disable debug in production.", "error"),
        _literal_check(snapshot, "ALLOWED_HOSTS",
                       lambda x: isinstance(x, (tuple, list)) and bool(x) and all(isinstance(y, str) and y and y != "*" for y in x),
                       "DJD102", "ALLOWED_HOSTS is empty, invalid, or includes a wildcard.",
                       "Specify the actual deployment hostnames."),
        _literal_check(snapshot, "SECURE_SSL_REDIRECT", lambda x: x is True, "DJD103",
                       "HTTPS redirection is not explicitly enabled.", "Configure HTTPS at Django or your trusted reverse proxy."),
        _literal_check(snapshot, "SESSION_COOKIE_SECURE", lambda x: x is True, "DJD104",
                       "Session cookies are not explicitly HTTPS-only.", "Enable SESSION_COOKIE_SECURE for HTTPS deployments."),
        _literal_check(snapshot, "CSRF_COOKIE_SECURE", lambda x: x is True, "DJD105",
                       "CSRF cookies are not explicitly HTTPS-only.", "Enable CSRF_COOKIE_SECURE for HTTPS deployments."),
        _literal_check(snapshot, "STATIC_ROOT", lambda x: isinstance(x, str) and bool(x.strip()), "DJD106",
                       "STATIC_ROOT is empty or not a literal path.", "Configure collectstatic output or document your static storage."),
    ]
    key = snapshot.get("SECRET_KEY")
    if key is UNKNOWN or key is MISSING:
        findings.append(Finding("DJD107", "unknown", "SECRET_KEY origin could not be verified.", "Load it from a protected environment or secret store."))
    elif isinstance(key, str):
        findings.append(Finding("DJD107", "error", "A literal SECRET_KEY is present in settings.", "Move it to a secret store and rotate it if exposed."))
    else:
        findings.append(Finding("DJD107", "warning", "SECRET_KEY is not a string literal.", "Verify the effective secret configuration."))
    db = snapshot.get("DATABASES")
    if isinstance(db, dict):
        default = db.get("default")
        if not isinstance(default, dict) or not default.get("ENGINE"):
            findings.append(Finding("DJD108", "error", "The default database engine is missing.", "Configure DATABASES['default']['ENGINE']."))
        else:
            engine = default["ENGINE"]
            if engine == "django.db.backends.sqlite3":
                findings.append(Finding("DJD108", "info", "SQLite is configured for the default database.", "Confirm persistence, concurrency, and backups suit the deployment."))
            elif isinstance(engine, str):
                findings.append(Finding("DJD108", "info", "A database engine is configured; connectivity was not tested."))
            else:
                findings.append(Finding("DJD108", "warning", "The database engine is not a literal string.", "Verify the effective database engine."))
        if any(isinstance(v, dict) and isinstance(v.get("PASSWORD"), str) and v["PASSWORD"] for v in db.values()):
            findings.append(Finding("DJD109", "error", "A literal database password is present.", "Use a protected secret source and rotate exposed credentials."))
    else:
        findings.append(Finding("DJD108", "unknown", "DATABASES cannot be inspected statically.", "Use --runtime --database in a trusted project if appropriate."))
    return findings


def entrypoint_findings(root: Path, module: str | None, hosting: str) -> list[Finding]:
    findings = []
    package = root.joinpath(*module.split(".")[:-1]) if module and all(p.isidentifier() for p in module.split(".")) else root
    # Search parents for split settings packages (config/settings/production.py).
    search_dirs = [package]
    if package != root and package.parent.is_relative_to(root):
        search_dirs.append(package.parent)
    for filename, code in (("wsgi.py", "DJD201"), ("asgi.py", "DJD202")):
        existing = next((p / filename for p in search_dirs if (p / filename).is_file()), None)
        if existing is None:
            findings.append(Finding(code, "info", f"{filename} not found in the inferred package.", "A deployment may use a custom entry point."))
            continue
        try:
            tree = parse_file(existing)
            has_application = any(
                isinstance(n, ast.Name) and n.id == "application" and isinstance(n.ctx, ast.Store)
                or isinstance(n, ast.alias) and (n.asname or n.name) == "application"
                for n in ast.walk(tree)
            )
            findings.append(Finding(code, "pass" if has_application else "warning",
                                    f"{filename} parsed; " + ("application binding found." if has_application else "no obvious application binding.")))
        except (OSError, SyntaxError, ValueError, RecursionError):
            findings.append(Finding(code, "error", f"{filename} could not be parsed.", "Check file access and Python syntax."))
    if hosting == "cpanel":
        path = root / "passenger_wsgi.py"
        if not path.is_file():
            findings.append(Finding("DJD203", "warning", "passenger_wsgi.py was not found at the project root.", "Confirm the Passenger startup file configured by your host."))
        else:
            try:
                tree = parse_file(path)
                application = any(
                    isinstance(n, ast.Name) and n.id == "application" and isinstance(n.ctx, ast.Store)
                    or isinstance(n, ast.alias) and (n.asname or n.name) == "application"
                    for n in ast.walk(tree)
                )
                findings.append(Finding("DJD203", "pass" if application else "warning",
                                        "Passenger startup file parsed; " + ("application binding found." if application else "application binding not detected."),
                                        "Confirm the configured application root and virtual environment on cPanel."))
            except (OSError, SyntaxError, ValueError, RecursionError):
                findings.append(Finding("DJD203", "error", "Passenger startup file could not be parsed."))
    return findings


def scan(root: Path, module: str | None, hosting: str) -> list[Finding]:
    findings = []
    if not (root / "manage.py").is_file():
        findings.append(Finding("DJD001", "warning", "manage.py not found in the project root.", "Point --path at the directory containing manage.py, or provide --settings."))
    if not module:
        findings.append(Finding("DJD002", "unknown", "Could not identify DJANGO_SETTINGS_MODULE.", "Pass --settings config.settings explicitly."))
    else:
        path = resolve_settings(root, module)
        if path is None:
            findings.append(Finding("DJD002", "unknown", "Settings module could not be resolved under the project root.", "Use the correct project root and dotted module."))
        else:
            try:
                tree = parse_file(path)
                findings.append(Finding("DJD002", "pass", "Settings source parsed without importing it."))
                findings.extend(analyze_snapshot(inspect_settings(tree)))
            except (SyntaxError, ValueError, OSError, RecursionError):
                findings.append(Finding("DJD002", "error", "Settings source could not be parsed.", "Check Python syntax and file accessibility."))
    findings.extend(entrypoint_findings(root, module, hosting))
    return findings
