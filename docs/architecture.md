# Architecture

## Design principles
1. **Specification as code.** The SAP, method rules and disease-state knowledge are YAML files, checked against a schema and reviewed like code.
2. **Independent double programming.** Python and R share inputs (the DB) and an output format, but no code. Agreement within the tolerances set in the SAP is the QC criterion.
3. **One long result format** (`analysis_id, group, parameter, statistic, value`), so any new analysis type is comparable without custom QC code.
4. **Traceability.** Run metadata records the SAP hash, DB hash, versions and timestamps. Integrity hashes cover each dataset, and the audit log records each run.
5. **Fail loudly.** Blocking conformance failures stop SAP execution. A QC mismatch or CRITICAL plausibility finding gives a non-zero exit code, which fails CI.

## Result format conventions
| Analysis | group | parameter | statistics |
|---|---|---|---|
| mmrm | `<arm> @ <visit>` / `<arm> vs <ref> @ <visit>` / `<arm>` | LSMEAN / LSMEAN_DIFF / N_SUBJECTS | estimate, se, lcl, ucl, pvalue / n |
| ancova | `<arm>` / `<arm> vs <ref>` | LSMEAN / LSMEAN_DIFF / N | as above |
| logistic | `<arm>` / `<arm> vs <ref>` | RESPONDERS / ODDS_RATIO | n, N, pct / estimate, lcl, ucl, pvalue |
| cox_km | `<arm>` / `<arm> vs <ref>` | EVENTS, KM_MEDIAN / HAZARD_RATIO, LOGRANK | n, N; median, lcl, ucl / estimate, lcl, ucl, pvalue; chisq, pvalue |
| ae_overview | `<arm>` | category label | n, pct |
| ae_soc_pt | `<arm>` | `SOC` or `SOC \| PT` | n, pct |
| demographics | `<arm>` or `Total` | variable or `variable=level` | n, mean, sd, median, min, max / n, pct |
| multiplicity | `<arm> vs <ref>` | MULTIPLICITY | adj_pvalue, rejected |

## Conventions both implementations follow
- Categorical covariate levels are sorted in C locale. The reference arm comes from the SAP.
- LS means follow emmeans: covariates at their mean (for MMRM, the subject-level mean of baseline), with equal weights across factor levels.
- MMRM uses unstructured covariance, REML, model-based SE, and residual df (N − p).
- KM uses the Greenwood variance with a log(−log) CI. The median is the first time S(t) ≤ 0.5; the lower (upper) limit is the first time the lower (upper) confidence curve reaches 0.5.
- The Cox model uses Efron ties and is stratified by the SAP strata. The log-rank test is stratified and pairwise against the reference.

## Adding a new analysis type
1. Add the type to `AnalysisType` and `REQUIRED_FIELDS` in `csp/sap/schema.py`.
2. Write the statistical routine in `csp/stats/` with unit tests against a reference.
3. Add a handler in `csp/sap/runner.py` that emits rows in the result format.
4. Write the independent R handler in `R/cspR/R/` and add a branch to `run_sap()`.
5. Add a table builder in `csp/tlf/tables.py`.
6. Add the analysis to the SAP and confirm `csp pipeline` reaches QC PASS.
