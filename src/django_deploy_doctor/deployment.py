"""Bounded, source-only heuristics for deployment artifacts; never run Docker or Nginx."""

from __future__ import annotations

import re
from pathlib import Path

from .model import Finding


def read_local(root: Path, relative: str):
    path = root / relative
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        return None
    with path.open("rb") as stream:
        raw = stream.read(256_001)
    if len(raw) > 256_000:
        raise ValueError("Artifact exceeds limit")
    return raw.decode("utf-8-sig")


def docker_findings(root):
    path = "Dockerfile"
    try:
        source = read_local(root, path)
        if source is None:
            return []
    except (OSError, UnicodeError, ValueError):
        return [Finding("DJD206", "unknown", "Dockerfile cannot be safely inspected.", path=path)]
    # Only ordinary single-line instructions: unsupported constructs are not treated as proof.
    if any(line.rstrip().endswith("\\") or "<<" in line or re.match(r"^\s*#\s*escape\s*=", line, re.I)
           for line in source.splitlines()):
        return [Finding("DJD206", "unknown", "Complex Dockerfile syntax requires manual review.", path=path)]
    directives = []
    for line, text in enumerate(source.splitlines(), 1):
        m = re.match(r"^\s*([A-Za-z]+)\s+(.*?)\s*$", text)
        if m and not text.rstrip().endswith("\\"):
            directives.append((line, m[1].upper(), m[2]))
    stages = [i for i, (_, key, _) in enumerate(directives) if key == "FROM"]
    if not stages:
        return [Finding("DJD206", "unknown", "No simple FROM instruction detected.", path=path)]
    last_stage = directives[stages[-1]:]
    users = [(line, value) for line, key, value in last_stage if key == "USER"]
    if users and re.fullmatch(r"(?:root|0)(?::[^\s]+)?", users[-1][1]):
        result = Finding("DJD206", "warning", "Final stage explicitly selects root.",
                         "Prefer an unprivileged user when the application permits it.",
                         path, users[-1][0], "literal")
    elif users:
        result = Finding("DJD206", "info", "Final stage has a USER instruction; effective identity is unverified.",
                         path=path, line=users[-1][0], confidence="heuristic")
    else:
        result = Finding("DJD206", "unknown", "Final stage has no explicit USER; base image identity is unknown.",
                         "Check the image and deployment user.", path=path, confidence="heuristic")
    findings = [result]
    for line, key, value in directives:
        if key == "FROM":
            parts = value.split()
            image = next((p for p in parts if not p.startswith("--")), "")
            if image.endswith(":latest"):
                findings.append(Finding(
                    "DJD207", "warning", "A base image explicitly uses the mutable latest tag.",
                    "Use a reviewed version or digest and maintain an update process.", path, line, "literal"
                ))
        if key == "COPY" and re.match(r"^\.\s+\.?/?\s*$", value):
            try:
                ignore = read_local(root, ".dockerignore")
            except (OSError, UnicodeError, ValueError):
                ignore = None
            if ignore is None:
                findings.append(Finding(
                    "DJD208", "warning", "Broad COPY without a readable project-local .dockerignore.",
                    "Exclude local credentials, caches, Git metadata and virtual environments.",
                    path, line, "heuristic"
                ))
    return findings


def nginx_findings(root):
    for path in ("nginx.conf", "deploy/nginx.conf"):
        try:
            source = read_local(root, path)
        except (OSError, UnicodeError, ValueError):
            return [Finding("DJD209", "unknown", "Nginx source cannot be safely inspected.", path=path)]
        if source is not None:
            break
    else:
        return []
    # Match standalone directives only; includes, quotes and execution context remain unverified.
    candidates = []
    for line, content in enumerate(source.splitlines(), 1):
        if re.fullmatch(r"\s*proxy_set_header\s+X-Forwarded-Proto\s+\$scheme\s*;\s*(?:#.*)?",
                        content, re.IGNORECASE):
            candidates.append(line)
    if candidates:
        return [Finding("DJD209", "info", "A scheme-forwarding proxy header directive was detected.",
                        "Verify trusted proxy boundaries, server blocks, and Django's SECURE_PROXY_SSL_HEADER.",
                        path, candidates[0], "heuristic")]
    return [Finding("DJD209", "unknown", "No standalone scheme-forwarding directive was detected.",
                    "Confirm the effective proxy headers and TLS configuration, including included files.",
                    path=path, confidence="heuristic")]


def analyze_deployment(root, hosting):
    if hosting == "docker":
        return docker_findings(root)
    if hosting == "nginx":
        return nginx_findings(root)
    return []
