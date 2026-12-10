"""Clinical Statistics Platform (csp).

Python production implementation for clinical-trial statistical analysis:
method selection, reporting-database build (SDTM -> ADaM), SAP execution,
double-programming QC, peer-review automation, and disease-state plausibility
checks. An independent R implementation lives in ``R/cspR``.
"""

__version__ = "1.0.0"

RESULT_COLUMNS = ["analysis_id", "group", "parameter", "statistic", "value"]
"""Long-format result schema shared with the R implementation (QC key = first four)."""
