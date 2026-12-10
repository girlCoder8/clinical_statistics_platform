"""SDTM -> ADaM derivations (ADSL, ADLB, ADTTE, ADAE).

Derivation rules follow CDISC ADaM IG conventions; each derived variable is
documented in ``ADAM_SPEC`` which is written to the reporting database as
variable-level metadata (a lightweight define.xml equivalent).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

REGION_MAP = {"USA": "North America", "CAN": "North America", "DEU": "Europe", "POL": "Europe",
              "ESP": "Europe", "JPN": "Asia", "KOR": "Asia"}
TRTN_MAP = {"Placebo": 0, "DRUG-X 5 mg": 5, "DRUG-X 10 mg": 10}
AVISITN_MAP = {"Screening": -1, "Baseline": 0, "Week 6": 6, "Week 12": 12, "Week 18": 18, "Week 24": 24}
TEAE_WINDOW_DAYS = 30

ADAM_SPEC: dict[str, list[tuple[str, str, str]]] = {
    "ADSL": [
        ("STUDYID", "Study Identifier", "text"), ("USUBJID", "Unique Subject Identifier", "text"),
        ("SITEID", "Study Site Identifier", "text"), ("AGE", "Age", "integer"),
        ("AGEGR1", "Pooled Age Group 1", "text"), ("SEX", "Sex", "text"), ("RACE", "Race", "text"),
        ("COUNTRY", "Country", "text"), ("REGION", "Geographic Region (Randomisation Stratum)", "text"),
        ("TRT01P", "Planned Treatment for Period 01", "text"), ("TRT01PN", "Planned Treatment (N)", "integer"),
        ("TRT01A", "Actual Treatment for Period 01", "text"), ("TRTSDT", "Date of First Exposure", "date"),
        ("TRTEDT", "Date of Last Exposure", "date"), ("TRTDURD", "Total Treatment Duration (Days)", "integer"),
        ("RANDFL", "Randomized Population Flag", "text"), ("SAFFL", "Safety Population Flag", "text"),
        ("ITTFL", "Full Analysis Set Flag", "text"), ("PPROTFL", "Per-Protocol Population Flag", "text"),
        ("EOSSTT", "End of Study Status", "text"), ("DCSREAS", "Reason for Discontinuation", "text"),
        ("WEIGHTBL", "Baseline Weight (kg)", "float"), ("BMIBL", "Baseline BMI (kg/m2)", "float"),
        ("HBA1CBL", "Baseline HbA1c (%)", "float"), ("FPGBL", "Baseline FPG (mg/dL)", "float"),
    ],
    "ADLB": [
        ("USUBJID", "Unique Subject Identifier", "text"), ("PARAMCD", "Parameter Code", "text"),
        ("PARAM", "Parameter", "text"), ("AVISIT", "Analysis Visit", "text"),
        ("AVISITN", "Analysis Visit (N)", "integer"), ("ADT", "Analysis Date", "date"),
        ("ADY", "Analysis Relative Day", "integer"), ("AVAL", "Analysis Value", "float"),
        ("BASE", "Baseline Value", "float"), ("CHG", "Change from Baseline", "float"),
        ("PCHG", "Percent Change from Baseline", "float"), ("ABLFL", "Baseline Record Flag", "text"),
        ("ANL01FL", "Analysis Flag 01 (post-baseline scheduled)", "text"),
        ("CRIT1", "Analysis Criterion 1", "text"), ("CRIT1FL", "Criterion 1 Evaluation Result Flag", "text"),
    ],
    "ADTTE": [
        ("USUBJID", "Unique Subject Identifier", "text"), ("PARAMCD", "Parameter Code", "text"),
        ("PARAM", "Parameter", "text"), ("STARTDT", "Time-to-Event Origin Date", "date"),
        ("ADT", "Analysis Date", "date"), ("AVAL", "Analysis Value (days)", "float"),
        ("CNSR", "Censor (0=event, 1=censored)", "integer"), ("EVNTDESC", "Event or Censoring Description", "text"),
    ],
    "ADAE": [
        ("USUBJID", "Unique Subject Identifier", "text"), ("AESEQ", "Sequence Number", "integer"),
        ("AEBODSYS", "Body System or Organ Class", "text"), ("AEDECOD", "Dictionary-Derived Term", "text"),
        ("AESEV", "Severity/Intensity", "text"), ("AESER", "Serious Event", "text"),
        ("AEREL", "Causality", "text"), ("AEACN", "Action Taken with Study Treatment", "text"),
        ("ASTDT", "Analysis Start Date", "date"), ("ASTDY", "Analysis Start Relative Day", "integer"),
        ("TRTEMFL", "Treatment Emergent Analysis Flag", "text"),
    ],
}
ADSL_CARRY = ["STUDYID", "SITEID", "TRT01P", "TRT01PN", "TRT01A", "REGION", "ITTFL", "SAFFL", "PPROTFL", "TRTSDT", "TRTEDT"]


def _to_date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.replace("", np.nan), format="%Y-%m-%d", errors="coerce")


def derive_adsl(sdtm: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Subject-level analysis dataset."""
    dm, ds, dv, lb, vs = (sdtm[k] for k in ("DM", "DS", "DV", "LB", "VS"))
    adsl = dm[["STUDYID", "USUBJID", "SITEID", "AGE", "SEX", "RACE", "COUNTRY", "ARM", "ACTARM",
               "RFXSTDTC", "RFXENDTC"]].copy()
    adsl["AGEGR1"] = np.where(adsl["AGE"] < 65, "<65", ">=65")
    adsl["REGION"] = adsl["COUNTRY"].map(REGION_MAP)
    adsl["TRT01P"] = adsl["ARM"]
    adsl["TRT01PN"] = adsl["TRT01P"].map(TRTN_MAP).astype(int)
    adsl["TRT01A"] = np.where(adsl["ACTARM"].isin(TRTN_MAP), adsl["ACTARM"], "")
    adsl["TRTSDT"] = _to_date(adsl["RFXSTDTC"])
    adsl["TRTEDT"] = _to_date(adsl["RFXENDTC"])
    adsl["TRTDURD"] = (adsl["TRTEDT"] - adsl["TRTSDT"]).dt.days + 1
    adsl["RANDFL"] = "Y"
    adsl["SAFFL"] = np.where(adsl["TRTSDT"].notna(), "Y", "N")
    adsl["ITTFL"] = np.where((adsl["RANDFL"] == "Y") & adsl["TRTSDT"].notna(), "Y", "N")

    disp = ds[ds["DSCAT"] == "DISPOSITION EVENT"].set_index("USUBJID")["DSDECOD"]
    adsl["EOSSTT"] = np.where(adsl["USUBJID"].map(disp) == "COMPLETED", "COMPLETED", "DISCONTINUED")
    adsl["DCSREAS"] = np.where(adsl["EOSSTT"] == "COMPLETED", "", adsl["USUBJID"].map(disp))
    major_pd = set(dv.loc[dv["DVCAT"] == "MAJOR", "USUBJID"]) if not dv.empty else set()
    adsl["PPROTFL"] = np.where((adsl["ITTFL"] == "Y") & (adsl["EOSSTT"] == "COMPLETED")
                               & ~adsl["USUBJID"].isin(major_pd), "Y", "N")

    bl_lab = lb[lb["LBBLFL"] == "Y"].pivot_table(index="USUBJID", columns="LBTESTCD", values="LBSTRESN")
    adsl["HBA1CBL"] = adsl["USUBJID"].map(bl_lab["HBA1C"])
    adsl["FPGBL"] = adsl["USUBJID"].map(bl_lab["FPG"])
    bl_vs = vs[vs["VSBLFL"] == "Y"].pivot_table(index="USUBJID", columns="VSTESTCD", values="VSSTRESN")
    adsl["WEIGHTBL"] = adsl["USUBJID"].map(bl_vs["WEIGHT"])
    adsl["BMIBL"] = (adsl["WEIGHTBL"] / (adsl["USUBJID"].map(bl_vs["HEIGHT"]) / 100) ** 2).round(1)

    cols = [c for c, _, _ in ADAM_SPEC["ADSL"]]
    return adsl[cols].sort_values("USUBJID").reset_index(drop=True)


