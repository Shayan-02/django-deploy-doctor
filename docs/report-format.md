# JSON reports (schema version 1)

Top-level fields:
- schema_version: integer; currently 1.
- tool_version: package version string.
- mode: static or runtime.
- summary: counts by severity.
- findings: ordered array of code, severity, message, recommendation.

Severity: error (blocking finding), warning (review), unknown (cannot determine),
info (context), pass (specific check passed). Message text may change; consume IDs
and severity in integrations. A diagnostic code may repeat (for Django check IDs).

| Code | Description |
| --- | --- |
| DJD001 | manage.py presence |
| DJD002 | settings discovery and parsing |
| DJD101 | DEBUG |
| DJD102 | ALLOWED_HOSTS |
| DJD103 | SECURE_SSL_REDIRECT |
| DJD104 | SESSION_COOKIE_SECURE |
| DJD105 | CSRF_COOKIE_SECURE |
| DJD106 | STATIC_ROOT |
| DJD107 | literal SECRET_KEY |
| DJD108 | database configuration |
| DJD109 | literal database passwords |
| DJD201 | WSGI source |
| DJD202 | ASGI source |
| DJD203 | Passenger startup file |
| DJD301 | runtime status |
| DJD302 | native Django check |
| DJD303 | default database connectivity |

Absence of a finding (for example DJD109 when configuration cannot be statically
evaluated) is not evidence that the underlying setting is safe.
