"""Shared fixtures: a small synthetic study built once per session."""

from __future__ import annotations

from pathlib import Path

import pytest

from csp.adam.derive import derive_all
from csp.data.synthetic import SynthConfig, generate_sdtm
from csp.db.reporting_db import build_reporting_db
from csp.db.validation import validate
from csp.sap.schema import load_sap
from csp.utils import CONFIG_DIR

SAP_PATH = CONFIG_DIR / "sap" / "STUDY-001.yaml"


@pytest.fixture(scope="session")
def sdtm():
    return generate_sdtm(SynthConfig(n_subjects=240, seed=123))


@pytest.fixture(scope="session")
def adam(sdtm):
    return derive_all(sdtm)


@pytest.fixture(scope="session")
def sap():
    return load_sap(str(SAP_PATH))


@pytest.fixture(scope="session")
def db(tmp_path_factory, sdtm, adam) -> Path:
    path = tmp_path_factory.mktemp("db") / "study.sqlite"
    build_reporting_db(path, sdtm, adam, validate(adam), study_id="STUDY-001")
    return path