def derive_adlb(sdtm: dict[str, pd.DataFrame], adsl: pd.DataFrame) -> pd.DataFrame:
    """Laboratory BDS dataset with baseline, change and responder criterion."""
    lb = sdtm["LB"].copy()
    adlb = pd.DataFrame({
        "USUBJID": lb["USUBJID"], "PARAMCD": lb["LBTESTCD"],
        "PARAM": lb["LBTEST"] + " (" + lb["LBSTRESU"] + ")", "AVISIT": lb["VISIT"],
        "AVISITN": lb["VISIT"].map(AVISITN_MAP), "ADT": _to_date(lb["LBDTC"]), "ADY": lb["LBDY"],
        "AVAL": lb["LBSTRESN"].astype(float), "ABLFL": lb["LBBLFL"].fillna(""),
    })
    base = adlb.loc[adlb["ABLFL"] == "Y", ["USUBJID", "PARAMCD", "AVAL"]].rename(columns={"AVAL": "BASE"})
    adlb = adlb.merge(base, on=["USUBJID", "PARAMCD"], how="left", validate="many_to_one")
    post = adlb["AVISITN"] > 0
    adlb["CHG"] = np.where(post, adlb["AVAL"] - adlb["BASE"], np.nan)
    adlb["PCHG"] = np.where(post, 100 * adlb["CHG"] / adlb["BASE"], np.nan)
    adlb["ANL01FL"] = np.where(post, "Y", "")
    is_a1c = adlb["PARAMCD"] == "HBA1C"
    adlb["CRIT1"] = np.where(is_a1c, "HbA1c < 7.0%", "")
    adlb["CRIT1FL"] = np.where(is_a1c & post, np.where(adlb["AVAL"] < 7.0, "Y", "N"), "")

    cols = [c for c, _, _ in ADAM_SPEC["ADLB"]]
    out = adlb[cols].merge(adsl[["USUBJID"] + ADSL_CARRY], on="USUBJID", how="left")
    return out.sort_values(["USUBJID", "PARAMCD", "AVISITN"]).reset_index(drop=True)


