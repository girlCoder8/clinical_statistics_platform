# SOP: Statistical Peer Review of Work Products

**Scope:** SAP and DAP documents, analysis and QC programs, reporting-database derivations, TLFs, and ad-hoc analyses produced by statisticians and statistical programmers.

## 1. Roles
| Role | Responsibility |
|---|---|
| Author | Produces the work product and the automated pre-review package; responds to comments |
| Independent QC programmer | Writes the double-programming implementation from the SAP only, without reading the production code |
| Reviewer (statistician, R3+) | Judges whether the statistics are appropriate; signs off |
| Project statistician | Owns the SAP; settles disagreements |

## 2. Review levels (risk-based)
| Level | When | Required evidence |
|---|---|---|
| **A: Full double programming** | Primary and key secondary endpoints, multiplicity, safety summaries for submission | `csp qc-compare` PASS + full checklist |
| **B: Targeted** | Secondary/exploratory endpoints, sensitivity analyses | Code review + spot-check of 10% of values against an independent calculation |
| **C: Self-check** | Internal ad-hoc, non-decisional | Author checklist only |

## 3. Procedure
1. **The author runs** `csp pipeline` (or the individual steps) and attaches `outputs/review/peer_review_package.md`. The automated part covers:
   - Static code findings: no MAJOR findings may remain open (setwd, absolute paths, random numbers without a seed, bare except, and so on)
   - SAP traceability: every planned analysis produced output, and no unplanned output exists
   - Data lineage: reporting-DB hashes match the values recorded at derivation
   - Double-programming verdict
2. **The reviewer works through the checklist** in section 5 of the package. The automated checks don't replace judgement about:
   - Whether the method fits the estimand (compare with `csp select-method` output; differences from the recommendation must be justified)
   - Model assumptions (`csp diagnostics`), handling of intercurrent events, choice of covariates
   - Clinical plausibility (`csp clinical-check`). Every WARN/CRITICAL finding needs a documented disposition.
3. **Comments** are logged in section 6 of the package. The author responds to each one, and the reviewer marks it resolved.
4. **Decision and sign-off** go in section 7. The signed package is filed in the study TMF/QC folder.

## 4. Handling discrepancies in double programming
1. Confirm that both sides used the same SAP version and the same DB hash (`run_metadata.json`).
2. Each programmer re-reads the SAP independently. Neither reads the other's code until a cause has been found.
3. Classify the cause: SAP ambiguity (fix the SAP, bump its version), a production error, a QC error, or a numerical tolerance issue. A tolerance change needs statistician approval and an entry in the SAP `qc` block.
4. Re-run and record the cause and resolution in the QC report.

> **What double programming cannot catch:** if both programmers read the same wrong rule in the specification, they will agree on the same wrong number. During development of this repo, both implementations reported the KM median confidence limits swapped, and QC PASSED. The error was caught by a reviewer reading the table (a CI that didn't contain its own point estimate). For that reason the reviewer checklist keeps "read the TLFs as a clinician would", and key routines are also unit-tested against external references (for example, `survival::print.survfit`).

## 5. Records
QC report, peer-review package, plausibility report with dispositions, run metadata (versions, hashes, timestamps), and logs. Keep them for the full retention period required for the study.
