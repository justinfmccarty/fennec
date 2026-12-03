"""Heating and cooling generators: hourly efficiency and energy carrier.

Heat pump and chiller efficiency follow the Carnot COP scaled by a factor
eta fixed at one rating point (EN 14511 style):

    COP(t) = eta x T_hot / (T_hot - T_cold)          temperatures in K
    eta    = rated COP / Carnot COP at the rating point

Heating: T_hot = flow temperature + approach, T_cold = source - approach.
Cooling: T_cold = supply temperature - approach, T_hot = sink + approach,
         EER = eta x T_cold / (T_hot - T_cold).
The flow temperature follows the emitter's heating curve (linear between the
design outdoor temperature and ``mild_outdoor_C``).

Defrost (air source, optional): the COP is reduced by
``defrost_cop_reduction`` in frosting conditions, taken here as outdoor
air between -7 and +5 C with relative humidity >= 70 % (FENNEC assumption).
"""

from __future__ import annotations

import numpy as np

from .model import (Boiler, Chiller, DirectElectric, DistrictCooling, DistrictHeating, Emitters,
                    HeatPump, NoCooling)

K = 273.15
DEFROST_T_RANGE = (-7.0, 5.0)
DEFROST_RH_MIN = 70.0


def carnot_heating(flow_C, source_C, approach_K):
    t_hot = np.asarray(flow_C, dtype=float) + approach_K
    t_cold = np.asarray(source_C, dtype=float) - approach_K
    return (t_hot + K) / np.maximum(t_hot - t_cold, 1e-6)


def carnot_cooling(supply_C, sink_C, approach_K):
    t_cold = np.asarray(supply_C, dtype=float) - approach_K
    t_hot = np.asarray(sink_C, dtype=float) + approach_K
    return (t_cold + K) / np.maximum(t_hot - t_cold, 1e-6)


def heating_flow_C(em: Emitters, theta_e: np.ndarray, design_C: float) -> np.ndarray:
    """Heating curve: flow temperature as a function of outdoor temperature."""
    f_design, f_mild = em.heating_flow()
    if em.mild_outdoor_C <= design_C:
        return np.full_like(theta_e, f_design, dtype=float)
    f = np.clip((theta_e - design_C) / (em.mild_outdoor_C - design_C), 0.0, 1.0)
    return f_design + f * (f_mild - f_design)


def hp_source_C(hp: HeatPump, theta_e: np.ndarray) -> np.ndarray:
    if hp.source == "air":
        return theta_e.astype(float)
    # without an operating value, assume the rating condition (brine 0 C, water 10 C)
    t = hp.source_temperature_C if hp.source_temperature_C is not None else hp.rating()[1]
    return np.full_like(theta_e, t, dtype=float)


def hp_eta(hp: HeatPump) -> float:
    cop, src, flow = hp.rating()
    return cop / float(carnot_heating(flow, src, hp.approach_K))


def cop_heating(hp: HeatPump, em: Emitters, theta_e: np.ndarray, rh_pct: np.ndarray | None,
                design_C: float) -> np.ndarray:
    cop = hp_eta(hp) * carnot_heating(heating_flow_C(em, theta_e, design_C), hp_source_C(hp, theta_e), hp.approach_K)
    if hp.defrost and hp.source == "air" and rh_pct is not None:
        frost = (theta_e > DEFROST_T_RANGE[0]) & (theta_e <= DEFROST_T_RANGE[1]) & (rh_pct >= DEFROST_RH_MIN)
        cop = np.where(frost, cop - hp.defrost_cop_reduction, cop)
    return np.clip(cop, 1.0, hp.max_cop)


def chiller_sink_C(ch: Chiller, theta_e: np.ndarray) -> np.ndarray:
    if ch.sink == "air":
        return theta_e.astype(float)
    # without an operating value, assume the rating condition (30 C loop temperature)
    t = ch.sink_temperature_C if ch.sink_temperature_C is not None else ch.rating()[1]
    return np.full_like(theta_e, t, dtype=float)


def chiller_eta(ch: Chiller) -> float:
    eer, sink, sup = ch.rating()
    return eer / float(carnot_cooling(sup, sink, ch.approach_K))


def eer_cooling(ch: Chiller, em: Emitters, theta_e: np.ndarray) -> np.ndarray:
    sup = np.full_like(theta_e, em.cooling_supply(), dtype=float)
    eer = chiller_eta(ch) * carnot_cooling(sup, chiller_sink_C(ch, theta_e), ch.approach_K)
    return np.clip(eer, 0.5, ch.max_eer)


def heating_efficiency(sys_h, em: Emitters, theta_e, rh_pct, design_C) -> np.ndarray:
    """Useful heat / final energy, hourly."""
    if isinstance(sys_h, HeatPump):
        return cop_heating(sys_h, em, theta_e, rh_pct, design_C)
    return np.full_like(theta_e, sys_h.efficiency, dtype=float)


def cooling_efficiency(sys_c, em: Emitters, theta_e) -> np.ndarray:
    if isinstance(sys_c, Chiller):
        return eer_cooling(sys_c, em, theta_e)
    if isinstance(sys_c, DistrictCooling):
        return np.full_like(theta_e, sys_c.efficiency, dtype=float)
    return np.ones_like(theta_e, dtype=float)  # no cooling: no energy


def heating_carrier(sys_h) -> str:
    if isinstance(sys_h, (HeatPump, DirectElectric)):
        return "electricity"
    if isinstance(sys_h, Boiler):
        return sys_h.fuel
    if isinstance(sys_h, DistrictHeating):
        return "district_heat"
    raise TypeError(sys_h)


def cooling_carrier(sys_c) -> str | None:
    if isinstance(sys_c, Chiller):
        return "electricity"
    if isinstance(sys_c, DistrictCooling):
        return "district_cold"
    if isinstance(sys_c, NoCooling):
        return None
    raise TypeError(sys_c)
