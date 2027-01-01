# Deployment source checks

The scanner is a diagnostic aid, not a security certification. Rule identifiers
are stable; `--ignore DJD206` excludes a reviewable rule. Strict mode also fails
on warning and unknown findings. No source setting values or raw provider
configuration are included in findings.

| Rule | What it examines | Interpretation |
| --- | --- | --- |
| DJD115 | SECURE_CONTENT_TYPE_NOSNIFF | Review explicitly disabled protection |
| DJD116 | X_FRAME_OPTIONS | Review an unexpected frame policy |
| DJD117 | SESSION_COOKIE_SAMESITE | Review cross-site session requirements |
| DJD206 | Final-stage Docker USER | Explicit root warns; missing USER is unknown, since the base image may supply one |
| DJD207 | Explicit Docker base image :latest | A mutable tag warrants review |
| DJD208 | Simple broad COPY and readable .dockerignore | Review build context exclusions; file existence does not prove exclusions are safe |
| DJD209 | Standalone Nginx scheme-forwarding header | A detected line is informational; missing or complex configuration is unknown |

Use `--hosting docker` or `--hosting nginx` to activate the corresponding
artifact inspection. Only bounded project-local files are inspected; symlinks
outside the selected root, complex Docker syntax, and Nginx includes are not
followed. Findings can include relative file paths, line numbers and confidence.
No container image is built and no Nginx configuration is executed.

A recognized `Path(__file__).resolve().parent / "staticfiles"` is a syntactic
path finding, not proof the destination exists, is writable or is correctly
served. Literal list composition and local explicit star-export lists are
evaluated conservatively. Dynamic `__all__` invalidates affected knowledge.
