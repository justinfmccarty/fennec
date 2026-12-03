"""Metrics on hourly series. PV is never part of the model; it enters here only."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _aligned(load: pd.Series, gen: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    load_a = np.asarray(load, dtype=float)
    gen_a = np.asarray(gen, dtype=float)
    if load_a.shape != gen_a.shape:
        raise ValueError(f"series lengths differ: load {load_a.shape}, generation {gen_a.shape}")
    if (load_a < 0).any() or (gen_a < 0).any():
        raise ValueError("load and generation must be non-negative")
    return load_a, gen_a


def self_consumed(load: pd.Series, generation: pd.Series) -> np.ndarray:
    """Hourly on-site generation used on site (no storage)."""
    l, g = _aligned(load, generation)
    return np.minimum(l, g)


def self_sufficiency(load: pd.Series, generation: pd.Series) -> float:
    """Share of the load covered by on-site generation (no storage)."""
    l, g = _aligned(load, generation)
    return float(np.minimum(l, g).sum() / l.sum()) if l.sum() > 0 else float("nan")


def self_consumption(load: pd.Series, generation: pd.Series) -> float:
    """Share of the on-site generation used on site (no storage)."""
    l, g = _aligned(load, generation)
    return float(np.minimum(l, g).sum() / g.sum()) if g.sum() > 0 else float("nan")


def peaks(hourly: pd.DataFrame, columns: list[str] | None = None) -> pd.Series:
    cols = columns or [c for c in hourly.columns if c.endswith("_kWh")]
    return hourly[cols].max()
