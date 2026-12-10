"""End-to-end: reporting DB -> SAP run -> TLF; optional Python-vs-R parity."""

import shutil
import sqlite3
import subprocess

import pandas as pd
import pytest

from csp.db.reporting_db import verify_integrity
from csp.qc.compare import compare_results, qc_passed
from csp.sap.runner import run_sap
from csp.tlf.tables import render_tlfs
from csp.utils import REPO_ROOT

from .conftest import SAP_PATH

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def py_results(db, tmp_path_factory):
    out = tmp_path_factory.mktemp("py")
    run_sap(SAP_PATH, db, out)
    return out, pd.read_csv(out / "results.csv")


def test_every_analysis_runs(py_results, sap):
    out, res = py_results
    status = pd.read_csv(out / "analysis_status.csv")
    assert (status["status"] == "OK").all()
    assert set(res["analysis_id"]) == {a.id for a in sap.analyses}
    assert (out / "run_metadata.json").exists()


def test_integrity_and_tamper_detection(db, tmp_path):
    assert (verify_integrity(db)["status"] == "OK").all()
    copy = tmp_path / "tampered.sqlite"
    shutil.copy(db, copy)
    with sqlite3.connect(copy) as con:
        con.execute("UPDATE adam_adlb SET AVAL = AVAL + 0.1 WHERE rowid = 1")
    integ = verify_integrity(copy)
    assert integ.loc[integ["dataset"] == "ADLB", "status"].item() == "MODIFIED"


def test_tlfs_render(py_results, sap, tmp_path):
    _, res = py_results
    html = render_tlfs(res, sap, tmp_path)
    text = html.read_text()
    assert "Table 14.2.1" in text and "Table 14.3.2" in text
    assert len(list(tmp_path.glob("*.csv"))) == len(sap.analyses)


@pytest.mark.r
@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript not available")
def test_python_r_parity(db, py_results, sap, tmp_path):
    script = REPO_ROOT / "R" / "cspR" / "inst" / "scripts" / "run_sap.R"
    proc = subprocess.run(["Rscript", str(script), "--sap", str(SAP_PATH), "--db", str(db), "--out", str(tmp_path)],
                          capture_output=True, text=True, cwd=REPO_ROOT)
    assert proc.returncode == 0, proc.stderr
    cmp = compare_results(py_results[1], pd.read_csv(tmp_path / "results.csv"), sap)
    assert qc_passed(cmp), cmp[cmp["status"] != "MATCH"].head().to_string()
