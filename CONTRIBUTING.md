# Contributing

1. Create a feature branch. Never commit to `main`.
2. `pip install -e ".[dev]" && pre-commit install && R CMD INSTALL R/cspR`
3. Make your change with tests: pytest for Python, testthat for R.
4. Run `make test` and `csp pipeline`. Double programming must pass.
5. Open a PR using the template. CODEOWNERS assigns an independent statistician.

**Coding standards:** follow PEP 8 via ruff, with a 120-character line limit. Public functions need docstrings. In R, use roxygen headers and write `TRUE`/`FALSE` rather than `T`/`F`. Don't use `setwd()`, absolute paths, or random numbers without a seed. `csp review` enforces these rules.

**Never commit patient-level data.** The pre-commit hook blocks common data formats.
