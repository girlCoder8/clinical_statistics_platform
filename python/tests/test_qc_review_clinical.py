"""QC comparison, peer-review automation, clinical plausibility."""

import numpy as np
import pandas as pd

from csp.clinical.plausibility import check_data, check_results, load_disease_state
from csp.qc.compare import compare_results, qc_passed
from csp.qc.peer_review import review_code, sap_traceability


def _res(vals):
    return pd.DataFrame([("A1", "g", "p", f"s{i}", v) for i, v in enumerate(vals)],
                        columns=["analysis_id", "group", "parameter", "statistic", "value"])


def test_compare_identical_passes():
    assert qc_passed(compare_results(_res([1.0, np.nan, 3.0]), _res([1.0, np.nan, 3.0])))


def test_compare_detects_mismatch_and_missing():
    cmp = compare_results(_res([1.0, 2.0, 3.0]), _res([1.0, 2.1]))
    assert set(cmp["status"]) == {"MATCH", "MISMATCH", "ONLY_IN_PRIMARY"}


def test_compare_respects_tolerance():
    assert qc_passed(compare_results(_res([1.0000001]), _res([1.0]), abs_tol=1e-6, rel_tol=0))
    assert not qc_passed(compare_results(_res([1.001]), _res([1.0]), abs_tol=1e-6, rel_tol=0))


def test_peer_review_flags_r_and_python_issues(tmp_path):
    (tmp_path / "bad.R").write_text('setwd("/home/me")\nx <- rnorm(10)\nf <- function() {\n  library(dplyr)\n}\n')
    (tmp_path / "bad.py").write_text("def f():\n    try:\n        pass\n    except:\n        pass\n")
    ids = set(review_code([tmp_path])["rule_id"])
    assert {"R001", "R003", "R004", "R005", "PY003", "PY006"} <= ids


def test_traceability(sap):
    res = pd.DataFrame({"analysis_id": ["EFF-01", "XTRA"]})
    tr = sap_traceability(sap, res)
    assert "UNPLANNED_OUTPUT" in set(tr["status"]) and "MISSING_OUTPUT" in set(tr["status"])


def test_plausibility_flags_impossible_lab(adam):
    ds = load_disease_state("type2_diabetes")
    bad = {k: v.copy() for k, v in adam.items()}
    i = bad["ADLB"].index[bad["ADLB"]["PARAMCD"] == "HBA1C"][0]
    bad["ADLB"].loc[i, "AVAL"] = 42.0
    f = check_data(bad, ds)
    assert f.loc[(f["check"] == "physiological_limits") & (f["item"] == "HBA1C"), "severity"].item() == "CRITICAL"


def test_plausibility_flags_implausible_effect(sap):
    ds = load_disease_state("type2_diabetes")
    rows = [("EFF-01", "DRUG-X 10 mg vs Placebo @ Week 24", "LSMEAN_DIFF", s, v)
            for s, v in (("estimate", -4.0), ("lcl", -4.3), ("ucl", -3.7))]
    res = pd.DataFrame(rows, columns=["analysis_id", "group", "parameter", "statistic", "value"])
    f = check_results(res, sap, ds)
    assert "CRITICAL" in set(f.loc[f["check"] == "effect_plausibility", "severity"])


def test_all_disease_state_files_parse():
    for name in ("type2_diabetes", "oncology_nsclc", "hypertension"):
        ds = load_disease_state(name)
        assert {"physiological_limits", "competitive_landscape", "aesi"} <= set(ds)
