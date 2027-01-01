"""Conservative AST inspection: never import or execute the target project."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field, replace
from importlib.util import resolve_name
from pathlib import Path

from .model import Finding
from .safe_files import project_file, read_bounded

UNKNOWN = object()
MISSING = object()
_PATH_CONSTRUCTOR = object()


@dataclass(frozen=True)
class PathExpression:
    """A syntactically recognized path expression, not a resolved filesystem path."""



@dataclass
class Snapshot:
    values: dict
    uncertain: bool = False
    locations: dict = field(default_factory=dict)
    origins: dict = field(default_factory=dict)

    def get(self, name: str):
        return self.values.get(name, UNKNOWN if self.uncertain else MISSING)


def parse_file(root: Path, path: Path) -> ast.Module:
    return ast.parse(read_bounded(root, path, 2_000_000), filename=path.name)


def discover_module(root: Path) -> str | None:
    try:
        path = root / "manage.py"
        tree = parse_file(root, path)
    except (OSError, SyntaxError, ValueError, RecursionError):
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
            and all(part.isidentifier() for part in node.args[1].value.split("."))
        ):
            modules.add(node.args[1].value)
    return next(iter(modules)) if len(modules) == 1 else None


def resolve_settings(root: Path, module: str) -> Path | None:
    if not module or not all(part.isidentifier() for part in module.split(".")):
        return None
    root = root.resolve()
    base = root.joinpath(*module.split("."))
    candidates = (base.with_suffix(".py"), base / "__init__.py")
    return next((p for p in candidates if project_file(root, p) is not None), None)


def _value(node, values):
    """Interpret a small, bounded subset of expressions; never evaluate code."""
    if isinstance(node, ast.Name):
        return values.get(node.id, UNKNOWN)
    if isinstance(node, (ast.List, ast.Tuple)):
        items = [_value(item, values) for item in node.elts]
        if any(item is UNKNOWN for item in items):
            return UNKNOWN
        return items if isinstance(node, ast.List) else tuple(items)
    if isinstance(node, ast.BinOp):
        left, right = _value(node.left, values), _value(node.right, values)
        if isinstance(node.op, ast.Add) and type(left) is type(right) and isinstance(left, (list, tuple, str)):
            if len(left) + len(right) <= 10000:
                return left + right
        if isinstance(node.op, ast.Div) and isinstance(left, PathExpression) and isinstance(right, str):
            return PathExpression()
        return UNKNOWN
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        if isinstance(_value(node.value, values), PathExpression):
            return PathExpression()
    if isinstance(node, ast.Call) and not node.keywords:
        if isinstance(node.func, ast.Name) and node.func.id == "str" and "str" not in values:
            if len(node.args) == 1 and isinstance(_value(node.args[0], values), PathExpression):
                return PathExpression()
        if isinstance(node.func, ast.Name) and values.get(node.func.id) is _PATH_CONSTRUCTOR:
            if len(node.args) == 1 and (
                isinstance(node.args[0], ast.Name) and node.args[0].id == "__file__"
                or isinstance(_value(node.args[0], values), str)
            ):
                return PathExpression()
        if isinstance(node.func, ast.Attribute) and node.func.attr == "resolve" and not node.args:
            if isinstance(_value(node.func.value, values), PathExpression):
                return PathExpression()
    if isinstance(node, ast.Dict):
        result = {}
        for key, value in zip(node.keys, node.values):
            if key is None:
                return UNKNOWN
            key = _value(key, values)
            if not isinstance(key, (str, int, float, bool, type(None))):
                return UNKNOWN
            result[key] = _value(value, values)
        return result
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, RecursionError):
        return UNKNOWN


def _environment_origin(node):
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute):
        if isinstance(node.value.value, ast.Name) and node.value.value.id == "os" and node.value.attr == "environ":
            return "environment"
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            if (func.value.id, func.attr) == ("os", "getenv") or func.value.id == "env":
                return "environment"
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Attribute):
            if isinstance(func.value.value, ast.Name) and func.value.value.id == "os" and func.value.attr == "environ" and func.attr == "get":
                return "environment"
        if isinstance(func, ast.Name) and func.id in {"env", "config"}:
            return "environment"
    return None


def inspect_settings(tree: ast.Module, *, source=None, importer=None) -> Snapshot:
    """Track literals and local settings imports conservatively."""
    values, locations, origins = {}, {}, {}
    uncertain = False
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if all(isinstance(t, ast.Name) for t in targets):
                value = _value(stmt.value, values)
                for target in targets:
                    values[target.id] = value
                    locations[target.id] = (source, stmt.lineno)
                    origins[target.id] = _environment_origin(stmt.value)
                continue
        if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name) and isinstance(stmt.op, ast.Add):
            key = stmt.target.id
            previous = values.get(key, UNKNOWN)
            updated = _value(ast.BinOp(left=stmt.target, op=stmt.op, right=stmt.value), values)
            if isinstance(previous, list):
                # Python list += mutates the object; aliases (including those
                # nested in a dictionary) see the change as well.
                if not isinstance(updated, list):
                    uncertain = True
                    values = {name: UNKNOWN for name in values}
                    locations.clear()
                    origins.clear()
                else:
                    # Keep aliases in this snapshot synchronized.
                    aliases = [name for name, value in values.items() if value is previous]
                    previous[:] = updated
                    updated = previous
                    for alias in aliases:
                        locations[alias] = (source, stmt.lineno)
                        origins[alias] = None
            values[key] = updated
            locations[key] = (source, stmt.lineno)
            origins[key] = None
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        if isinstance(stmt, ast.ImportFrom) and importer is not None:
            imported = importer(stmt)
            if imported is not None:
                if imported.uncertain and any(a.name == "*" for a in stmt.names):
                    uncertain = True
                    values = {key: UNKNOWN for key in values}
                    origins.clear()
                for alias in stmt.names:
                    if alias.name == "*":
                        exports = imported.get("__all__")
                        if exports is MISSING:
                            keys = [k for k in imported.values if not k.startswith("_")]
                        elif isinstance(exports, (list, tuple)) and all(isinstance(k, str) for k in exports):
                            keys = exports
                        else:
                            # Dynamic __all__ may overwrite any existing setting.
                            uncertain = True
                            values = {key: UNKNOWN for key in values}
                            locations.clear()
                            origins.clear()
                            continue
                    else:
                        keys = [alias.name]
                    for key in keys:
                        dest = alias.asname or key
                        values[dest] = imported.get(key)
                        locations[dest] = imported.locations.get(key, (source, stmt.lineno))
                        origins[dest] = imported.origins.get(key)
                continue
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) and not any(a.name == "*" for a in stmt.names):
            for alias in stmt.names:
                key = alias.asname or alias.name.split(".")[0]
                values[key] = (
                    _PATH_CONSTRUCTOR if isinstance(stmt, ast.ImportFrom)
                    and stmt.level == 0 and stmt.module == "pathlib" and alias.name == "Path"
                    else UNKNOWN
                )
                origins.pop(key, None)
                locations[key] = (source, stmt.lineno)
            continue
        uncertain = True
        values = {key: UNKNOWN for key in values}
        origins.clear()
        locations.clear()
    return Snapshot(values, uncertain, locations, origins)


def load_snapshot(root: Path, module: str, *, stack=(), budget=None) -> Snapshot | None:
    """Resolve local split settings only; bound traversal and avoid symlink escapes."""
    root = root.resolve()
    if budget is None:
        budget = [32]
    if module in stack or len(stack) >= 8 or budget[0] <= 0:
        return None
    path = resolve_settings(root, module)
    if path is None:
        return None
    budget[0] -= 1
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]

    def importer(stmt):
        try:
            target = resolve_name("." * stmt.level + (stmt.module or ""), package) if stmt.level else stmt.module
        except (ImportError, ValueError):
            return None
        if not target:
            return None
        # Only settings-tree imports, not arbitrary dependencies.
        if target.split(".")[0] != module.split(".")[0]:
            return None
        try:
            return load_snapshot(root, target, stack=(*stack, module), budget=budget)
        except (OSError, SyntaxError, ValueError, RecursionError):
            return None

    return inspect_settings(parse_file(root, path), source=path.relative_to(root).as_posix(), importer=importer)


def analyze_snapshot(snapshot: Snapshot) -> list[Finding]:
    from .rules import analyze_snapshot as evaluate

    return evaluate(snapshot)


def entrypoint_findings(root: Path, module: str | None, hosting: str) -> list[Finding]:
    root = root.resolve()
    findings = []
    package = root.joinpath(*module.split(".")[:-1]) if module and all(p.isidentifier() for p in module.split(".")) else root
    # Search parents for split settings packages (config/settings/production.py).
    search_dirs = [package]
    if package != root and package.parent.is_relative_to(root):
        search_dirs.append(package.parent)
    for filename, code in (("wsgi.py", "DJD201"), ("asgi.py", "DJD202")):
        existing = next((p / filename for p in search_dirs if project_file(root, p / filename) is not None), None)
        if existing is None:
            findings.append(Finding(code, "info", f"{filename} not found in the inferred package.", "A deployment may use a custom entry point."))
            continue
        try:
            tree = parse_file(root, existing)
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
        if project_file(root, path) is None:
            findings.append(Finding("DJD203", "warning", "passenger_wsgi.py was not found at the project root.", "Confirm the Passenger startup file configured by your host."))
        else:
            try:
                tree = parse_file(root, path)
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
    if hosting == "docker":
        dockerfile = root / "Dockerfile"
        if project_file(root, dockerfile) is None:
            findings.append(Finding("DJD204", "warning", "Dockerfile not found at project root."))
        else:
            findings.append(Finding("DJD204", "info", "Dockerfile found; image execution and configuration were not verified.", path="Dockerfile"))
    if hosting == "nginx":
        candidates = [root / "nginx.conf", root / "deploy/nginx.conf"]
        config = next((p for p in candidates if project_file(root, p) is not None), None)
        findings.append(Finding("DJD205", "info" if config else "unknown", "Nginx configuration found; effective proxy and TLS must be verified." if config else "No project-local Nginx configuration found.", path=config.relative_to(root).as_posix() if config else None))
    return findings


def scan(root: Path, module: str | None, hosting: str) -> list[Finding]:
    root = root.resolve()
    findings = []
    if project_file(root, root / "manage.py") is None:
        findings.append(Finding("DJD001", "warning", "manage.py not found in the project root.", "Point --path at the directory containing manage.py, or provide --settings."))
    if not module:
        findings.append(Finding("DJD002", "unknown", "Could not identify DJANGO_SETTINGS_MODULE.", "Pass --settings config.settings explicitly."))
    else:
        path = resolve_settings(root, module)
        if path is None:
            findings.append(Finding("DJD002", "unknown", "Settings module could not be resolved under the project root.", "Use the correct project root and dotted module."))
        else:
            try:
                tree = parse_file(root, path)
                findings.append(Finding("DJD002", "pass", "Settings source parsed without importing it."))
                findings.extend(analyze_snapshot(load_snapshot(root, module) or inspect_settings(tree)))
            except (SyntaxError, ValueError, OSError, RecursionError):
                findings.append(Finding("DJD002", "error", "Settings source could not be parsed.", "Check Python syntax and file accessibility."))
    findings.extend(entrypoint_findings(root, module, hosting))
    from .deployment import analyze_deployment

    findings.extend(analyze_deployment(root, hosting))
    return findings
