# Changelog

## [1.0.0] - 2026-12-10
### Added
- Python production package `csp`: synthetic SDTM, ADaM derivations, a SQLite reporting DB with metadata, conformance rules and integrity hashes, a SAP schema and execution engine, MMRM (REML, unstructured), ANCOVA, logistic regression, stratified Cox/KM/log-rank, safety and demographic summaries, Hochberg/Holm gatekeeping, double-programming comparison, peer-review automation, clinical plausibility checks, HTML/CSV TLFs, and a CLI.
- R QC package `cspR`: an independent implementation of every SAP analysis type (nlme, emmeans, survival, stats), plus a method selector and result comparison.
- A shared method-selection knowledge base and disease-state knowledge bases (T2D worked example; NSCLC and hypertension templates).
- CI (Python, R, and an end-to-end parity job), a Dockerfile, pre-commit hooks, a PR template, CODEOWNERS, and documentation.
