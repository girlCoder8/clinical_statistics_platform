# Validation Strategy (Computerized System Validation outline)

This repository is a **framework**. Using it to support regulatory submissions requires validation under your organisation's CSV/CSA procedures. A suggested outline:

## 1. Risk assessment (GAMP 5 category 5, custom software)
| Component | Risk | Mitigation already in place | Additional activity |
|---|---|---|---|
| Statistical routines (`csp.stats`) | High | Unit tests against reference implementations (statsmodels, R `p.adjust`); mathematical identity tests (single-visit MMRM = ANCOVA); independent R implementation | OQ test scripts with expected results from SAS or R reference runs |
| ADaM derivations | High | Conformance rules; unit tests of derivation rules | Independent derivation QC for ADSL/BDS per study |
| SAP engine | High | Schema validation; traceability check | Requirements traceability matrix (RTM) |
| QC compare / review | Medium | Unit tests | — |
| Plausibility checks | Low (advisory) | Unit tests | Medical review of each knowledge base |

## 2. Qualification
- **IQ:** Docker image digest or locked environment (`pip freeze`, `renv.lock`) recorded. `run_metadata.json` captures package, Python/R and library versions for each run.
- **OQ:** `pytest` + `testthat` suites run in the qualified environment, with the evidence archived (CI artifacts).
- **PQ:** End-to-end run on a study with known results, e.g., re-analysing a completed trial, plus a double-programming PASS.

## 3. 21 CFR Part 11 / Annex 11 considerations
- The audit trail in the reporting DB (`audit_log`) is application level. Production use needs a controlled server, access control, and immutable storage for outputs.
- Electronic signatures are **not** implemented. The sign-off blocks are for wet-ink or an external e-signature system.
- Version control (git) plus protected branches and CODEOWNERS give change control over code and the SAP.

## 4. Change control
Any change to `csp.stats`, `cspR`, or the SAP schema needs a PR with peer review, passing CI (including the parity job), and an impact assessment noting whether re-validation is required.
