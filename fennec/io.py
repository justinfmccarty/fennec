"""Reading and writing FENNEC inputs and series."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .model import Project


def load(source: str | Path | dict) -> Project:
    """Load and validate a project from a JSON file or a dict.

    Relative ``weather.epw_path`` values are resolved against the JSON file's folder.
    """
    if isinstance(source, dict):
        return Project.model_validate(source)
    path = Path(source)
    data = json.loads(path.read_text(encoding="utf-8"))
    epw = Path(data.get("weather", {}).get("epw_path", ""))
    if epw and not epw.is_absolute():
        data["weather"]["epw_path"] = str((path.parent / epw).resolve())
    return Project.model_validate(data)


def save(project: Project, path: str | Path) -> Path:
    path = Path(path)
    path.write_text(project.model_dump_json(indent=2), encoding="utf-8")
    return path


def json_schema() -> dict:
    """JSON schema of the input format (for the web forms)."""
    return Project.model_json_schema()


def read_series(path: str | Path, column: str | int = 0, expected_length: int = 8760) -> pd.Series:
    """Read one hourly series (e.g. external PV in kWh) from a CSV file."""
    df = pd.read_csv(path)
    s = df[column] if isinstance(column, str) else df.iloc[:, column]
    s = pd.to_numeric(s, errors="raise").reset_index(drop=True)
    if expected_length and len(s) != expected_length:
        raise ValueError(f"{path}: expected {expected_length} rows, found {len(s)}")
    return s
