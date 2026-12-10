"""CLI smoke tests (each command on a temporary study) and diagnostics."""

import json

import pytest

from csp.cli import main
from csp.db.reporting_db import read_dataset
from csp.methods.diagnostics import ancova_diagnostics

from .conftest import SAP_PATH

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    ws = tmp_path_factory.mktemp("cli")
    db = ws / "study.sqlite"
    assert main(["build-db", "--db", str(db), "--n", "180", "--seed", "11"]) == 0
    assert main(["run-sap", "--sap", str(SAP_PATH), "--db", str(db), "--out", str(ws / "py")]) == 0
    return ws, db


def test_select_method_json(capsys):
    assert main(["select-method", "--endpoint-type", "time_to_event", "--stratified", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["rule_id"] == "TTE-COX"


def test_qc_compare_self(workspace):
    ws, _ = workspace
    res = ws / "py" / "results.csv"
    rc = main(["qc-compare", "--sap", str(SAP_PATH), "--primary", str(res), "--qc", str(res),
               "--report", str(ws / "qc" / "report.md")])
    assert rc == 0 and "PASS" in (ws / "qc" / "report.md").read_text()


def test_review_clinical_tlf(workspace):
    ws, db = workspace
    res = str(ws / "py" / "results.csv")
    assert main(["review", "--sap", str(SAP_PATH), "--results", res, "--db", str(db),
                 "--report", str(ws / "review.md"), "--qc-verdict", "PASS"]) == 0
    assert "Reviewer checklist" in (ws / "review.md").read_text()
    main(["clinical-check", "--sap", str(SAP_PATH), "--db", str(db), "--results", res,
          "--report", str(ws / "clin.md")])
    assert "Competitive" in (ws / "clin.md").read_text() or "competitive" in (ws / "clin.md").read_text()
    assert main(["tlf", "--sap", str(SAP_PATH), "--results", res, "--out", str(ws / "tlf")]) == 0


def test_diagnostics(workspace, capsys):
    _, db = workspace
    assert main(["diagnostics", "--sap", str(SAP_PATH), "--db", str(db), "--analysis", "EFF-02"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert {"normality", "variance", "slopes", "verdict"} <= set(out)


def test_diagnostics_flags_nonparallel_slopes(workspace):
    _, db = workspace
    d = read_dataset(db, "ADLB").query("PARAMCD == 'HBA1C' and AVISIT == 'Week 24'").copy()
    d.loc[d["TRT01P"] == "DRUG-X 10 mg", "CHG"] += 2.0 * (d["BASE"] - 8.2)
    res = ancova_diagnostics(d, "CHG", "TRT01P", ["Placebo", "DRUG-X 5 mg", "DRUG-X 10 mg"], "Placebo", "BASE")
    assert res["slopes"]["pvalue"] < 0.05
