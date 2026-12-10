"""Statistical routines verified against reference implementations and identities."""

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from statsmodels.duration.survfunc import SurvfuncRight, survdiff

from csp.stats.ancova import fit_ancova
from csp.stats.binary import fit_logistic
from csp.stats.mmrm import fit_mmrm
from csp.stats.multiplicity import hierarchical_by_comparison, p_adjust
from csp.stats.survival import kaplan_meier, km_median, logrank

ARMS, REF = ["A", "B", "C"], "A"


@pytest.fixture
def toy():
    rng = np.random.default_rng(1)
    n = 300
    d = pd.DataFrame({"USUBJID": [f"S{i}" for i in range(n)], "TRT": rng.choice(ARMS, n),
                      "REGION": rng.choice(["EU", "NA", "AS"], n), "BASE": rng.normal(8, 1, n)})
    eff = d["TRT"].map({"A": 0.0, "B": -0.5, "C": -0.9})
    d["Y"] = eff - 0.3 * (d["BASE"] - 8) + rng.normal(0, 0.6, n)
    return d


def test_ancova_matches_statsmodels_ols(toy):
    fit = fit_ancova(toy, "Y", "TRT", ARMS, REF, ["BASE"], ["REGION"])
    X = pd.get_dummies(toy[["TRT", "REGION"]], drop_first=True, dtype=float).assign(BASE=toy["BASE"])
    ols = sm.OLS(toy["Y"], sm.add_constant(X)).fit()
    assert fit["diffs"]["B"]["estimate"] == pytest.approx(ols.params["TRT_B"], abs=1e-10)
    assert fit["diffs"]["C"]["se"] == pytest.approx(ols.bse["TRT_C"], abs=1e-10)
    assert fit["diffs"]["C"]["pvalue"] == pytest.approx(ols.pvalues["TRT_C"], rel=1e-8)


def test_mmrm_single_visit_equals_ancova(toy):
    """With one visit the REML MMRM reduces exactly to OLS ANCOVA."""
    d = toy.assign(AVISIT="W24")
    m = fit_mmrm(d, "USUBJID", "AVISIT", ["W24"], "Y", "TRT", ARMS, REF, "BASE", ["REGION"])
    a = fit_ancova(d, "Y", "TRT", ARMS, REF, ["BASE"], ["REGION"])
    for arm in ("B", "C"):
        assert m["diffs"][(arm, "W24")]["estimate"] == pytest.approx(a["diffs"][arm]["estimate"], abs=1e-8)
        assert m["diffs"][(arm, "W24")]["se"] == pytest.approx(a["diffs"][arm]["se"], rel=1e-5)
    assert m["lsmeans"][("A", "W24")]["estimate"] == pytest.approx(a["lsmeans"]["A"]["estimate"], abs=1e-6)


def test_mmrm_recovers_truth_with_dropout():
    rng = np.random.default_rng(3)
    rows, visits = [], ["V1", "V2", "V3"]
    S = np.array([[1.0, 0.6, 0.5], [0.6, 1.2, 0.8], [0.5, 0.8, 1.5]]) * 0.25
    for i in range(600):
        arm = ARMS[i % 3]
        base = rng.normal(8, 1)
        e = rng.multivariate_normal(np.zeros(3), S)
        drop = rng.integers(2, 4) if rng.random() < 0.2 else 3
        for j, v in enumerate(visits[:drop]):
            mu = {"A": 0, "B": -0.4, "C": -0.8}[arm] * (j + 1) / 3 - 0.2 * (base - 8)
            rows.append(dict(USUBJID=i, TRT=arm, AVISIT=v, BASE=base, CHG=mu + e[j]))
    fit = fit_mmrm(pd.DataFrame(rows), "USUBJID", "AVISIT", visits, "CHG", "TRT", ARMS, REF, "BASE")
    assert fit["converged"]
    assert fit["diffs"][("C", "V3")]["estimate"] == pytest.approx(-0.8, abs=0.12)
    assert np.allclose(fit["sigma"], S, atol=0.06)


def test_logistic_matches_statsmodels_glm(toy):
    toy = toy.assign(R=(toy["Y"] < -0.3).astype(int))
    fit = fit_logistic(toy, "R", "TRT", ARMS, REF, ["BASE"], ["REGION"])
    X = pd.get_dummies(toy[["TRT", "REGION"]], drop_first=True, dtype=float).assign(BASE=toy["BASE"])
    glm = sm.GLM(toy["R"], sm.add_constant(X), family=sm.families.Binomial()).fit()
    assert np.log(fit["odds_ratios"]["C"]["estimate"]) == pytest.approx(glm.params["TRT_C"], abs=1e-8)
    assert fit["odds_ratios"]["B"]["pvalue"] == pytest.approx(glm.pvalues["TRT_B"], rel=1e-6)


def test_kaplan_meier_matches_statsmodels():
    rng = np.random.default_rng(5)
    t = np.ceil(rng.exponential(100, 200))
    e = (rng.random(200) < 0.7).astype(int)
    km = kaplan_meier(t, e)
    ref = SurvfuncRight(t, e)
    assert np.allclose(km["surv"].to_numpy(), ref.surv_prob, atol=1e-12)
    med = km_median(km)
    assert med["median"] == km.loc[km["surv"] <= 0.5, "time"].iloc[0]
    assert med["lcl"] <= med["median"] <= med["ucl"]


def test_logrank_matches_statsmodels():
    rng = np.random.default_rng(9)
    t = np.ceil(rng.exponential(100, 300))
    e = (rng.random(300) < 0.8).astype(int)
    g = rng.choice(["A", "B"], 300)
    s = rng.choice(["X", "Y"], 300)
    chi, p = survdiff(t, e, g, strata=s)
    ours = logrank(t, e, g, s)
    assert ours["chisq"] == pytest.approx(chi, rel=1e-8)
    assert ours["pvalue"] == pytest.approx(p, rel=1e-8)


def test_p_adjust_matches_r():
    p = [0.01, 0.04, 0.03, 0.005, 0.20]
    # reference values from R: p.adjust(p, "hochberg") / p.adjust(p, "holm")
    assert np.allclose(p_adjust(p, "hochberg"), [0.04, 0.08, 0.08, 0.025, 0.20])
    assert np.allclose(p_adjust(p, "holm"), [0.04, 0.09, 0.09, 0.025, 0.20])
    assert np.allclose(p_adjust(p, "bonferroni"), [0.05, 0.20, 0.15, 0.025, 1.0])


def test_gatekeeping_blocks_untested_comparison():
    fams = [{"name": "primary", "method": "hochberg", "analyses": ["P"]},
            {"name": "secondary", "method": "holm", "analyses": ["S"]}]
    pv = {("P", "low"): 0.20, ("P", "high"): 0.001, ("S", "low"): 0.0001, ("S", "high"): 0.01}
    res = {(r["analysis_id"], r["comparison"]): r for r in hierarchical_by_comparison(fams, pv)}
    assert not res[("P", "low")]["rejected"] and res[("P", "high")]["rejected"]
    assert not res[("S", "low")]["tested"]          # gated out despite tiny p
    assert res[("S", "high")]["rejected"]
