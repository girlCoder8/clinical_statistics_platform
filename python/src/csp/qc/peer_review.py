"""Peer-review automation for statistical work products.

Automates the mechanical part of a statistical peer review so the human
reviewer can focus on statistical judgement:

1. Static code review of Python and R programs (reproducibility & GPP rules)
2. SAP traceability: every SAP analysis produced results, nothing unplanned
3. Data lineage: reporting-DB datasets unchanged since derivation
4. Double-programming outcome (from csp.qc.compare)
5. A reviewer checklist with sign-off block (see docs/peer_review_sop.md)
"""

from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from csp.sap.schema import SAP


@dataclass
class Finding:
    """One review finding."""

    rule_id: str
    severity: str  # MAJOR | MINOR | INFO
    file: str
    line: int
    message: str


ABS_PATH = re.compile(r"""["'](?:/Users/|/home/|[A-Za-z]:[\\/]|\\\\)""")

R_RULES = [
    ("R001", "MAJOR", re.compile(r"^\s*setwd\s*\("), "setwd() makes programs non-portable; use project-relative paths"),
    ("R002", "MAJOR", re.compile(r"rm\s*\(\s*list\s*=\s*ls\s*\(\s*\)\s*\)"),
     "rm(list = ls()) hides state issues; restart R instead"),
    ("R003", "MAJOR", ABS_PATH, "Hard-coded absolute path"),
    ("R005", "MINOR", re.compile(r"^\s{2,}(library|require)\s*\("),
     "library()/require() inside a function body; declare dependencies in DESCRIPTION"),
    ("R006", "MINOR", re.compile(r"(=|,)\s*[TF]\s*[,)]"), "Use TRUE/FALSE, not T/F (T and F can be reassigned)"),
    ("R007", "MAJOR", re.compile(r"^\s*attach\s*\("), "attach() creates ambiguous scoping"),
    ("R008", "INFO", re.compile(r"#\s*(TODO|FIXME|XXX)"), "Unresolved TODO/FIXME"),
]
PY_RULES = [
    ("PY001", "MAJOR", ABS_PATH, "Hard-coded absolute path"),
    ("PY003", "MAJOR", re.compile(r"^\s*except\s*:"), "Bare except swallows errors"),
    ("PY005", "INFO", re.compile(r"#\s*(TODO|FIXME|XXX)"), "Unresolved TODO/FIXME"),
    ("PY007", "MINOR", re.compile(r"^\s*from\s+\S+\s+import\s+\*"), "Wildcard import obscures provenance of names"),
]
RANDOM_R = re.compile(r"\b(sample|rnorm|runif|rbinom|rexp|rpois)\s*\(")
SEED_R = re.compile(r"set\.seed\s*\(")
RANDOM_PY = re.compile(r"np\.random\.(?!default_rng)\w+\(|\brandom\.(random|choice|shuffle|randint)\(")
SEED_PY = re.compile(r"default_rng\(\s*\w|np\.random\.seed\(|random\.seed\(")


