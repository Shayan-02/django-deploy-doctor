"""Bounded reads of regular files within the selected project tree."""
import os
import stat
from pathlib import Path


def project_file(root: Path, path: Path) -> Path | None:
    """Return a resolved project-local regular file, or None if unsafe/unavailable."""
    try:
        resolved = path.resolve(strict=True)
        if resolved.is_relative_to(root.resolve(strict=True)) and resolved.is_file():
            return resolved
    except (OSError, RuntimeError, ValueError):
        # Resolution can raise on cyclic symlinks (including on Python 3.10-3.12).
        pass
    return None


def read_bounded(root: Path, path: Path, limit: int) -> bytes:
    """Read only a regular project-local file, bounded by bytes."""
    resolved = project_file(root, path)
    if resolved is None:
        raise ValueError("File is not a project-local regular file")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(resolved, flags)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Not a regular file")
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("File exceeds the inspection size limit")
    return raw
