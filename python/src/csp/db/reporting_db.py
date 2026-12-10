"""Reporting database: a single SQLite file holding SDTM, ADaM, metadata,
validation results and an audit trail. Both the Python production programs
and the R QC programs read analysis datasets from here, guaranteeing that
double programming starts from identical inputs.

Tables
------
sdtm_<domain>, adam_<dataset>   data
meta_datasets                   one row per dataset: rows, cols, sha256, derived_utc
meta_variables                  ADaM variable labels / types (define.xml-lite)
validation_results              output of csp.db.validation
audit_log                       append-only event log
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from csp.adam.derive import ADAM_SPEC
from csp.utils import dataframe_sha256

DATE_COLS = {"TRTSDT", "TRTEDT", "ADT", "STARTDT", "ASTDT"}


@contextmanager
def connect(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Connection that commits on success and is always closed."""
    con = sqlite3.connect(db_path)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _serialise(df: pd.DataFrame) -> pd.DataFrame:
    """Store dates as ISO-8601 text so R and Python read them identically."""
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
    return out


def build_reporting_db(db_path: str | Path, sdtm: dict[str, pd.DataFrame], adam: dict[str, pd.DataFrame],
                       validation: pd.DataFrame | None = None, study_id: str = "", user: str = "csp") -> Path:
    """(Re)create the reporting database from scratch."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    meta_ds = []
    with connect(db_path) as con:
        for layer, dsets in (("sdtm", sdtm), ("adam", adam)):
            for name, df in dsets.items():
                table = f"{layer}_{name.lower()}"
                _serialise(df).to_sql(table, con, index=False)
                stored = pd.read_sql(f"SELECT * FROM {table}", con)  # noqa: S608 - hash what is stored
                meta_ds.append(dict(layer=layer, dataset=name, n_rows=len(df), n_cols=df.shape[1],
                                    sha256=dataframe_sha256(stored), derived_utc=_now(), study_id=study_id))
        pd.DataFrame(meta_ds).to_sql("meta_datasets", con, index=False)
        pd.DataFrame([dict(dataset=ds, variable=v, label=lbl, type=t, order=i + 1)
                      for ds, spec in ADAM_SPEC.items() for i, (v, lbl, t) in enumerate(spec)]
                     ).to_sql("meta_variables", con, index=False)
        if validation is not None:
            validation.assign(run_utc=_now()).to_sql("validation_results", con, index=False)
        con.execute("CREATE TABLE audit_log (event_utc TEXT, user TEXT, action TEXT, detail TEXT)")
        con.execute("INSERT INTO audit_log VALUES (?,?,?,?)",
                    (_now(), user, "BUILD", f"study={study_id}; datasets={len(meta_ds)}"))
    return db_path


def read_dataset(db_path: str | Path, name: str, layer: str = "adam") -> pd.DataFrame:
    """Read a dataset, restoring date columns."""
    with connect(db_path) as con:
        df = pd.read_sql(f"SELECT * FROM {layer}_{name.lower()}", con)  # noqa: S608 - internal names
    for c in DATE_COLS.intersection(df.columns):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def read_table(db_path: str | Path, table: str) -> pd.DataFrame:
    """Read any table (metadata, validation, audit)."""
    with connect(db_path) as con:
        return pd.read_sql(f"SELECT * FROM {table}", con)  # noqa: S608


def log_event(db_path: str | Path, action: str, detail: str, user: str = "csp") -> None:
    """Append an audit-trail event."""
    with connect(db_path) as con:
        con.execute("INSERT INTO audit_log VALUES (?,?,?,?)", (_now(), user, action, detail))


def verify_integrity(db_path: str | Path) -> pd.DataFrame:
    """Recompute dataset hashes and compare with those recorded at build time.

    Detects any modification of reporting data after derivation (lineage check
    used by the peer-review module).
    """
    meta = read_table(db_path, "meta_datasets")
    rows = []
    with connect(db_path) as con:
        for r in meta.itertuples():
            df = pd.read_sql(f"SELECT * FROM {r.layer}_{r.dataset.lower()}", con)  # noqa: S608
            current = dataframe_sha256(df)
            rows.append(dict(layer=r.layer, dataset=r.dataset, recorded=r.sha256, current=current,
                             status="OK" if current == r.sha256 else "MODIFIED"))
    return pd.DataFrame(rows)
