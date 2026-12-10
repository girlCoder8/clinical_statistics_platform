# Statistical Peer Review Package

- Work product: **STUDY-001 SAP v1.0 analyses**
- Author: **n/a**
- Automated pre-review verdict: **PASS**

## 1. Static code review

0 finding(s); 0 MAJOR.

## 2. SAP traceability

| analysis_id   | status   |
|:--------------|:---------|
| DEM-01        | OK       |
| EFF-01        | OK       |
| EFF-02        | OK       |
| EFF-03        | OK       |
| EFF-04        | OK       |
| EFF-05        | OK       |
| SAF-01        | OK       |
| SAF-02        | OK       |

## 3. Data lineage (reporting DB integrity)

| layer   | dataset   | status   |
|:--------|:----------|:---------|
| sdtm    | DM        | OK       |
| sdtm    | DS        | OK       |
| sdtm    | DV        | OK       |
| sdtm    | LB        | OK       |
| sdtm    | VS        | OK       |
| sdtm    | AE        | OK       |
| sdtm    | CM        | OK       |
| adam    | ADSL      | OK       |
| adam    | ADLB      | OK       |
| adam    | ADTTE     | OK       |
| adam    | ADAE      | OK       |

## 4. Double programming

Verdict: **PASS**

## 5. Reviewer checklist

- [ ] Statistical method is appropriate for the endpoint, design and estimand (see method selector output)
- [ ] Analysis population, visit windows and intercurrent-event handling match the SAP
- [ ] Model covariates and stratification factors match the randomisation scheme
- [ ] Multiplicity strategy implemented as pre-specified; adjusted p-values reproduced
- [ ] Model assumptions checked and documented (diagnostics output reviewed)
- [ ] Results are clinically plausible for the disease state (see clinical plausibility report)
- [ ] TLF titles, footnotes, populations and decimal precision follow the TLF shells
- [ ] Program headers, change history and log files reviewed; no warnings/errors in logs

## 6. Reviewer comments

| # | Location | Comment | Author response | Resolved |
|---|---|---|---|---|
| 1 | | | | |

## 7. Decision

- [ ] Approved  - [ ] Approved with comments  - [ ] Revise and resubmit

| Role | Name | Signature | Date |
|---|---|---|---|
| Author | | | |
| Reviewer | | | |