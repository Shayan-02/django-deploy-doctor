"""Internal static-only runner for the composite GitHub Action."""
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .cli import main as cli_main


def _paths(workspace_path, project_path, report_path):
    workspace = Path(workspace_path).resolve(strict=True)
    project = (workspace / project_path).resolve(strict=True)
    if not workspace.is_dir() or not project.is_dir() or not project.is_relative_to(workspace):
        raise ValueError("Project must be a directory inside the workspace")
    relative = Path(report_path)
    if relative.is_absolute() or relative.drive or not relative.name or relative.name == "..":
        raise ValueError("Report must be a relative file path")
    path = workspace / relative
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir() or not parent.is_relative_to(workspace):
        raise ValueError("Report parent must be inside the workspace")
    target = parent / path.name
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError("Report must not be a symlink or special file")
    return project, target


def run(environ):
    temporary = None
    try:
        project, target = _paths(environ["GITHUB_WORKSPACE"], environ["PROJECT_PATH"], environ["DJD_REPORT"])
        args = ["check", "--path", str(project), "--hosting", environ["DJD_HOSTING"],
                "--format", environ["DJD_FORMAT"]]
        if environ["DJD_SETTINGS"]:
            args.extend(["--settings", environ["DJD_SETTINGS"]])
        if environ["DJD_STRICT"] == "true":
            args.append("--strict")
        # Replace the output atomically instead of following a pre-existing
        # symlink or truncating a linked file in the checkout.
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                prefix=".django-doctor-", delete=False) as report:
            temporary = Path(report.name)
            with redirect_stdout(report):
                code = cli_main(args)
        os.replace(temporary, target)
        return code
    except (OSError, RuntimeError, ValueError, KeyError):
        print("Django Deploy Doctor: unsafe or inaccessible workspace/report path.", file=sys.stderr)
        return 2
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(run(os.environ))
