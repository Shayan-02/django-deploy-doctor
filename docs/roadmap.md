# Roadmap

The project prioritizes practical, reproducible deployment issues rather than a
large collection of checks with weak guarantees.

## 0.1 — initial alpha
- [x] Static analysis and versioned CLI reports
- [x] Hosting entry-point inspection
- [x] Opt-in native Django and database checks
- [x] Local test suite and CI workflow

## Next milestones (proposed, not implemented)
- [ ] Test cPanel/Passenger on a real staging deployment and document reproducible problems
- [ ] Support common split-settings layouts and explicit source-file selection
- [ ] Better static handling of environment-backed assignments without evaluating code
- [ ] Stabilize JSON schema and add SARIF output
- [ ] Package release automation with trusted publishing
- [ ] Collect feedback from Django developers and prioritize confirmed issues

## 0.2 development preview
- [x] Bounded local split settings imports and partial dictionaries.
- [x] Additional security rules and assignment source locations.
- [x] HTML and SARIF reporting; composite GitHub Action.
- [x] Release build and PyPI trusted-publisher workflow (not yet activated).

## Validation before a stable release
- Validate cPanel/Passenger, Docker, and Nginx deployment fixtures on real staging environments.
- Test against a representative corpus of open Django templates; track false positives and unknown results.
- Extend expression handling only with tests for safe, bounded evaluation.
- Confirm action execution, SARIF upload, and package installation from a released artifact.
- Add a documented rule contribution API and additional deployment/performance rules based on user feedback.
