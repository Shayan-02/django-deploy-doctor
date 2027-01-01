# Maintainer release checklist

CI runs the same reusable release build on branch pushes and pull requests.
It runs the release tests, builds the wheel and source distribution, checks their
metadata, installs each artifact in an isolated environment, smoke-tests both CLI
entry points and scans the synthetic fixture. Download `python-distributions`
from the successful CI run. This build has read-only repository permissions,
uses no publishing credentials, and does not publish to PyPI.
The release workflow publishes only on a push of a matching version tag.
The package still needs a configured PyPI project and trusted publisher.

1. Review all CI jobs: supported Python/Django versions, Windows/macOS, composite
   action, HTML browser filters and package build. Review security and API scope.
2. Run the scanner against representative authorized Django deployment fixtures,
   track false positives/unknowns and test real runtime/cPanel integrations in staging.
   Do not treat static checks or the small synthetic benchmark as certification.
3. Check version consistency in `pyproject.toml` and
   `django_deploy_doctor.__version__`; review changelog and docs.
4. Configure PyPI Trusted Publishing for the exact GitHub repository and
   `.github/workflows/release.yml` workflow, using the protected `pypi` environment.
   Confirm that the intended package name is available or controlled by the maintainer.
5. Before merging, review the shared release build in the PR's CI run and download
   its wheel/sdist artifact. No manual dispatch or version tag is required.
   Once the workflow is on the default branch, it can also be manually dispatched
   for a dry build; manual dispatch never publishes.
6. Only after approval, create the exact matching `v<version>` tag on the reviewed
   source. The build, tests and generated demo verification gate publishing.
7. Verify installation of the released package and CLI from a clean environment.
   Announce the actual package link only after successful publication.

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
