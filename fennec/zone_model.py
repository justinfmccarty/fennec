"""From a FENNEC zone to 5R1C parameters and hourly inputs.

Conventions (ISO 13790 unless stated):
* H_tr_w  = sum of U_w x A_w over windows.
* H_tr_op = sum of U x A over opaque outdoor surfaces + thermal bridges
            + 0.5 x U x A for ground surfaces (simple reduction factor).
* C_m     = sum of kappa x A over all opaque surfaces (adiabatic ones too);
  A_m     = C_m^2 / sum(kappa^2 x A).
* H_ve    = rho c x (infiltration + mechanical airflow x (1 - heat recovery)).
            With an all-air system the outdoor air is treated at the coil
            (``airside``), so H_ve is infiltration only.
* Solar   = per window: F_sh x g x (1 - F_F) x A x I_sol, with g = 0.9 x g_n
            (angle correction) or the shaded g when movable shading is closed;
            per opaque surface: alpha x R_se x U x A x I_sol;
            minus sky radiation F_r x R_se x U x A x h_r x dtheta_er for both.
* Internal gains: occupants + all lighting and equipment power.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import schedules
from .engine import ZoneInputs, ZoneParameters
from .model import Project, Zone
from .solar import irradiance
from .weather import load_weather

RHO_CP_WH_M3K = 1.2 * 1005 / 3600   # air, Wh/(m3 K) = W per (m3/h) per K
GROUND_FACTOR = 0.5
R_SE = 0.04                         # m2K/W, external surface resistance
H_R = 4.5                           # W/(m2 K), external radiative coefficient (5 x emissivity 0.9)
DT_SKY = 11.0                       # K, mean air-sky temperature difference
F_W = 0.9                           # angle correction for g_n


def sky_view_factor(tilt_deg: float) -> float:
    return (1.0 + np.cos(np.radians(tilt_deg))) / 2.0


def parameters(project: Project, zone: Zone) -> ZoneParameters:
    h_w = 0.0
    h_op = zone.thermal_bridges_W_K
    k_a = k2_a = 0.0
    for s in zone.surfaces:
        c = project.opaque(s.construction)
        k_a += c.areal_heat_capacity_J_m2K * s.opaque_area_m2
        k2_a += c.areal_heat_capacity_J_m2K ** 2 * s.opaque_area_m2
        if s.boundary == "outdoors":
            h_op += c.u_W_m2K * s.opaque_area_m2
            h_w += sum(project.window(w.construction).u_W_m2K * w.area_m2 for w in s.windows)
        elif s.boundary == "ground":
            h_op += GROUND_FACTOR * c.u_W_m2K * s.opaque_area_m2
    if k_a <= 0:
        raise ValueError(f"zone {zone.name}: no thermal mass (opaque surfaces with heat capacity)")
    return ZoneParameters.build(zone.net_floor_area_m2, C_m=k_a, A_m=k_a**2 / k2_a, H_tr_w=h_w, H_tr_op=h_op)


@dataclass
class ZoneSchedules:
    occupancy: np.ndarray
    lighting: np.ndarray
    equipment: np.ndarray
    heating: np.ndarray
    cooling: np.ndarray
    ventilation: np.ndarray


def zone_schedules(project: Project, zone: Zone) -> ZoneSchedules:
    use = project.use(zone.use_profile)
    types = schedules.day_types(project.run.calendar_year, project.site.country, project.site.subdivision)
    return ZoneSchedules(*(schedules.hourly(getattr(use, k), types)
                           for k in ("occupancy", "lighting", "equipment", "heating", "cooling", "ventilation")))


def solar_gains_W(project: Project, zone: Zone) -> np.ndarray:
    path, year = project.weather.epw_path, project.run.calendar_year
    phi = np.zeros(8760)
    for s in zone.surfaces:
        if s.boundary != "outdoors":
            continue
        i_sol = irradiance(path, year, s.tilt_deg, s.azimuth_deg)
        f_r = sky_view_factor(s.tilt_deg)
        c = project.opaque(s.construction)
        a_op = s.opaque_area_m2
        phi += R_SE * c.u_W_m2K * a_op * (c.solar_absorptance * i_sol - f_r * H_R * DT_SKY)
        for w in s.windows:
            wc = project.window(w.construction)
            g = np.full(8760, F_W * wc.g_value)
            if w.movable_shading is not None:
                closed = i_sol > w.movable_shading.threshold_W_m2
                g = np.where(closed, w.movable_shading.g_value_with_shading, g)
            phi += w.fixed_shading_factor * g * (1 - wc.frame_fraction) * w.area_m2 * i_sol
            phi -= f_r * R_SE * wc.u_W_m2K * w.area_m2 * H_R * DT_SKY
    return phi


def ventilation_W_K(project: Project, zone: Zone, sch: ZoneSchedules, theta_e: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(H_ve [W/K], mechanical airflow [m3/h]) per hour."""
    h_inf = zone.infiltration_ach * zone.volume_m3 * RHO_CP_WH_M3K
    mv = zone.systems.ventilation
    if mv is None:
        return np.full(8760, h_inf), np.zeros(8760)
    flow = mv.airflow_m3_h_m2 * zone.net_floor_area_m2 * sch.ventilation
    if zone.systems.air.type == "all_air":
        return np.full(8760, h_inf), flow
    eta = np.full(8760, mv.heat_recovery_efficiency)
    if mv.summer_bypass:
        eta = np.where(theta_e > zone.setpoints.heating_C, 0.0, eta)
    return h_inf + flow * (1 - eta) * RHO_CP_WH_M3K, flow


def setpoints(zone: Zone, sch: ZoneSchedules) -> tuple[np.ndarray, np.ndarray]:
    sp = zone.setpoints
    th = np.where(sch.heating > 0, sp.heating_C, sp.heating_setback_C)
    tc = np.where(sch.cooling > 0, sp.cooling_C, sp.cooling_setback_C)
    return th, tc


def internal_gains_W(project: Project, zone: Zone, sch: ZoneSchedules) -> np.ndarray:
    use = project.use(zone.use_profile)
    a = zone.net_floor_area_m2
    return a * (use.occupant_gain_W_m2 * sch.occupancy
                + use.lighting_W_m2 * sch.lighting
                + use.equipment_W_m2 * sch.equipment)


def inputs(project: Project, zone: Zone, capacity_W: tuple[float, float]) -> tuple[ZoneInputs, ZoneSchedules, np.ndarray]:
    """Hourly 5R1C inputs, the schedules used, and the mechanical airflow [m3/h]."""
    w = load_weather(project.weather.epw_path, project.run.calendar_year)
    theta_e = w.data["dry_bulb_C"].to_numpy(dtype=float)
    sch = zone_schedules(project, zone)
    h_ve, flow = ventilation_W_K(project, zone, sch, theta_e)
    th, tc = setpoints(zone, sch)
    heat, cool = (float(c) for c in capacity_W)
    if not (np.isfinite(heat) and np.isfinite(cool)) or heat < 0 or cool < 0:
        raise ValueError(f"zone {zone.name}: capacities must be finite and >= 0, got {capacity_W}")
    x = ZoneInputs(
        theta_e=theta_e, H_ve=h_ve,
        phi_int=internal_gains_W(project, zone, sch),
        phi_sol=solar_gains_W(project, zone),
        theta_H_set=th, theta_C_set=tc, phi_H_max=heat, phi_C_max=cool,
        control=zone.setpoints.control,
    )
    return x, sch, flow