def derive_adtte(sdtm: dict[str, pd.DataFrame], adsl: pd.DataFrame) -> pd.DataFrame:
    """Time to first glycemic rescue; censored at last exposure or Day 168."""
    cm = sdtm["CM"]
    trt = adsl[adsl["SAFFL"] == "Y"][["USUBJID", "TRTSDT", "TRTEDT"]].copy()
    first = (cm[cm["CMCAT"] == "RESCUE MEDICATION"].assign(CMDT=lambda d: _to_date(d["CMSTDTC"]))
             .groupby("USUBJID")["CMDT"].min()) if not cm.empty else pd.Series(dtype="datetime64[ns]")
    trt["EVDT"] = trt["USUBJID"].map(first)
    cap = trt["TRTSDT"] + pd.Timedelta(days=167)
    trt["CNSDT"] = trt[["TRTEDT"]].assign(cap=cap).min(axis=1)
    event = trt["EVDT"].notna() & (trt["EVDT"] <= trt["CNSDT"])
    trt["ADT"] = np.where(event, trt["EVDT"], trt["CNSDT"])
    trt["ADT"] = pd.to_datetime(trt["ADT"])
    adtte = pd.DataFrame({
        "USUBJID": trt["USUBJID"], "PARAMCD": "TTRESC", "PARAM": "Time to First Glycemic Rescue (days)",
        "STARTDT": trt["TRTSDT"], "ADT": trt["ADT"],
        "AVAL": ((trt["ADT"] - trt["TRTSDT"]).dt.days + 1).astype(float),
        "CNSR": np.where(event, 0, 1).astype(int),
        "EVNTDESC": np.where(event, "RESCUE MEDICATION STARTED", "CENSORED AT LAST EXPOSURE / DAY 168"),
    })
    out = adtte.merge(adsl[["USUBJID"] + ADSL_CARRY], on="USUBJID", how="left")
    return out.sort_values("USUBJID").reset_index(drop=True)


def derive_adae(sdtm: dict[str, pd.DataFrame], adsl: pd.DataFrame) -> pd.DataFrame:
    """Adverse event analysis dataset with treatment-emergent flag."""
    ae = sdtm["AE"].copy()
    ae["ASTDT"] = _to_date(ae["AESTDTC"])
    ae = ae.drop(columns=["STUDYID"]).merge(adsl[["USUBJID"] + ADSL_CARRY], on="USUBJID", how="left")
    ae["ASTDY"] = (ae["ASTDT"] - ae["TRTSDT"]).dt.days
    ae["ASTDY"] = np.where(ae["ASTDY"] >= 0, ae["ASTDY"] + 1, ae["ASTDY"])
    window_end = ae["TRTEDT"] + pd.Timedelta(days=TEAE_WINDOW_DAYS)
    ae["TRTEMFL"] = np.where((ae["ASTDT"] >= ae["TRTSDT"]) & (ae["ASTDT"] <= window_end), "Y", "")
    cols = [c for c, _, _ in ADAM_SPEC["ADAE"]]
    return ae[cols + [c for c in ADSL_CARRY]].sort_values(["USUBJID", "AESEQ"]).reset_index(drop=True)


def derive_all(sdtm: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Run every derivation in dependency order."""
    adsl = derive_adsl(sdtm)
    return {"ADSL": adsl, "ADLB": derive_adlb(sdtm, adsl), "ADTTE": derive_adtte(sdtm, adsl),
            "ADAE": derive_adae(sdtm, adsl)}
