"""Command-line interface: ``csp <command> [options]``.

Commands map one-to-one to the computational statistician's workflow:

  build-db        SDTM -> ADaM -> validated reporting database
  select-method   recommend statistical methods for an endpoint
  diagnostics     assumption checks for a SAP analysis
  run-sap         execute the SAP (Python production)
  qc-compare      compare production vs QC (R) results
  review          assemble the peer-review package
  clinical-check  disease-state plausibility & competitive positioning
  tlf             render tables from QC'd results
  pipeline        all of the above, end to end (runs R QC if Rscript exists)
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

from csp.utils import CONFIG_DIR, REPO_ROOT, get_logger

log = get_logger("csp")
DEFAULT_SAP = CONFIG_DIR / "sap" / "STUDY-001.yaml"
DEFAULT_DB = REPO_ROOT / "data" / "reporting" / "STUDY-001.sqlite"
OUT = REPO_ROOT / "outputs"


def cmd_build_db(args: argparse.Namespace) -> int:
    """Generate (or load) SDTM, derive ADaM, validate, write reporting DB."""
    from csp.adam.derive import derive_all
    from csp.data.synthetic import SynthConfig, generate_sdtm
    from csp.db.reporting_db import build_reporting_db
    from csp.db.validation import blocking_failures, validate

    if args.sdtm_dir:
        sdtm = {p.stem.upper(): pd.read_csv(p, keep_default_na=False, na_values=[""])
                for p in Path(args.sdtm_dir).glob("*.csv")}
        log.info("Loaded %d SDTM domains from %s", len(sdtm), args.sdtm_dir)
    else:
        sdtm = generate_sdtm(SynthConfig(seed=args.seed, n_subjects=args.n))
        log.info("Generated synthetic SDTM (seed=%d, n=%d)", args.seed, args.n)
    adam = derive_all(sdtm)
    val = validate(adam)
    build_reporting_db(args.db, sdtm, adam, val, study_id=args.study)
    log.info("Reporting DB written: %s", args.db)
    print(val[["rule_id", "severity", "status", "n_failures"]].to_string(index=False))
    return 1 if len(blocking_failures(val)) else 0


def cmd_select_method(args: argparse.Namespace) -> int:
    """Print a method recommendation."""
    from csp.methods.selector import EndpointSpec, select_method

    spec = EndpointSpec(endpoint_type=args.endpoint_type, design=args.design,
                        repeated_measures=args.repeated_measures, normal=not args.non_normal,
                        small_sample=args.small_sample, stratified=args.stratified, rare_events=args.rare_events,
                        proportional_hazards=not args.non_ph, overdispersed=args.overdispersed,
                        noninferiority=args.noninferiority)
    rec = select_method(spec)
    print(json.dumps(rec.to_dict(), indent=2) if args.json else rec.to_markdown())
    return 0


def cmd_diagnostics(args: argparse.Namespace) -> int:
    """ANCOVA assumption diagnostics for an analysis defined in the SAP."""
    from csp.db.reporting_db import read_dataset
    from csp.methods.diagnostics import ancova_diagnostics
    from csp.sap.schema import load_sap

    sap = load_sap(str(args.sap))
    a = sap.analysis(args.analysis)
    adsl = read_dataset(args.db, "ADSL")
    subj = adsl.loc[adsl[sap.populations[a.population].flag] == "Y", "USUBJID"]
    d = read_dataset(args.db, a.dataset)
    d = d[d["USUBJID"].isin(subj) & (d["PARAMCD"] == a.paramcd) & (d[a.visit_var] == a.target_visit)]
    res = ancova_diagnostics(d, a.response, sap.treatments.variable, sap.treatments.arms, sap.treatments.reference,
                             "BASE", a.categorical_covariates)
    print(json.dumps(res, indent=2, default=float))
    return 0


def cmd_run_sap(args: argparse.Namespace) -> int:
    """Execute the SAP with the Python implementation."""
    from csp.sap.runner import run_sap

    run_sap(args.sap, args.db, args.out, only=args.only)
    status = pd.read_csv(Path(args.out) / "analysis_status.csv")
    print(status.to_string(index=False))
    return int((status["status"] != "OK").any())


def cmd_qc_compare(args: argparse.Namespace) -> int:
    """Double-programming comparison."""
    from csp.qc.compare import compare_results, qc_passed, summarise, write_report
    from csp.sap.schema import load_sap

    sap = load_sap(str(args.sap))
    cmp = compare_results(pd.read_csv(args.primary), pd.read_csv(args.qc), sap)
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    cmp.to_csv(Path(args.report).with_suffix(".csv"), index=False)
    write_report(cmp, args.report)
    print(summarise(cmp).to_string(index=False))
    print(f"QC verdict: {'PASS' if qc_passed(cmp) else 'FAIL'}  ->  {args.report}")
    return 0 if qc_passed(cmp) else 1


def cmd_review(args: argparse.Namespace) -> int:
    """Peer-review package."""
    from csp.db.reporting_db import verify_integrity
    from csp.qc.peer_review import review_code, sap_traceability, write_review_report
    from csp.sap.schema import load_sap

    sap = load_sap(str(args.sap))
    code = review_code(args.paths)
    trace = sap_traceability(sap, pd.read_csv(args.results))
    integ = verify_integrity(args.db) if args.db else None
    write_review_report(args.report, code, trace, integ, args.qc_verdict,
                        work_product=f"{sap.study.id} SAP v{sap.study.sap_version} analyses", author=args.author)
    print(f"{len(code)} code finding(s); traceability OK={bool((trace['status'] == 'OK').all())} -> {args.report}")
    return 0


def cmd_clinical_check(args: argparse.Namespace) -> int:
    """Disease-state plausibility report."""
    from csp.clinical.plausibility import check_data, check_results, check_safety, load_disease_state, write_report
    from csp.db.reporting_db import read_dataset
    from csp.sap.schema import load_sap

    sap = load_sap(str(args.sap))
    ds = load_disease_state(sap.study.therapeutic_area)
    adam = {n: read_dataset(args.db, n) for n in ("ADSL", "ADLB")}
    res = pd.read_csv(args.results)
    findings = pd.concat([check_data(adam, ds), check_results(res, sap, ds), check_safety(res, sap, ds)],
                         ignore_index=True)
    write_report(findings, args.report, ds, sap)
    findings.to_csv(Path(args.report).with_suffix(".csv"), index=False)
    print(findings["severity"].value_counts().to_string())
    return 1 if (findings["severity"] == "CRITICAL").any() else 0


def cmd_tlf(args: argparse.Namespace) -> int:
    """Render TLFs."""
    from csp.sap.schema import load_sap
    from csp.tlf.tables import render_tlfs

    out = render_tlfs(pd.read_csv(args.results), load_sap(str(args.sap)), args.out, source=str(args.results))
    print(f"TLFs -> {out}")
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    """End-to-end: DB -> Python SAP -> R QC -> compare -> review -> plausibility -> TLF."""
    ns = argparse.Namespace
    rc = cmd_build_db(ns(db=args.db, sdtm_dir=None, seed=args.seed, n=args.n, study="STUDY-001"))
    if rc:
        return rc
    py_out, r_out = OUT / "python", OUT / "r"
    rc |= cmd_run_sap(ns(sap=args.sap, db=args.db, out=py_out, only=None))
    qc_verdict = None
    if shutil.which("Rscript") and not args.skip_r:
        script = REPO_ROOT / "R" / "cspR" / "inst" / "scripts" / "run_sap.R"
        proc = subprocess.run(["Rscript", str(script), "--sap", str(args.sap), "--db", str(args.db),
                               "--out", str(r_out)], cwd=REPO_ROOT)
        if proc.returncode == 0:
            qc_rc = cmd_qc_compare(ns(sap=args.sap, primary=py_out / "results.csv", qc=r_out / "results.csv",
                                      report=OUT / "qc" / "double_programming_report.md"))
            qc_verdict = "PASS" if qc_rc == 0 else "FAIL"
            rc |= qc_rc
        else:
            log.error("R QC run failed (exit %d)", proc.returncode)
            rc |= 1
    else:
        log.warning("Rscript not found or --skip-r: independent QC not run")
    cmd_review(ns(sap=args.sap, paths=[REPO_ROOT / "python" / "src", REPO_ROOT / "R" / "cspR" / "R"],
                  results=py_out / "results.csv", db=args.db, qc_verdict=qc_verdict,
                  report=OUT / "review" / "peer_review_package.md", author=""))
    rc |= cmd_clinical_check(ns(sap=args.sap, db=args.db, results=py_out / "results.csv",
                                report=OUT / "clinical" / "plausibility_report.md"))
    cmd_tlf(ns(sap=args.sap, results=py_out / "results.csv", out=OUT / "tlf"))
    return rc


def build_parser() -> argparse.ArgumentParser:
    """Argument parser for all sub-commands."""
    p = argparse.ArgumentParser(prog="csp", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    b = sub.add_parser("build-db", help="SDTM -> ADaM -> validated reporting DB")
    b.add_argument("--db", type=Path, default=DEFAULT_DB)
    b.add_argument("--sdtm-dir", type=Path, help="Folder of SDTM CSVs (default: generate synthetic)")
    b.add_argument("--seed", type=int, default=20261210)
    b.add_argument("--n", type=int, default=360)
    b.add_argument("--study", default="STUDY-001")
    b.set_defaults(func=cmd_build_db)

    m = sub.add_parser("select-method", help="Recommend statistical methods")
    m.add_argument("--endpoint-type", required=True,
                   choices=["continuous", "binary", "time_to_event", "count", "ordinal"])
    m.add_argument("--design", default="parallel", choices=["parallel", "crossover", "single_arm", "cluster"])
    for flag in ("repeated-measures", "non-normal", "small-sample", "stratified", "rare-events", "non-ph",
                 "overdispersed", "noninferiority", "json"):
        m.add_argument(f"--{flag}", action="store_true")
    m.set_defaults(func=cmd_select_method)

    dg = sub.add_parser("diagnostics", help="ANCOVA assumption checks for a SAP analysis")
    dg.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    dg.add_argument("--db", type=Path, default=DEFAULT_DB)
    dg.add_argument("--analysis", default="EFF-02")
    dg.set_defaults(func=cmd_diagnostics)

    r = sub.add_parser("run-sap", help="Execute SAP (Python production)")
    r.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    r.add_argument("--db", type=Path, default=DEFAULT_DB)
    r.add_argument("--out", type=Path, default=OUT / "python")
    r.add_argument("--only", nargs="*")
    r.set_defaults(func=cmd_run_sap)

    q = sub.add_parser("qc-compare", help="Compare production vs QC results")
    q.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    q.add_argument("--primary", type=Path, default=OUT / "python" / "results.csv")
    q.add_argument("--qc", type=Path, default=OUT / "r" / "results.csv")
    q.add_argument("--report", type=Path, default=OUT / "qc" / "double_programming_report.md")
    q.set_defaults(func=cmd_qc_compare)

    rv = sub.add_parser("review", help="Assemble peer-review package")
    rv.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    rv.add_argument("--paths", nargs="+", default=[REPO_ROOT / "python" / "src", REPO_ROOT / "R" / "cspR" / "R"])
    rv.add_argument("--results", type=Path, default=OUT / "python" / "results.csv")
    rv.add_argument("--db", type=Path, default=DEFAULT_DB)
    rv.add_argument("--qc-verdict", choices=["PASS", "FAIL"])
    rv.add_argument("--author", default="")
    rv.add_argument("--report", type=Path, default=OUT / "review" / "peer_review_package.md")
    rv.set_defaults(func=cmd_review)

    c = sub.add_parser("clinical-check", help="Disease-state plausibility checks")
    c.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    c.add_argument("--db", type=Path, default=DEFAULT_DB)
    c.add_argument("--results", type=Path, default=OUT / "python" / "results.csv")
    c.add_argument("--report", type=Path, default=OUT / "clinical" / "plausibility_report.md")
    c.set_defaults(func=cmd_clinical_check)

    t = sub.add_parser("tlf", help="Render tables from results")
    t.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    t.add_argument("--results", type=Path, default=OUT / "python" / "results.csv")
    t.add_argument("--out", type=Path, default=OUT / "tlf")
    t.set_defaults(func=cmd_tlf)

    pl = sub.add_parser("pipeline", help="Run everything end to end")
    pl.add_argument("--sap", type=Path, default=DEFAULT_SAP)
    pl.add_argument("--db", type=Path, default=DEFAULT_DB)
    pl.add_argument("--seed", type=int, default=20261210)
    pl.add_argument("--n", type=int, default=360)
    pl.add_argument("--skip-r", action="store_true")
    pl.set_defaults(func=cmd_pipeline)
    return p


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
