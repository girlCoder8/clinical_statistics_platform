"""Rule-based statistical method selection.

Given the characteristics of an endpoint and design, recommends a primary
method, supportive/sensitivity options, assumptions to verify, implementations
in R and Python, and estimand prompts (ICH E9(R1)). The knowledge base lives
in ``config/method_rules.yaml`` and is shared with the R implementation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from csp.utils import CONFIG_DIR, load_yaml

ENDPOINT_TYPES = {"continuous", "binary", "time_to_event", "count", "ordinal"}
DESIGNS = {"parallel", "crossover", "single_arm", "cluster"}


@dataclass
class EndpointSpec:
    """Characteristics that drive method choice."""

    endpoint_type: str
    design: str = "parallel"
    repeated_measures: bool = False
    normal: bool = True
    small_sample: bool = False
    stratified: bool = False
    rare_events: bool = False
    proportional_hazards: bool = True
    overdispersed: bool = False
    noninferiority: bool = False

    def __post_init__(self) -> None:
        if self.endpoint_type not in ENDPOINT_TYPES:
            raise ValueError(f"endpoint_type must be one of {sorted(ENDPOINT_TYPES)}")
        if self.design not in DESIGNS:
            raise ValueError(f"design must be one of {sorted(DESIGNS)}")


@dataclass
class Recommendation:
    """Output of the selector."""

    rule_id: str
    method: str
    estimate: str
    r_implementation: str
    python_implementation: str
    assumptions: list[str]
    sensitivity: list[str]
    alternatives: list[dict] = field(default_factory=list)
    modifiers: dict[str, list[str]] = field(default_factory=dict)
    references: list[str] = field(default_factory=list)
    estimand_prompts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Plain-dict representation (JSON-serialisable)."""
        return asdict(self)

    def to_markdown(self) -> str:
        """Human-readable recommendation for inclusion in a data analysis plan."""
        lines = [f"### Recommended method ({self.rule_id})", "", f"**{self.method}**", "",
                 f"- Estimate: {self.estimate}", f"- R: `{self.r_implementation}`",
                 f"- Python: `{self.python_implementation}`", "", "**Assumptions to verify**"]
        lines += [f"- {a}" for a in self.assumptions]
        lines += ["", "**Sensitivity / supportive analyses**"] + [f"- {s}" for s in self.sensitivity]
        if self.alternatives:
            lines += ["", "**Other applicable methods**"] + [f"- {x['method']} ({x['rule_id']})" for x in self.alternatives]
        for name, advice in self.modifiers.items():
            lines += ["", f"**Design consideration: {name.replace('_', ' ')}**"] + [f"- {a}" for a in advice]
        lines += ["", "**Estimand definition (ICH E9(R1))**"] + [f"- {q}" for q in self.estimand_prompts]
        lines += ["", "**References**"] + [f"- {r}" for r in self.references]
        return "\n".join(lines)


def _matches(when: dict, spec: EndpointSpec) -> bool:
    return all(getattr(spec, k) == v for k, v in when.items())


def select_method(spec: EndpointSpec, rules_path: str | Path | None = None) -> Recommendation:
    """Return the highest-priority matching method plus alternatives and modifiers."""
    kb = load_yaml(rules_path or CONFIG_DIR / "method_rules.yaml")
    matched = sorted((r for r in kb["rules"] if _matches(r["when"], spec)), key=lambda r: r["priority"])
    if not matched:
        raise LookupError(f"No method rule matches {spec}; extend config/method_rules.yaml")
    top = matched[0]
    mods = {}
    for flag in ("noninferiority", "small_sample"):
        if getattr(spec, flag):
            mods[flag] = kb["modifiers"][flag]["advice"]
    if spec.design == "cluster":
        mods["cluster"] = kb["modifiers"]["cluster"]["advice"]
    refs = list(top.get("references", [])) + [r for m in mods for r in kb["modifiers"][m].get("references", [])]
    return Recommendation(
        rule_id=top["id"], method=top["method"], estimate=top["estimate"],
        r_implementation=top["r_implementation"], python_implementation=top["python_implementation"],
        assumptions=top.get("assumptions", []), sensitivity=top.get("sensitivity", []),
        alternatives=[{"rule_id": r["id"], "method": r["method"]} for r in matched[1:]],
        modifiers=mods, references=refs, estimand_prompts=kb.get("estimand_prompts", []),
    )
