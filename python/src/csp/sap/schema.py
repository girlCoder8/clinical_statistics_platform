"""Pydantic schema for the machine-readable SAP.

Validating the SAP up front catches specification errors (unknown analysis
type, undefined population, target visit not in visit list, multiplicity
family referencing a missing analysis) before any program runs.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AnalysisType = Literal["mmrm", "ancova", "logistic", "cox_km", "ae_overview", "ae_soc_pt", "demographics"]

REQUIRED_FIELDS: dict[str, list[str]] = {
    "mmrm": ["paramcd", "response", "baseline", "visit_var", "visits", "target_visit"],
    "ancova": ["paramcd", "response", "visit_var", "target_visit"],
    "logistic": ["paramcd", "visit_var", "target_visit", "responder_flag"],
    "cox_km": ["paramcd"],
    "ae_overview": [],
    "ae_soc_pt": [],
    "demographics": [],
}


class Study(BaseModel):
    id: str
    title: str
    phase: str
    therapeutic_area: str
    mechanism_class: str | None = None
    sap_version: str
    sap_date: str


class Treatments(BaseModel):
    variable: str = "TRT01P"
    reference: str
    arms: list[str]

    @model_validator(mode="after")
    def _ref_in_arms(self) -> Treatments:
        if self.reference not in self.arms:
            raise ValueError(f"reference arm '{self.reference}' not in arms {self.arms}")
        return self


class Population(BaseModel):
    flag: str
    label: str


class Family(BaseModel):
    name: str
    method: Literal["hochberg", "holm", "bonferroni", "none"]
    analyses: list[str]


class Multiplicity(BaseModel):
    families: list[Family] = Field(default_factory=list)


class Analysis(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    title: str
    role: Literal["primary", "key_secondary", "secondary", "sensitivity", "supportive", "safety", "descriptive"]
    type: AnalysisType
    dataset: str
    population: str
    paramcd: str | None = None
    response: str | None = None
    baseline: str | None = None
    visit_var: str | None = None
    visits: list[str] | None = None
    target_visit: str | None = None
    responder_flag: str | None = None
    missing_strategy: Literal["non_responder", "complete_case"] = "complete_case"
    continuous_covariates: list[str] = Field(default_factory=list)
    categorical_covariates: list[str] = Field(default_factory=list)
    strata: list[str] = Field(default_factory=list)
    covariance: Literal["unstructured"] = "unstructured"
    df_method: Literal["residual"] = "residual"
    continuous: list[str] = Field(default_factory=list)
    categorical: list[str] = Field(default_factory=list)
    treatment_var: str | None = None
    estimand: dict | None = None

    @model_validator(mode="after")
    def _type_specific(self) -> Analysis:
        missing = [f for f in REQUIRED_FIELDS[self.type] if getattr(self, f) in (None, [], "")]
        if missing:
            raise ValueError(f"{self.id}: analysis type '{self.type}' requires {missing}")
        if self.visits and self.target_visit and self.target_visit not in self.visits:
            raise ValueError(f"{self.id}: target_visit '{self.target_visit}' not in visits")
        return self


class Tolerance(BaseModel):
    abs: float
    rel: float


class QCConfig(BaseModel):
    default_tolerance: Tolerance = Tolerance(abs=1e-6, rel=1e-6)
    overrides: dict[str, Tolerance] = Field(default_factory=dict)


class SAP(BaseModel):
    study: Study
    treatments: Treatments
    populations: dict[str, Population]
    alpha: float = Field(0.05, gt=0, lt=1)
    ci_level: float = Field(0.95, gt=0, lt=1)
    multiplicity: Multiplicity = Multiplicity()
    analyses: list[Analysis]
    qc: QCConfig = QCConfig()
    reporting: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _cross_refs(self) -> SAP:
        ids = [a.id for a in self.analyses]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate analysis ids in SAP")
        for a in self.analyses:
            if a.population not in self.populations:
                raise ValueError(f"{a.id}: population '{a.population}' not defined")
        for fam in self.multiplicity.families:
            for aid in fam.analyses:
                if aid not in ids:
                    raise ValueError(f"multiplicity family '{fam.name}' references unknown analysis {aid}")
        return self

    def analysis(self, analysis_id: str) -> Analysis:
        """Look up an analysis by id."""
        return next(a for a in self.analyses if a.id == analysis_id)

    def tolerance_for(self, analysis_id: str) -> Tolerance:
        """QC tolerance: analysis-id override, then type override, then default."""
        a = next((x for x in self.analyses if x.id == analysis_id), None)
        if a is not None:
            return self.qc.overrides.get(a.id) or self.qc.overrides.get(a.type) or self.qc.default_tolerance
        return self.qc.default_tolerance


def load_sap(path: str) -> SAP:
    """Load and validate a SAP YAML file."""
    from csp.utils import load_yaml

    return SAP.model_validate(load_yaml(path))
