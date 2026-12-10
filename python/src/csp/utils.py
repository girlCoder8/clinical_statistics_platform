"""Shared utilities: config loading, hashing, logging, run metadata."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

REPO_ROOT = Path(os.environ.get("CSP_REPO_ROOT", Path(__file__).resolve().parents[3]))
CONFIG_DIR = REPO_ROOT / "config"


def load_yaml(path: str | Path) -> dict[str, Any]:
    """Load a YAML file into a dict."""
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def get_logger(name: str = "csp", log_file: str | Path | None = None) -> logging.Logger:
    """Return a configured logger writing to stderr and optionally to a file."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    if log_file is not None:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, mode="w", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s"))
        logger.addHandler(fh)
    return logger


def dataframe_sha256(df: pd.DataFrame) -> str:
    """Deterministic content hash of a DataFrame (column order + values)."""
    canon = df.reindex(sorted(df.columns), axis=1).astype(str)
    payload = canon.to_csv(index=False, lineterminator="\n").encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def file_sha256(path: str | Path) -> str:
    """SHA-256 of a file on disk."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit() -> str | None:
    """Current git commit if the repo is under version control."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001 - git absent or not a repo
        return None


def run_metadata(**extra: Any) -> dict[str, Any]:
    """Provenance block written alongside every output (who/what/when/where)."""
    from csp import __version__

    meta = {
        "package": "csp",
        "package_version": __version__,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
    }
    meta.update(extra)
    return meta


def write_json(obj: Any, path: str | Path) -> None:
    """Write JSON with stable formatting."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, default=str)
