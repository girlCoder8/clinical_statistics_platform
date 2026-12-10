"""Synthetic data reproducibility and ADaM derivation rules."""

import numpy as np
import pandas as pd

from csp.data.synthetic import SynthConfig, generate_sdtm
from csp.db.validation import blocking_failures, validate
from csp.utils import dataframe_sha256


def test_generation_is_deterministic():
    a = generate_sdtm(SynthConfig(n_subjects=60, seed=7))
    b = generate_sdtm(SynthConfig(n_subjects=60, seed=7))
    assert all(dataframe_sha256(a[k]) == dataframe_sha256(b[k]) for k in a)


def test_randomisation_is_balanced(sdtm):
    counts = sdtm["DM"]["ARM"].value_counts()
    assert counts.max() - counts.min() <= 2


def test_validation_passes(adam):
    assert blocking_failures(validate(adam)).empty


def test_change_from_baseline(adam):
    lb = adam["ADLB"][adam["ADLB"]["ANL01FL"] == "Y"]
    assert np.allclose(lb["CHG"], lb["AVAL"] - lb["BASE"])


def test_pretreatment_ae_not_emergent(adam):
    ae = adam["ADAE"]
    assert (ae.loc[ae["ASTDT"] < ae["TRTSDT"], "TRTEMFL"] == "").all()
    assert (ae.loc[ae["AEDECOD"] == "Back pain", "TRTEMFL"] == "").all()


def test_tte_within_treatment_window(adam):
    t = adam["ADTTE"]
    assert t["AVAL"].between(1, 168).all()
    assert set(t["CNSR"]) <= {0, 1}


def test_populations_nested(adam):
    s = adam["ADSL"]
    assert ((s["PPROTFL"] == "Y") <= (s["ITTFL"] == "Y")).all()
    assert (s.loc[s["SAFFL"] == "N", "TRTSDT"].isna()).all()


def test_validation_detects_duplicate_subject(adam):
    bad = {k: v.copy() for k, v in adam.items()}
    bad["ADSL"] = pd.concat([bad["ADSL"], bad["ADSL"].iloc[[0]]])
    res = validate(bad)
    assert res.loc[res["rule_id"] == "ADSL-001", "status"].item() == "FAIL"