def review_file(path: Path) -> list[Finding]:
    """Apply language-specific static rules to one file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    findings: list[Finding] = []
    is_r = path.suffix.lower() == ".r"
    rules = R_RULES if is_r else PY_RULES
    for i, line in enumerate(lines, start=1):
        for rid, sev, rx, msg in rules:
            if rx.search(line):
                findings.append(Finding(rid, sev, str(path), i, msg))
    if is_r and RANDOM_R.search(text) and not SEED_R.search(text):
        findings.append(Finding("R004", "MAJOR", str(path), 0, "Random number generation without set.seed()"))
    if not is_r:
        if RANDOM_PY.search(text) and not SEED_PY.search(text):
            findings.append(Finding("PY002", "MAJOR", str(path), 0, "Random number generation without a seed"))
        try:
            tree = ast.parse(text)
            # module-level functions and class methods only (nested helpers are implementation detail)
            top = [n for n in tree.body]
            top += [m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body]
            for node in top:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                    if ast.get_docstring(node) is None:
                        findings.append(Finding("PY006", "MINOR", str(path), node.lineno,
                                                f"Public function '{node.name}' has no docstring"))
        except SyntaxError as exc:
            findings.append(Finding("PY000", "MAJOR", str(path), exc.lineno or 0, f"Syntax error: {exc.msg}"))
    return findings


def review_code(paths: list[str | Path]) -> pd.DataFrame:
    """Review every .py / .R file under the given paths."""
    files: list[Path] = []
    for p in map(Path, paths):
        files += [p] if p.is_file() else [f for f in p.rglob("*") if f.suffix.lower() in (".py", ".r")]
    findings = [asdict(f) for file in sorted(files) for f in review_file(file)]
    out = pd.DataFrame(findings, columns=["rule_id", "severity", "file", "line", "message"])
    out["file"] = out["file"].map(_relative)
    return out


def _relative(path: str) -> str:
    from csp.utils import REPO_ROOT

    try:
        return str(Path(path).resolve().relative_to(REPO_ROOT))
    except ValueError:
        return path


def sap_traceability(sap: SAP, results: pd.DataFrame) -> pd.DataFrame:
    """Check that every planned analysis produced output and no unplanned output exists."""
    planned = {a.id for a in sap.analyses}
    produced = set(results["analysis_id"].unique())
    rows = [dict(analysis_id=a, status="OK" if a in produced else "MISSING_OUTPUT") for a in sorted(planned)]
    rows += [dict(analysis_id=a, status="UNPLANNED_OUTPUT") for a in sorted(produced - planned)]
    return pd.DataFrame(rows)


CHECKLIST = [
    "Statistical method is appropriate for the endpoint, design and estimand (see method selector output)",
    "Analysis population, visit windows and intercurrent-event handling match the SAP",
    "Model covariates and stratification factors match the randomisation scheme",
    "Multiplicity strategy implemented as pre-specified; adjusted p-values reproduced",
    "Model assumptions checked and documented (diagnostics output reviewed)",
    "Results are clinically plausible for the disease state (see clinical plausibility report)",
    "TLF titles, footnotes, populations and decimal precision follow the TLF shells",
    "Program headers, change history and log files reviewed; no warnings/errors in logs",
]


def write_review_report(path: str | Path, code: pd.DataFrame, trace: pd.DataFrame,
                        integrity: pd.DataFrame | None = None, qc_verdict: str | None = None,
                        work_product: str = "", author: str = "") -> Path:
    """Write the peer-review package as Markdown."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n_major = int((code["severity"] == "MAJOR").sum()) if len(code) else 0
    trace_ok = bool((trace["status"] == "OK").all())
    integ_ok = integrity is None or bool((integrity["status"] == "OK").all())
    auto = "PASS" if (n_major == 0 and trace_ok and integ_ok and qc_verdict in (None, "PASS")) else "ACTION REQUIRED"
    lines = ["# Statistical Peer Review Package", "",
             f"- Work product: **{work_product or 'n/a'}**", f"- Author: **{author or 'n/a'}**",
             f"- Automated pre-review verdict: **{auto}**", "",
             "## 1. Static code review", "",
             f"{len(code)} finding(s); {n_major} MAJOR.", ""]
    if len(code):
        lines += [code.sort_values(["severity", "file", "line"]).to_markdown(index=False), ""]
    lines += ["## 2. SAP traceability", "", trace.to_markdown(index=False), ""]
    if integrity is not None:
        lines += ["## 3. Data lineage (reporting DB integrity)", "",
                  integrity[["layer", "dataset", "status"]].to_markdown(index=False), ""]
    lines += ["## 4. Double programming", "", f"Verdict: **{qc_verdict or 'not run'}**", "",
              "## 5. Reviewer checklist", ""]
    lines += [f"- [ ] {c}" for c in CHECKLIST]
    lines += ["", "## 6. Reviewer comments", "", "| # | Location | Comment | Author response | Resolved |",
              "|---|---|---|---|---|", "| 1 | | | | |", "",
              "## 7. Decision", "", "- [ ] Approved  - [ ] Approved with comments  - [ ] Revise and resubmit", "",
              "| Role | Name | Signature | Date |", "|---|---|---|---|", "| Author | | | |", "| Reviewer | | | |"]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
