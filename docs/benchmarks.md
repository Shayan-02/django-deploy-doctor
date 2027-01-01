# Static scanner benchmark

The scanner is measured against a generated corpus of independent, small
Django-like projects. Each includes two settings modules, a literal override,
an environment-backed secret reference and a deliberately insecure Dockerfile.
The scanner never imports the fixture or accesses the network.

```bash
python -m pip install -e .
python benchmarks/static_scan.py --projects 10 100 500 --repeats 3
```

Project creation is outside the measurement. Each sequential scan must find
a passing DEBUG override, an unknown environment-backed key and a warning for
an explicit root Docker USER. This checks expected detection, not just speed.

## Reference run

Shared Linux x86_64 environment, Python 3.12.16; median of three repetitions.
See [reference-result.json](../benchmarks/reference-result.json) for all timings.

| Synthetic projects | Median elapsed | Median ms/project |
| ---: | ---: | ---: |
| 10 | 0.00618 s | 0.618 |
| 100 | 0.05486 s | 0.549 |
| 500 | 0.25920 s | 0.518 |

The 500-project scan completed in approximately 259 ms in this narrow synthetic
corpus. The results are **not** a guarantee for large real-world repositories:
they exclude CLI process startup, report rendering, dependency imports, network
I/O, complex ASTs and runtime Django checks. OS caching and host load affect the
result. A small corpus runs in CI to validate correctness without a brittle
timing threshold.
