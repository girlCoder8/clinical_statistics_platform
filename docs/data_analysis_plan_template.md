# Data Analysis Plan (DAP) Template

> Use this for each endpoint or analysis family. Sections marked ⚙ map directly to fields in `config/sap/<study>.yaml`, so the document and the code stay in sync.

## 1. Administrative
- Study / protocol: ⚙ `study.id`, `study.title` · SAP version: ⚙ `study.sap_version`
- Author · Reviewer · Date · Change history

## 2. Objective and estimand (ICH E9(R1)) ⚙ `analyses[].estimand`
| Attribute | Definition |
|---|---|
| Population | |
| Variable (endpoint, timepoint) | |
| Treatment condition(s) | |
| Intercurrent events and strategies | e.g., discontinuation: hypothetical; rescue: treatment policy |
| Population-level summary | e.g., difference in LS means |

## 3. Data sources and reporting database
- SDTM domains used; ADaM datasets and key derivations (⚙ `dataset`, `paramcd`)
- Visit windows, baseline definition, analysis flags (ANL01FL, CRIT1FL)
- Conformance rules applied (`csp.db.validation`) and how failures are handled
- Data contacts: CRA / data management for queries; project statistician for the specification

## 4. Statistical method selection
- Endpoint characteristics: type, repeated measures, distribution, stratification, event rate
- **Recommended method:** paste the `csp select-method ...` output
- Justification for any departure from the recommendation
- Assumptions and how they will be checked (`csp diagnostics`), with pre-specified fall-backs (e.g., UN → Toeplitz → AR(1) → CS if the model doesn't converge)

## 5. Primary analysis ⚙ `type`, covariates, `visits`, `target_visit`
Model statement, covariates, covariance structure, degrees-of-freedom method, estimate and CI.

## 6. Missing data and sensitivity analyses
Primary assumption (MAR/MNAR), sensitivity analyses (reference-based MI, tipping point), supportive analyses.

## 7. Multiplicity ⚙ `multiplicity.families`
Hypotheses, testing order or graph, how alpha is split, and the justification for FWER control.

## 8. Clinical context ⚙ `study.therapeutic_area`, `study.mechanism_class`
- Expected placebo response, MCID, target product profile
- Competitor benchmarks (with sources) used to judge plausibility
- Adverse events of special interest and expected class effects

## 9. Outputs
TLF shells (numbering, titles, populations, decimals ⚙ `reporting.decimals`).

## 10. Quality control
Review level (A/B/C per `docs/peer_review_sop.md`), QC programmer, tolerances ⚙ `qc`.
