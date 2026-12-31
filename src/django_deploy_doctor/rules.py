"""Static deployment checks with stable identifiers."""
from dataclasses import replace

from .model import Finding
from .static import UNKNOWN, MISSING, PathExpression, Snapshot

def _literal_check(snapshot, name, predicate, code, message, advice, severity="warning"):
    value = snapshot.get(name)
    if value is UNKNOWN:
        return Finding(code, "unknown", f"{name} cannot be determined statically.", "Use --runtime in a trusted environment.")
    if value is MISSING and name in {
        "SESSION_COOKIE_HTTPONLY", "SECURE_CONTENT_TYPE_NOSNIFF", "X_FRAME_OPTIONS",
        "SESSION_COOKIE_SAMESITE",
    }:
        return Finding(code, "info", f"{name} is not overridden in inspected source.", "Confirm the Django default and effective settings at runtime.")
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
        _literal_check(snapshot, "STATIC_ROOT", lambda x: isinstance(x, PathExpression) or isinstance(x, str) and bool(x.strip()), "DJD106",
                       "STATIC_ROOT is empty or not a literal path.", "Configure collectstatic output or document your static storage."),
    ]
    key = snapshot.get("SECRET_KEY")
    if key is UNKNOWN or key is MISSING:
        origin = snapshot.origins.get("SECRET_KEY")
        message = "SECRET_KEY appears environment-backed; effective value is not verified." if origin == "environment" else "SECRET_KEY origin could not be verified."
        findings.append(Finding("DJD107", "unknown", message, "Load it from a protected environment or secret store."))
    elif isinstance(key, str):
        findings.append(Finding("DJD107", "error", "A literal SECRET_KEY is present in settings.", "Move it to a secret store and rotate it if exposed."))
    else:
        findings.append(Finding("DJD107", "warning", "SECRET_KEY is not a string literal.", "Verify the effective secret configuration."))
    db = snapshot.get("DATABASES")
    if isinstance(db, dict):
        default = db.get("default")
        if default is UNKNOWN or (isinstance(default, dict) and default.get("ENGINE") is UNKNOWN):
            findings.append(Finding("DJD108", "unknown", "Default database engine is dynamic."))
        elif not isinstance(default, dict) or not default.get("ENGINE"):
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
    extra = [
        ("SECURE_HSTS_SECONDS", lambda x: type(x) is int and x > 0, "DJD110", "HSTS is not enabled.", "Enable after confirming HTTPS for the intended host."),
        ("MIDDLEWARE", lambda x: isinstance(x, (list, tuple)) and "django.middleware.security.SecurityMiddleware" in x, "DJD111", "SecurityMiddleware not detected.", "Review Django's security middleware."),
        ("MIDDLEWARE", lambda x: isinstance(x, (list, tuple)) and "django.middleware.csrf.CsrfViewMiddleware" in x, "DJD112", "CSRF middleware not detected.", "Review CSRF protection."),
        ("SESSION_COOKIE_HTTPONLY", lambda x: x is True, "DJD113", "HTTP-only session cookies not explicit.", "Confirm the effective session cookie setting."),
        ("SECURE_CONTENT_TYPE_NOSNIFF", lambda x: x is True, "DJD115", "Content type nosniff is not enabled explicitly.", "Confirm the effective setting; supported Django versions default to True."),
        ("X_FRAME_OPTIONS", lambda x: x in ("DENY", "SAMEORIGIN"), "DJD116", "Unrecognized frame protection policy.", "Use DENY or SAMEORIGIN, or enforce an appropriate CSP frame-ancestors policy."),
        ("SESSION_COOKIE_SAMESITE", lambda x: x in ("Lax", "Strict"), "DJD117", "Session SameSite is not Lax or Strict.", "Review cross-site session requirements and CSRF controls."),
        ("CSRF_TRUSTED_ORIGINS", lambda x: isinstance(x, (list, tuple)) and all(isinstance(v, str) and v.startswith("https://") for v in x), "DJD114", "Non-HTTPS or invalid trusted CSRF origin.", "Review trusted origins for production."),
    ]
    for setting, predicate, code, message, advice in extra:
        findings.append(_literal_check(snapshot, setting, predicate, code, message, advice))
    names = dict(zip(("DJD101","DJD102","DJD103","DJD104","DJD105","DJD106","DJD107","DJD108","DJD109"),
                     ("DEBUG","ALLOWED_HOSTS","SECURE_SSL_REDIRECT","SESSION_COOKIE_SECURE","CSRF_COOKIE_SECURE","STATIC_ROOT","SECRET_KEY","DATABASES","DATABASES")))
    names.update({code: name for name, _, code, _, _ in extra})
    result = []
    for finding in findings:
        name = names.get(finding.code)
        path, line = snapshot.locations.get(name, (None, None))
        confidence = "unknown" if finding.severity == "unknown" else "literal"
        if isinstance(snapshot.get(name), PathExpression):
            confidence = "heuristic"
            if finding.severity == "pass":
                finding = replace(finding, message=f"{name}: recognizable path expression; filesystem not verified.")
        result.append(replace(finding, path=path, line=line, confidence=confidence))
    return result


