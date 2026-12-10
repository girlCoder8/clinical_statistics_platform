"""Clinical plausibility & competitive-landscape checks.

Ensures reported data and statistical results make sense for the disease
state *before* they leave the statistics function:

* Data level   - physiological limits, protocol inclusion criteria, implausible changes
* Result level - placebo response vs expectation, effect size vs plausible range,
                 MCID and target product profile, positioning vs competitor classes
* Safety level - AESI incidence vs background rates and mechanism expectations

Knowledge comes from ``config/disease_states/<therapeutic_area>.yaml``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from csp.sap.schema import SAP
from csp.utils import CONFIG_DIR, load_yaml

COLS = ["level", "check", "severity", "item", "message"]


def load_disease_state(name: str, config_dir: Path = CONFIG_DIR) -> dict:
    """Load a disease-state knowledge base by therapeutic area name."""
    return load_yaml(config_dir / "disease_states" / f"{name}.yaml")


def check_data(adam: dict[str, pd.DataFrame], ds: dict) -> pd.DataFrame:
    """Subject/record-level plausibility checks; one finding per rule with counts and examples."""
    out = []
    adlb, adsl = adam.get("ADLB"), adam.get("ADSL")
    if adlb is not None:
        for param, lim in ds.get("physiological_limits", {}).items():
            sub = adlb[adlb["PARAMCD"] == param]
            bad = sub[(sub["AVAL"] < lim["min"]) | (sub["AVAL"] > lim["max"])]
            out.append(dict(level="data", check="physiological_limits", item=param,
                            severity="CRITICAL" if len(bad) else "INFO",
                            message=f"{len(bad)} record(s) outside {lim['min']}-{lim['max']} {lim['unit']}"
                            + (f"; e.g. {bad['USUBJID'].iloc[0]}" if len(bad) else "")))
        for param, mx in ds.get("max_abs_change", {}).items():
            bad = adlb[(adlb["PARAMCD"] == param) & (adlb["CHG"].abs() > mx)]
            out.append(dict(level="data", check="implausible_change", item=param,
                            severity="WARN" if len(bad) else "INFO",
                            message=f"{len(bad)} record(s) with |change| > {mx}"))
    for var, lim in ds.get("inclusion_criteria", {}).items():
        if adsl is not None and var in adsl.columns:
            vals, label = adsl.loc[adsl["ITTFL"] == "Y", var], var
        elif adlb is not None and var in set(adlb["PARAMCD"]):
            b = adlb[(adlb["PARAMCD"] == var) & (adlb["ABLFL"] == "Y")]
            vals, label = b["AVAL"], f"baseline {var}"
        else:
            continue
        n_bad = int(((vals < lim["min"]) | (vals > lim["max"])).sum())
        out.append(dict(level="data", check="inclusion_criteria", item=label,
                        severity="WARN" if n_bad else "INFO",
                        message=f"{n_bad} FAS subject(s) outside protocol range {lim['min']}-{lim['max']}"))
    return pd.DataFrame(out, columns=COLS)


def _get(results: pd.DataFrame, aid: str, group: str, param: str, stat: str) -> float | None:
    r = results[(results["analysis_id"] == aid) & (results["group"] == group)
                & (results["parameter"] == param) & (results["statistic"] == stat)]
    return float(r["value"].iloc[0]) if len(r) else None


def check_results(results: pd.DataFrame, sap: SAP, ds: dict) -> pd.DataFrame:
    """Efficacy-result plausibility and competitive positioning."""
    out = []
    ref, arms = sap.treatments.reference, sap.treatments.arms
    land = ds.get("competitive_landscape", {})
    for a in sap.analyses:
        if a.type not in ("mmrm", "ancova") or not a.paramcd:
            continue
        sfx = f" @ {a.target_visit}" if a.type == "mmrm" else ""
        # placebo response
        exp = ds.get("expected_placebo_response", {}).get(a.paramcd)
        pbo = _get(results, a.id, f"{ref}{sfx}", "LSMEAN", "estimate")
        if exp and pbo is not None:
            ok = exp["min"] <= pbo <= exp["max"]
            out.append(dict(level="result", check="placebo_response", item=a.id, severity="INFO" if ok else "WARN",
                            message=f"Placebo LS mean change {pbo:.2f} "
                                    f"{'within' if ok else 'OUTSIDE'} expected range [{exp['min']}, {exp['max']}]"))
        if a.paramcd != land.get("endpoint"):
            continue
        for arm in [x for x in arms if x != ref]:
            grp = f"{arm} vs {ref}{sfx}"
            est, lcl, ucl = (_get(results, a.id, grp, "LSMEAN_DIFF", s) for s in ("estimate", "lcl", "ucl"))
            if est is None:
                continue
            pr = land["plausible_effect_range"]
            sev = "INFO" if pr["min"] <= est <= pr["max"] else "CRITICAL"
            out.append(dict(level="result", check="effect_plausibility", item=f"{a.id}: {arm}", severity=sev,
                            message=f"Placebo-adjusted effect {est:.2f} (95% CI {lcl:.2f}, {ucl:.2f}) "
                                    f"{'within' if sev == 'INFO' else 'OUTSIDE'} plausible range [{pr['min']}, {pr['max']}]"))
            better = (lambda x, y: x <= y) if land.get("direction") == "lower_is_better" else (lambda x, y: x >= y)
            mcid = land.get("minimal_clinically_important_difference")
            near_null = ucl if land.get("direction") == "lower_is_better" else lcl
            if mcid is not None:
                out.append(dict(level="result", check="mcid", item=f"{a.id}: {arm}",
                                severity="INFO" if better(est, mcid) else "WARN",
                                message=f"Point estimate {'meets' if better(est, mcid) else 'does NOT meet'} "
                                        f"MCID {mcid}; CI bound nearest null "
                                        f"{'excludes' if better(near_null, mcid) else 'includes'} MCID"))
            tpp = land.get("target_product_profile", {})
            if tpp:
                tier = ("upside" if better(est, tpp["upside"]) else "base case" if better(est, tpp["base_case"])
                        else "below base case")
                out.append(dict(level="result", check="target_product_profile", item=f"{a.id}: {arm}",
                                severity="INFO" if tier != "below base case" else "WARN",
                                message=f"Effect {est:.2f} vs TPP base {tpp['base_case']} / upside {tpp['upside']}: {tier}"))
            inside = [b["class"] for b in land.get("benchmarks", []) if b["min"] <= est <= b["max"]]
            own = next((b for b in land.get("benchmarks", []) if b["class"] == sap.study.mechanism_class), None)
            msg = f"Effect {est:.2f} falls within benchmark range of: {', '.join(inside) if inside else 'no class'}."
            sev = "INFO"
            if own:
                if est < own["min"] or est > own["max"]:
                    sev = "WARN"
                    msg += (f" Outside own class ({own['class']}: {own['min']} to {own['max']}) - "
                            f"verify data and confirm with medical/competitive intelligence.")
                else:
                    msg += f" Consistent with own class ({own['class']})."
            out.append(dict(level="result", check="competitive_positioning", item=f"{a.id}: {arm}", severity=sev,
                            message=msg))
    return pd.DataFrame(out, columns=COLS)


def check_safety(results: pd.DataFrame, sap: SAP, ds: dict, soc_pt_analysis: str | None = None) -> pd.DataFrame:
    """Compare AESI incidence with background rates and mechanism-based expectations."""
    aid = soc_pt_analysis or next((a.id for a in sap.analyses if a.type == "ae_soc_pt"), None)
    if aid is None:
        return pd.DataFrame(columns=COLS)
    ref, arms, mech = sap.treatments.reference, sap.treatments.arms, sap.study.mechanism_class
    sub = results[(results["analysis_id"] == aid) & (results["statistic"] == "pct")].copy()
    sub["pt"] = sub["parameter"].str.split(" | ", regex=False).str[-1]
    out = []
    for aesi in ds.get("aesi", []):
        rates = {arm: float(sub.loc[(sub["pt"] == aesi["term"]) & (sub["group"] == arm), "value"].sum()) / 100
                 for arm in arms}
        bg = aesi["background_rate_max"]
        if rates[ref] > bg:
            out.append(dict(level="safety", check="aesi_background", item=aesi["term"], severity="WARN",
                            message=f"Placebo incidence {rates[ref]:.1%} exceeds expected background (<= {bg:.0%})"))
        top = max((a for a in arms if a != ref), key=lambda a: rates[a])
        elevated = rates[top] > max(2 * rates[ref], bg)
        expected = mech in aesi.get("expected_with", [])
        if elevated:
            out.append(dict(level="safety", check="aesi_signal", item=aesi["term"],
                            severity="INFO" if expected else "WARN",
                            message=f"{top} {rates[top]:.1%} vs placebo {rates[ref]:.1%}: "
                                    + ("consistent with known class effect" if expected
                                       else "NOT a known class effect - review with safety physician")))
        else:
            out.append(dict(level="safety", check="aesi_signal", item=aesi["term"], severity="INFO",
                            message=f"No elevation (max active {rates[top]:.1%} vs placebo {rates[ref]:.1%})"))
    return pd.DataFrame(out, columns=COLS)


def write_report(findings: pd.DataFrame, path: str | Path, ds: dict, sap: SAP) -> Path:
    """Markdown plausibility report."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    counts = findings["severity"].value_counts().to_dict()
    lines = [f"# Clinical Plausibility Review — {sap.study.id}", "",
             f"- Disease state: **{ds['disease']}** (knowledge base reviewed {ds.get('last_reviewed', 'n/a')})",
             f"- Mechanism class: **{sap.study.mechanism_class or 'n/a'}**",
             f"- Findings: CRITICAL={counts.get('CRITICAL', 0)}, WARN={counts.get('WARN', 0)}, "
             f"INFO={counts.get('INFO', 0)}", "",
             "> Benchmark ranges are only as good as the knowledge base. Confirm sources in the YAML are current.", ""]
    for lvl in ("data", "result", "safety"):
        sub = findings[findings["level"] == lvl]
        if len(sub):
            lines += [f"## {lvl.title()} checks", "", sub.drop(columns="level").to_markdown(index=False), ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
