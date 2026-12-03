"""From a FENNEC zone to 5R1C parameters and hourly inputs.

Conventions (ISO 13790 unless stated):
* H_tr_w  = sum of U_w x A_w over windows.
* H_tr_op = sum of U x A over opaque outdoor surfaces + thermal bridges
            + H_g for ground floors, ISO 13370 slab on ground: equivalent U from
            the characteristic dimension B' = A / (0.5 P) and the floor's own
            resistance (soil lambda 2 W/mK, 0.3 m walls). Its boundary is a ground
            temperature, not outdoor air: annual mean outdoor temperature plus the
            periodic term H_pe / H_g x (monthly outdoor mean lagged one month - annual
            mean), H_pe = 0.37 P lambda ln(delta / d_t + 1), delta = 3.2 m. The mass
            node sees the conductance-weighted mean of outdoor air and ground.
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
LAMBDA_GROUND = 2.0                 # W/(m K), clay or silt (ISO 13370 default)
DELTA_GROUND = 3.2                  # m, periodic penetration depth for lambda 2
R_SI_FLOOR = 0.17                   # m2K/W, internal surface resistance, heat flow down
W_WALL = 0.3                        # m, wall thickness at the floor edge
R_SE = 0.04                         # m2K/W, external surface resistance
H_R = 4.5                           # W/(m2 K), external radiative coefficient (5 x emissivity 0.9)
DT_SKY = 11.0                       # K, mean air-sky temperature difference
F_W = 0.9                           # angle correction for g_n


def ground_W_K(project: Project, zone: Zone) -> tuple[float, float]:
    """(H_g, H_pe) [W/K] of the zone's ground floors, ISO 13370 slab on ground."""
    floors = [s for s in zone.surfaces if s.boundary == "ground"]
    area = sum(s.opaque_area_m2 for s in floors)
    if area <= 0:
        return 0.0, 0.0
    # floor resistance without surface resistances, area-weighted
    r_f = sum(max(1.0 / project.opaque(s.construction).u_W_m2K - R_SI_FLOOR - R_SE, 0.0) * s.opaque_area_m2
              for s in floors) / area
    b = area / (0.5 * zone.ground_exposed_perimeter_m)
    d_t = W_WALL + LAMBDA_GROUND * (R_SI_FLOOR + r_f + R_SE)
    if d_t < b:
        u = 2 * LAMBDA_GROUND / (np.pi * b + d_t) * np.log(np.pi * b / d_t + 1)
    else:
        u = LAMBDA_GROUND / (0.457 * b + d_t)
    h_pe = 0.37 * zone.ground_exposed_perimeter_m * LAMBDA_GROUND * np.log(DELTA_GROUND / d_t + 1)
    return float(u * area), float(h_pe)


def ground_temperature_C(theta_e: np.ndarray, h_g: float, h_pe: float) -> np.ndarray:
    """Hourly ground boundary temperature (see module notes); smooth, cyclic over the year."""
    mean = theta_e.mean()
    n = len(theta_e)
    k = np.ones(31 * 24) / (31 * 24)                       # centred 31-day mean
    wrapped = np.r_[theta_e[-len(k) // 2:], theta_e, theta_e[:len(k) // 2]]
    month = np.convolve(wrapped, k, mode="same")[len(k) // 2: len(k) // 2 + n]
    lagged = np.roll(month, 730)                           # one month later
    return mean + (h_pe / h_g) * (lagged - mean)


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
    h_op += ground_W_K(project, zone)[0]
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
    p = parameters(project, zone)
    h_g, h_pe = ground_W_K(project, zone)
    theta_em = None
    if h_g > 0:
        h_air = p.H_tr_op - h_g
        theta_em = (h_air * theta_e + h_g * ground_temperature_C(theta_e, h_g, h_pe)) / p.H_tr_op
    x = ZoneInputs(
        theta_e=theta_e, H_ve=h_ve, theta_em=theta_em,
        phi_int=internal_gains_W(project, zone, sch),
        phi_sol=solar_gains_W(project, zone),
        theta_H_set=th, theta_C_set=tc, phi_H_max=heat, phi_C_max=cool,
        control=zone.setpoints.control,
    )
    return x, sch, flow
