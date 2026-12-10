# Clinical Statistics Platform (CSP)

A Python + R repository for a **Computational Statistician (R2–R4)** who writes data analysis plans for clinical trials and then carries them out. It takes the work from SDTM data to finished tables. Each analysis is programmed twice, once in each language, and a reviewer can check every step.

The **Python** package (`csp`) is the production code. The **R** package (`cspR`) is a separate QC version written with standard R packages (`nlme`, `emmeans`, `survival`). Both read the same machine-readable SAP and the same reporting database. Their outputs use the same format, so the two sets of results can be compared row by row.

| Job responsibility | What the repo provides | Where |
|---|---|---|
| **1. Help choose statistical methods** | A rule base that picks a method from the endpoint type, design and data features. It returns the primary method, sensitivity analyses, assumptions to check, the R and Python functions to use, references, and prompts for defining the estimand (ICH E9(R1)). Assumption checks are included: normality, variance homogeneity, and parallel slopes. | `config/method_rules.yaml`, `csp select-method`, `csp diagnostics`, `cspR::select_method()` |
| **2. Peer review colleagues' work** | Double programming: Python and R results compared within tolerances set in the SAP. Static code review rules for R and Python. A check that every SAP analysis produced output. A data-lineage hash check. A reviewer checklist with sign-off. | `csp qc-compare`, `csp review`, `docs/peer_review_sop.md` |
| **3. Build reporting databases; analyze with CRAs and project statisticians** | SDTM → ADaM (ADSL, ADLB, ADTTE, ADAE) derivations. A SQLite reporting database with dataset and variable metadata, conformance rules, an audit log, and integrity hashes. | `csp build-db`, `python/src/csp/adam`, `python/src/csp/db` |
| **4. Carry out the SAP as written** | A YAML SAP checked against a schema. It covers MMRM, ANCOVA, logistic regression with NRI, stratified Cox/KM/log-rank, AE incidence, demographics, and multiplicity gatekeeping. Tables are built from the results that passed QC. | `config/sap/STUDY-001.yaml`, `csp run-sap`, `csp tlf` |
| **5. Check accuracy against the disease state and competitors** | Checks on physiological limits, inclusion criteria, placebo response, plausible effect sizes, MCID, target product profile, position against competitor drug classes, and AESI rates compared with background rates and with what the drug's mechanism predicts. | `config/disease_states/*.yaml`, `csp clinical-check` |

## Quick start

```bash
pip install -e ".[dev]"          # Python 3.10+
R CMD INSTALL R/cspR             # R 4.1+ with DBI, RSQLite, yaml, jsonlite, nlme, emmeans, survival
csp pipeline                     # DB -> Python SAP -> R QC -> compare -> review -> plausibility -> TLFs
```

Outputs:

```
outputs/python/results.csv                     production results (long format) + run_metadata.json
outputs/r/results.csv                          independent QC results
outputs/qc/double_programming_report.md        PASS/FAIL with discrepancy listing + sign-off block
outputs/review/peer_review_package.md          code findings, traceability, lineage, checklist
outputs/clinical/plausibility_report.md        disease-state & competitive-landscape review
outputs/tlf/STUDY-001_TLFs.html                Tables 14.1.x – 14.3.x (+ one CSV per table)
```

Individual steps: `make db run-py run-r qc review clinical tlf` (run `make help` to list them).

## Method selection example

```bash
csp select-method --endpoint-type continuous --repeated-measures
csp select-method --endpoint-type binary --stratified --noninferiority
csp select-method --endpoint-type time_to_event --non-ph --json
```

```r
cspR::select_method("count", overdispersed = TRUE, rules_path = "config/method_rules.yaml")
```

## Architecture

```mermaid
flowchart LR
  SDTM[SDTM domains] --> ADaM[ADaM derivations] --> VAL{Conformance rules}
  VAL -->|pass| DB[(Reporting DB<br/>data + metadata + audit + hashes)]
  SAP[SAP YAML<br/>schema-validated] --> PY[Python production<br/>csp run-sap]
  SAP --> R[R independent QC<br/>cspR::run_sap]
  DB --> PY & R
  PY --> CMP{Double-programming<br/>compare}
  R --> CMP
  CMP --> REV[Peer-review package]
  PY --> CLIN[Clinical plausibility<br/>disease state + competitors]
  CMP -->|PASS| TLF[TLFs from QC'd results]
```

How the parts fit:
- **One SAP, two implementations.** The SAP YAML is the single source of truth. Changing it means a version bump and a peer review (enforced by CODEOWNERS and the PR template).
- **The QC really is independent.** R uses different algorithms (`nlme::gls` + `emmeans` versus a custom REML optimizer, `glm` versus Newton-Raphson, `coxph` versus statsmodels), so matching results show agreement rather than shared code. On the demo study, all 597 result rows match. Exact methods agree to about 1e-14; MMRM agrees to about 4e-5.
- **Tables come only from QC'd numbers.** `csp tlf` reads `results.csv` and never recomputes anything.
- **Data lineage.** Each dataset's SHA-256 hash is recorded when it is derived. `csp review` recomputes the hashes to show the analysis data hasn't changed since then.

## Repository layout

```
config/
  sap/STUDY-001.yaml            machine-readable SAP (estimands, analyses, multiplicity, QC tolerances)
  method_rules.yaml             method-selection knowledge base (shared by Python & R)
  disease_states/*.yaml         T2D (worked example), NSCLC and hypertension templates
python/src/csp/
  data/        synthetic SDTM generator (seeded, realistic Phase 3 T2D study)
  adam/        SDTM -> ADaM derivations + variable-level metadata spec
  db/          reporting DB, conformance rules, integrity verification
  methods/     method selector, assumption diagnostics
  sap/         SAP schema (pydantic) and execution engine
  stats/       MMRM (REML/UN), ANCOVA, logistic, KM/log-rank/Cox, safety, descriptive, multiplicity
  qc/          double-programming comparison, peer-review automation
  clinical/    disease-state plausibility & competitive positioning
  tlf/         table rendering (HTML + CSV)
python/tests/  pytest suite (51 tests, 94% coverage) incl. Python-vs-R parity test
R/cspR/        R package: independent QC implementation, method selector, compare; testthat suite
docs/          architecture, DAP template, peer-review SOP, validation strategy
```

## Adapting to a real study

1. Point `csp build-db --sdtm-dir <folder of SDTM CSVs>` at your data, or replace `csp.data` with your EDC/SDTM extract. Extend `csp.adam.derive` to follow your ADaM specification.
2. Copy `config/sap/STUDY-001.yaml`, then encode your SAP and run `pre-commit` to validate it.
3. Fill in `config/disease_states/<area>.yaml` with **sourced** benchmarks from a current SLR or NMA. The shipped numbers are illustrative placeholders.
4. Keep production and QC with **different programmers**. The roles can be swapped (R production, Python QC); `cspR::qc_compare()` covers that case.

> **Regulatory note:** This is a framework, not a validated system. Before it supports GxP submissions, follow `docs/validation_strategy.md` (risk assessment, IQ/OQ/PQ, controlled environments, 21 CFR Part 11 controls).
