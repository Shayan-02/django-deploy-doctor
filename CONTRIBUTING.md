# Contributing

Contributions addressing reproducible Django deployment problems are welcome.

1. Open an issue describing the problem, expected result, and minimal synthetic reproduction.
2. Fork and create a feature branch.
3. Install with `python -m pip install -e .`.
4. Add tests covering failure, success, and unknown cases. Run `python -m unittest discover -s tests -v`.
5. Update the README and stable diagnostic ID documentation if needed.
6. Open a pull request describing the observed issue and verification.

Prefer standard-library implementations for the static scanner. Never execute target
code in static checks. Avoid logging environment variables, credentials, exception
messages, or arbitrary third-party output. Do not silently change existing diagnostic IDs.

Use respectful, constructive communication. The maintainer reviews changes against
scope, tests, safety and compatibility; proposals are welcome, but not every feature
will be accepted.
