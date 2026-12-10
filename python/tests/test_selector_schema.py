"""Method selector rules and SAP schema validation."""

import copy

import pytest
from pydantic import ValidationError

from csp.methods.selector import EndpointSpec, select_method
from csp.sap.schema import SAP
from csp.utils import load_yaml

from .conftest import SAP_PATH


@pytest.mark.parametrize("spec,expected", [
    (dict(endpoint_type="continuous", repeated_measures=True), "CONT-MMRM"),
    (dict(endpoint_type="continuous"), "CONT-ANCOVA"),
    (dict(endpoint_type="continuous", normal=False), "CONT-NONPARAM"),
    (dict(endpoint_type="continuous", design="crossover"), "CONT-CROSSOVER"),
    (dict(endpoint_type="binary", stratified=True), "BIN-CMH"),
    (dict(endpoint_type="binary", rare_events=True, stratified=True), "BIN-EXACT"),
    (dict(endpoint_type="binary"), "BIN-LOGISTIC"),
    (dict(endpoint_type="binary", design="single_arm"), "SINGLE-ARM-BIN"),
    (dict(endpoint_type="time_to_event"), "TTE-COX"),
    (dict(endpoint_type="time_to_event", proportional_hazards=False), "TTE-NONPH"),
    (dict(endpoint_type="count", overdispersed=True), "COUNT-NB"),
    (dict(endpoint_type="ordinal"), "ORD-PO"),
])
def test_selector_rules(spec, expected):
    assert select_method(EndpointSpec(**spec)).rule_id == expected


def test_noninferiority_modifier_and_markdown():
    rec = select_method(EndpointSpec(endpoint_type="binary", noninferiority=True))
    assert "noninferiority" in rec.modifiers
    md = rec.to_markdown()
    assert "Estimand definition" in md and "NI margin" in md


def test_invalid_endpoint_rejected():
    with pytest.raises(ValueError):
        EndpointSpec(endpoint_type="banana")


def test_sap_loads(sap):
    assert sap.study.id == "STUDY-001"
    assert sap.tolerance_for("EFF-01").abs == pytest.approx(1e-3)
    assert sap.tolerance_for("SAF-01").abs == pytest.approx(1e-6)


def _raw():
    return load_yaml(SAP_PATH)


def test_sap_rejects_bad_target_visit():
    raw = copy.deepcopy(_raw())
    raw["analyses"][0]["target_visit"] = "Week 99"
    with pytest.raises(ValidationError, match="target_visit"):
        SAP.model_validate(raw)


def test_sap_rejects_unknown_population():
    raw = copy.deepcopy(_raw())
    raw["analyses"][0]["population"] = "XYZ"
    with pytest.raises(ValidationError, match="population"):
        SAP.model_validate(raw)


def test_sap_rejects_missing_required_field():
    raw = copy.deepcopy(_raw())
    del raw["analyses"][0]["baseline"]
    with pytest.raises(ValidationError, match="requires"):
        SAP.model_validate(raw)
