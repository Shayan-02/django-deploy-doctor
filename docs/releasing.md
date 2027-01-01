# Maintainer release checklist

CI runs the same reusable release build on branch pushes and pull requests.
It runs the release tests, builds the wheel and source distribution, checks their
metadata, installs each artifact in an isolated environment, smoke-tests both CLI
entry points and scans the synthetic fixture. Download `python-distributions`
from the successful CI run; the ZIP contains both distributions and `SHA256SUMS`.
Extract into a clean directory and run `sha256sum -c SHA256SUMS` (Linux) or
`shasum -a 256 -c SHA256SUMS` (macOS); on PowerShell, compare `Get-FileHash`
outputs using `-Algorithm SHA256` against the manifest. The checksum verifies
integrity, not publisher identity. The PyPI job verifies then removes the manifest. This build has read-only repository permissions,
uses no publishing credentials, and does not publish to PyPI.
The release workflow builds on a push of a matching version tag. PyPI publication is disabled by default; it additionally requires repository variable ENABLE_PYPI_PUBLISH=true, a protected pypi environment, and a configured PyPI trusted publisher. For the initial GitHub pre-release, leave this variable unset or false and attach the verified wheel and sdist to the GitHub Release.

1. Review all CI jobs: supported Python/Django versions, Windows/macOS, composite
   action, HTML browser filters and package build. Review security and API scope.
2. Run the scanner against representative authorized Django deployment fixtures,
   track false positives/unknowns and test real runtime/cPanel integrations in staging.
   Do not treat static checks or the small synthetic benchmark as certification.
3. Check version consistency in `pyproject.toml` and
   `django_deploy_doctor.__version__`; review changelog and docs.
4. For a future separately approved PyPI publication, configure PyPI Trusted Publishing for the exact GitHub repository and
   `.github/workflows/release.yml` workflow, using the protected `pypi` environment.
   Confirm that the intended package name is available or controlled by the maintainer. A pending publisher does not reserve the name.
5. Before merging, review the shared release build in the PR's CI run and download
   its wheel/sdist artifact. No manual dispatch or version tag is required.
   Once the workflow is on the default branch, it can also be manually dispatched
   for a dry build; manual dispatch never publishes.
6. Only after approval, create the exact matching `v<version>` tag on the reviewed
   source. The build, tests, dependency audit and generated demo verification gate
   publication. Wait for successful tag CI and attach its exact artifacts and SHA-256
   checksums to a GitHub pre-release; do not replace published files.
7. Verify installation of the released package and CLI from a clean environment.
   Announce the actual GitHub Release link; only announce a PyPI link after verified publication.

Local validation:

```bash
python -m pip install build twine
python -m build && python -m twine check dist/*
python -m pip install dist/*.whl
django-deploy-doctor --version
python scripts/build_demo.py --check
```

If validation fails, do not overwrite or move published releases; fix the issue
and prepare a new version.

## Dependency and workflow verification

The static wheel has no third-party runtime dependencies. CI audits the actual
resolved Django integration, browser and release build environments using
[pip-audit](https://github.com/pypa/pip-audit); JSON reports are downloadable.
The unpublished local distribution may be skipped by PyPI, but other skipped
packages, audit errors and reported vulnerabilities fail the gate. Use supported
Django patch series ([official support table](https://www.djangoproject.com/download/)).
Audits do not certify operating-system libraries, browser binaries or target
projects. GitHub Actions are pinned to immutable commits resolved from upstream
official repositories; review Dependabot updates before accepting them.
