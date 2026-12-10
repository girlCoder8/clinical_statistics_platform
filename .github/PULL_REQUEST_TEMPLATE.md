## Summary
<!-- What changed and why. Link the SAP section / ticket. -->

## Type of change
- [ ] SAP change (version bumped in `config/sap/*.yaml`, change log updated)
- [ ] New / changed analysis program (Python production)
- [ ] New / changed QC program (R)
- [ ] Reporting DB / ADaM derivation
- [ ] Disease-state knowledge base (sources and review date updated)
- [ ] Tooling / docs

## Statistical peer review (see docs/peer_review_sop.md)
- [ ] `csp pipeline` passes locally: double programming **PASS**, no CRITICAL plausibility findings
- [ ] Method choice justified (attach `csp select-method` output for new endpoints)
- [ ] Model assumptions checked (`csp diagnostics`) and documented
- [ ] Multiplicity handling unchanged or re-justified
- [ ] Production and QC programmers are different people
- [ ] Peer-review package (`outputs/review/peer_review_package.md`) attached

## Reviewer
<!-- Assign an independent statistician via CODEOWNERS -->
