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
