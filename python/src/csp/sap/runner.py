"""SAP execution engine: SAP YAML + reporting DB -> long-format results.

Every analysis type has a handler that (1) selects the analysis population and
records, (2) calls the statistical routine, and (3) emits rows in the shared
result schema ``analysis_id, group, parameter, statistic, value``. The R QC
implementation (``cspR::run_sap``) emits the identical schema so the two can be
compared mechanically by ``csp.qc.compare``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from csp import RESULT_COLUMNS
from csp.db.reporting_db import log_event, read_dataset, read_table
from csp.sap.schema import SAP, Analysis, load_sap
from csp.stats.ancova import fit_ancova
from csp.stats.binary import fit_logistic
from csp.stats.descriptive import summarise_categorical, summarise_continuous
from csp.stats.mmrm import fit_mmrm
from csp.stats.multiplicity import hierarchical_by_comparison
from csp.stats.safety import ae_overview, ae_soc_pt
from csp.stats.survival import fit_cox_km
from csp.utils import file_sha256, get_logger, run_metadata, write_json

SAFETY_TYPES = {"ae_overview", "ae_soc_pt"}


class Context:
    """Per-run state shared by handlers."""

    def __init__(self, sap: SAP, db_path: Path):
        self.sap, self.db_path = sap, db_path
        self._cache: dict[str, pd.DataFrame] = {}
        self.adsl = self.dataset("ADSL")
        self.alpha = 1 - sap.ci_level
        self.arms, self.ref = sap.treatments.arms, sap.treatments.reference
        self.raw_p: dict[tuple[str, str], float] = {}

    def dataset(self, name: str) -> pd.DataFrame:
        """Cached read of an ADaM dataset."""
        if name not in self._cache:
            self._cache[name] = read_dataset(self.db_path, name)
        return self._cache[name].copy()

    def pop_subjects(self, pop: str) -> pd.DataFrame:
        """ADSL rows for subjects in the named population."""
        flag = self.sap.populations[pop].flag
        return self.adsl[self.adsl[flag] == "Y"]

    def trt_var(self, a: Analysis) -> str:
        """Treatment variable: actual for safety, planned otherwise (overridable per analysis)."""
        return a.treatment_var or ("TRT01A" if a.type in SAFETY_TYPES else self.sap.treatments.variable)

    def comp(self, arm: str) -> str:
        """Comparison label used as the QC key."""
        return f"{arm} vs {self.ref}"


Row = tuple[str, str, str, str, float]


def _rows(aid: str, group: str, parameter: str, stats: dict, keys: list[str]) -> list[Row]:
    return [(aid, group, parameter, k, float(stats[k]) if stats[k] is not None else np.nan) for k in keys]


def _analysis_records(ctx: Context, a: Analysis) -> pd.DataFrame:
    subj = ctx.pop_subjects(a.population)["USUBJID"]
    d = ctx.dataset(a.dataset)
    d = d[d["USUBJID"].isin(subj)]
    if a.paramcd:
        d = d[d["PARAMCD"] == a.paramcd]
    return d


def run_mmrm(ctx: Context, a: Analysis) -> list[Row]:
    """Primary-style MMRM at all visits; registers target-visit p-values for multiplicity."""
    d = _analysis_records(ctx, a)
    d = d[d["ANL01FL"] == "Y"]
    trt = ctx.trt_var(a)
    fit = fit_mmrm(d, "USUBJID", a.visit_var, a.visits, a.response, trt, ctx.arms, ctx.ref, a.baseline,
                   a.categorical_covariates, ctx.alpha)
    rows: list[Row] = []
    for arm in ctx.arms:
        rows.append((a.id, arm, "N_SUBJECTS", "n", float(fit["n_by_arm"].get(arm, 0))))
    for (arm, v), s in fit["lsmeans"].items():
        rows += _rows(a.id, f"{arm} @ {v}", "LSMEAN", s, ["estimate", "se", "lcl", "ucl"])
    for (arm, v), s in fit["diffs"].items():
        rows += _rows(a.id, f"{ctx.comp(arm)} @ {v}", "LSMEAN_DIFF", s, ["estimate", "se", "lcl", "ucl", "pvalue"])
        if v == a.target_visit:
            ctx.raw_p[(a.id, ctx.comp(arm))] = s["pvalue"]
    return rows


def run_ancova(ctx: Context, a: Analysis) -> list[Row]:
    """ANCOVA at the target visit on observed cases."""
    d = _analysis_records(ctx, a)
    d = d[(d["ANL01FL"] == "Y") & (d[a.visit_var] == a.target_visit)]
    fit = fit_ancova(d, a.response, ctx.trt_var(a), ctx.arms, ctx.ref, a.continuous_covariates,
                     a.categorical_covariates, ctx.alpha)
    rows: list[Row] = []
    for arm in ctx.arms:
        rows.append((a.id, arm, "N", "n", float(fit["n_by_arm"].get(arm, 0))))
        rows += _rows(a.id, arm, "LSMEAN", fit["lsmeans"][arm], ["estimate", "se", "lcl", "ucl"])
    for arm, s in fit["diffs"].items():
        rows += _rows(a.id, ctx.comp(arm), "LSMEAN_DIFF", s, ["estimate", "se", "lcl", "ucl", "pvalue"])
        ctx.raw_p[(a.id, ctx.comp(arm))] = s["pvalue"]
    return rows


def run_logistic(ctx: Context, a: Analysis) -> list[Row]:
    """Responder analysis with the SAP missing-data strategy (e.g., non-responder imputation)."""
    trt = ctx.trt_var(a)
    pop = ctx.pop_subjects(a.population)[["USUBJID", trt, *[c for c in a.categorical_covariates]]]
    recs = _analysis_records(ctx, a)
    base = recs.loc[recs["ABLFL"] == "Y", ["USUBJID", "AVAL"]].rename(columns={"AVAL": "BASE"})
    tgt = recs.loc[(recs["ANL01FL"] == "Y") & (recs[a.visit_var] == a.target_visit), ["USUBJID", a.responder_flag]]
    d = pop.merge(base, on="USUBJID", how="inner").merge(tgt, on="USUBJID", how="left")
    if a.missing_strategy == "non_responder":
        d["RESP"] = (d[a.responder_flag] == "Y").astype(int)
    else:
        d = d[d[a.responder_flag].isin(["Y", "N"])]
        d["RESP"] = (d[a.responder_flag] == "Y").astype(int)
    fit = fit_logistic(d, "RESP", trt, ctx.arms, ctx.ref, a.continuous_covariates, a.categorical_covariates,
                       ctx.alpha)
    rows: list[Row] = []
    for arm in ctx.arms:
        rows += _rows(a.id, arm, "RESPONDERS", fit["rates"][arm], ["n", "N", "pct"])
    for arm, s in fit["odds_ratios"].items():
        rows += _rows(a.id, ctx.comp(arm), "ODDS_RATIO", s, ["estimate", "lcl", "ucl", "pvalue"])
        ctx.raw_p[(a.id, ctx.comp(arm))] = s["pvalue"]
    return rows


def run_cox_km(ctx: Context, a: Analysis) -> list[Row]:
    """Stratified Cox PH, KM medians and stratified log-rank."""
    d = _analysis_records(ctx, a)
    fit = fit_cox_km(d, "AVAL", "CNSR", ctx.trt_var(a), ctx.arms, ctx.ref, a.strata, ctx.alpha)
    rows: list[Row] = []
    for arm in ctx.arms:
        rows += [(a.id, arm, "EVENTS", "n", float(fit["events"][arm]["n_events"])),
                 (a.id, arm, "EVENTS", "N", float(fit["events"][arm]["N"]))]
        rows += _rows(a.id, arm, "KM_MEDIAN", fit["km"][arm], ["median", "lcl", "ucl"])
    for arm, s in fit["hazard_ratios"].items():
        rows += _rows(a.id, ctx.comp(arm), "HAZARD_RATIO", s, ["estimate", "lcl", "ucl", "pvalue"])
        rows += _rows(a.id, ctx.comp(arm), "LOGRANK", fit["logrank"][arm], ["chisq", "pvalue"])
        ctx.raw_p[(a.id, ctx.comp(arm))] = s["pvalue"]
    return rows


def run_ae_overview(ctx: Context, a: Analysis) -> list[Row]:
    """TEAE overview counts and percentages."""
    tab = ae_overview(ctx.dataset("ADAE"), ctx.pop_subjects(a.population), ctx.trt_var(a), ctx.arms)
    return [r for t in tab.itertuples() for r in ((a.id, t.arm, t.category, "n", float(t.n)),
                                                  (a.id, t.arm, t.category, "pct", float(t.pct)))]


def run_ae_soc_pt(ctx: Context, a: Analysis) -> list[Row]:
    """TEAE incidence by SOC and PT."""
    tab = ae_soc_pt(ctx.dataset("ADAE"), ctx.pop_subjects(a.population), ctx.trt_var(a), ctx.arms)
    out: list[Row] = []
    for t in tab.itertuples():
        term = t.soc if not t.pt else f"{t.soc} | {t.pt}"
        out += [(a.id, t.arm, term, "n", float(t.n)), (a.id, t.arm, term, "pct", float(t.pct))]
    return out


def run_demographics(ctx: Context, a: Analysis) -> list[Row]:
    """Continuous and categorical baseline summaries."""
    pop, trt = ctx.pop_subjects(a.population), ctx.trt_var(a)
    out: list[Row] = []
    for v in a.continuous:
        for t in summarise_continuous(pop, v, trt, ctx.arms).itertuples():
            out += [(a.id, t.arm, v, s, float(getattr(t, s))) for s in ("n", "mean", "sd", "median", "min", "max")]
    for v in a.categorical:
        for t in summarise_categorical(pop, v, trt, ctx.arms).itertuples():
            out += [(a.id, t.arm, f"{v}={t.level}", "n", float(t.n)),
                    (a.id, t.arm, f"{v}={t.level}", "pct", float(t.pct))]
    return out


HANDLERS: dict[str, Callable[[Context, Analysis], list[Row]]] = {
    "mmrm": run_mmrm, "ancova": run_ancova, "logistic": run_logistic, "cox_km": run_cox_km,
    "ae_overview": run_ae_overview, "ae_soc_pt": run_ae_soc_pt, "demographics": run_demographics,
}


def run_sap(sap_path: str | Path, db_path: str | Path, out_dir: str | Path,
            only: list[str] | None = None) -> pd.DataFrame:
    """Execute every analysis in the SAP and write results + provenance to ``out_dir``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log = get_logger("csp.sap", out_dir / "run_sap.log")
    sap = load_sap(str(sap_path))
    val = read_table(db_path, "validation_results")
    blocking = val[(val["severity"] == "ERROR") & (val["status"] != "PASS")]
    if len(blocking):
        raise RuntimeError(f"Reporting DB has blocking validation failures: {blocking['rule_id'].tolist()}")
    ctx = Context(sap, Path(db_path))
    log.info("SAP %s v%s | DB %s", sap.study.id, sap.study.sap_version, db_path)

    rows: list[Row] = []
    status = []
    for a in sap.analyses:
        if only and a.id not in only:
            continue
        try:
            new = HANDLERS[a.type](ctx, a)
            rows += new
            status.append(dict(analysis_id=a.id, type=a.type, status="OK", n_rows=len(new), message=""))
            log.info("%-7s %-12s OK (%d rows)", a.id, a.type, len(new))
        except Exception as exc:  # noqa: BLE001 - record and continue so one failure does not hide others
            status.append(dict(analysis_id=a.id, type=a.type, status="FAILED", n_rows=0, message=str(exc)))
            log.error("%-7s %-12s FAILED: %s", a.id, a.type, exc)

    fams = [f.model_dump() for f in sap.multiplicity.families]
    mult = pd.DataFrame(hierarchical_by_comparison(fams, ctx.raw_p, sap.alpha)) if fams else pd.DataFrame()
    for r in mult.to_dict("records"):
        rows.append((r["analysis_id"], r["comparison"], "MULTIPLICITY", "adj_pvalue", r["adj_p"]))
        rows.append((r["analysis_id"], r["comparison"], "MULTIPLICITY", "rejected", float(r["rejected"])))

    results = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    results.to_csv(out_dir / "results.csv", index=False, float_format="%.15g")
    pd.DataFrame(status).to_csv(out_dir / "analysis_status.csv", index=False)
    if not mult.empty:
        mult.to_csv(out_dir / "multiplicity.csv", index=False, float_format="%.15g")
    write_json(run_metadata(sap_file=str(sap_path), sap_sha256=file_sha256(sap_path),
                            sap_version=sap.study.sap_version, db_file=str(db_path), db_sha256=file_sha256(db_path),
                            implementation="python", analyses=status), out_dir / "run_metadata.json")
    log_event(db_path, "RUN_SAP", f"python; out={out_dir}; failed={sum(s['status'] != 'OK' for s in status)}")
    if any(s["status"] != "OK" for s in status):
        log.warning("One or more analyses failed - see analysis_status.csv")
    return results
