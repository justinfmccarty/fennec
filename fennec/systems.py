"""Heat pump efficiency (fraction of the Carnot COP)."""

from __future__ import annotations

import numpy as np

from .model import HeatPump

K = 273.15


def heating_supply_C(hp: HeatPump, theta_e: np.ndarray, design_C: float) -> np.ndarray:
    """Supply temperature: linear between the design and the mild outdoor temperature."""
    t_lo, t_hi = design_C, hp.mild_outdoor_C
    s_lo, s_hi = hp.heating_supply_at_design_C, hp.heating_supply_at_mild_C
    if t_hi <= t_lo:
        return np.full_like(theta_e, s_lo, dtype=float)
    f = np.clip((theta_e - t_lo) / (t_hi - t_lo), 0.0, 1.0)
    return s_lo + f * (s_hi - s_lo)


def source_C(hp: HeatPump, theta_e: np.ndarray) -> np.ndarray:
    if hp.source_type == "ground":
        t = hp.ground_temperature_C if hp.ground_temperature_C is not None else float(np.mean(theta_e))
        return np.full_like(theta_e, t, dtype=float)
    return theta_e.astype(float)


def cop_heating(hp: HeatPump, theta_e: np.ndarray, design_C: float) -> np.ndarray:
    """COP = eta x T_hot / (T_hot - T_cold) in K; T_hot = supply + approach, T_cold = source - approach."""
    t_hot = heating_supply_C(hp, theta_e, design_C) + hp.approach_K
    t_cold = source_C(hp, theta_e) - hp.approach_K
    lift = np.maximum(t_hot - t_cold, 1e-6)
    return np.clip(hp.carnot_efficiency * (t_hot + K) / lift, 1.0, hp.max_cop)


def eer_cooling(hp: HeatPump, theta_e: np.ndarray) -> np.ndarray:
    """EER = eta x T_cold / (T_sink - T_cold) in K; T_cold = cooling supply - approach,
    T_sink = outdoor air (or ground) + approach."""
    t_cold = np.full_like(theta_e, hp.cooling_supply_C, dtype=float) - hp.approach_K
    t_sink = source_C(hp, theta_e) + hp.approach_K
    lift = np.maximum(t_sink - t_cold, 1e-6)
    eer = hp.carnot_efficiency * (t_cold + K) / lift
    return np.clip(eer, 1.0, hp.max_cop)
