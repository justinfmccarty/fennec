"""Loads beyond the zone's sensible heat balance: moisture, air handlers,
domestic hot water.

The 5R1C model gives the sensible heat a zone needs (``Q_H``, ``Q_C``). What
the heating and cooling plant delivers can differ from it:

* Latent load (dedicated outdoor air): the cooling system removes the
  moisture that would lift the room above ``max_relative_humidity_pct`` at
  the cooling setpoint in force. Steady-state moisture balance per hour:

      latent = h_fg x [ m_air x (x_e - x_max) + G_occ ]^+      (cooling on)

  with m_air the outdoor air (mechanical + infiltration) in kg/s, x humidity
  ratios and G_occ the occupants' moisture (latent gain / h_fg).

* All-air systems (``AllAir``), two passes of the 5R1C model:

  1. rooms with infiltration only: their net cooling need sets the VAV flow
     fraction (between ``minimum_flow_fraction`` and 1) and when the fans run;
  2. rooms with the supply air added as ventilation at the supply
     temperature (ISO 13790 theta_sup): the rooms float in the deadband,
     and the 5R1C heating/cooling is now the terminal reheat (Q_H) and the
     cooling the supply air could not give (Q_C).

  The coil treats the whole supply flow:

      T_coil_in = f x T_oa + (1 - f) x T_room + fan heat
      coil      = rho c x V x (T_coil_in - T_supply)       (cooling if > 0, heating if < 0)

  f = outdoor-air fraction: the minimum outdoor airflow, raised by the
  economizer (differential dry-bulb) up to 100 % to reach the supply
  temperature. The coil dehumidifies to saturation at the supply temperature
  (latent load from the moisture balance of supply, return and outdoor air).
  Plant heating = coil heating + reheat; plant cooling = coil cooling +
  room cooling beyond the supply air + latent.

* Domestic hot water: volume from the use profile, heated from the cold-water
  temperature to ``hot_water_C``, plus storage and distribution losses
  spread evenly over the year.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .design_conditions import humidity_ratio, saturation_pressure_Pa
from .model import AllAir, MechanicalVentilation, Project, Zone

H_FG = 2.45e6          # J/kg, latent heat of vaporisation near room temperature
RHO_AIR = 1.2          # kg/m3
RHO_CP_WH_M3K = RHO_AIR * 1005 / 3600   # W per (m3/h) per K
CP_WATER_WH_LK = 4186 / 3600            # Wh per litre per K
P_STD = 101325.0


def outdoor_humidity_ratio(dew_point_C: np.ndarray, pressure_Pa: np.ndarray) -> np.ndarray:
    p = np.where(np.isfinite(pressure_Pa), pressure_Pa, P_STD)
    return humidity_ratio(saturation_pressure_Pa(dew_point_C), p)


def humidity_ratio_at(t_C, rh_pct, pressure_Pa) -> np.ndarray:
    p = np.where(np.isfinite(pressure_Pa), pressure_Pa, P_STD)
    return humidity_ratio(np.asarray(rh_pct) / 100.0 * saturation_pressure_Pa(np.asarray(t_C, dtype=float)), p)


def occupant_moisture_kg_s(project: Project, zone: Zone, occupancy: np.ndarray) -> np.ndarray:
    use = project.use(zone.use_profile)
    people = zone.net_floor_area_m2 / use.occupant_density_m2_per_person * occupancy
    return people * use.latent_gain_W_per_person / H_FG


def latent_dedicated_W(project: Project, zone: Zone, h, x_e, p) -> np.ndarray:
    """Latent cooling load [W] of a zone with dedicated outdoor air (see module doc)."""
    sp = zone.setpoints
    if sp.max_relative_humidity_pct is None or not zone.systems.has_cooling:
        return np.zeros(len(h))
    x_max = humidity_ratio_at(h["theta_C_set"].to_numpy(), sp.max_relative_humidity_pct, p)
    v = h["airflow_m3_h"].to_numpy() + zone.infiltration_ach * zone.volume_m3
    m_air = RHO_AIR * v / 3600.0
    g = occupant_moisture_kg_s(project, zone, h["sched_occupancy"].to_numpy())
    lat = H_FG * np.maximum(m_air * (x_e - x_max) + g, 0.0)
    return np.where(h["sched_cooling"].to_numpy() > 0, lat, 0.0)


def supply_temperature_C(ah: AllAir, theta_e: np.ndarray) -> np.ndarray:
    if ah.supply_air_reset is None:
        return np.full(len(theta_e), ah.supply_air_temperature_C)
    lo, t_lo, hi, t_hi = ah.supply_air_reset
    return np.interp(theta_e, [lo, hi], [t_lo, t_hi])


FAN_MIN_POWER_FLOW = 0.25   # flow fraction below which fan power stays at its 25 % value


def fan_power_fraction(ah: AllAir, frac: np.ndarray) -> np.ndarray:
    c0, c1, c2, c3 = ah.fan_part_load_curve
    x = np.maximum(frac, FAN_MIN_POWER_FLOW)
    return np.clip(c0 + c1 * x + c2 * x**2 + c3 * x**3, 0.0, None)


def supply_flow(ah: AllAir, area_m2: float, h1, hvac_on: np.ndarray):
    """Fans on, night cycling, flow fraction and supply flow [m3/h] from the first pass
    (rooms without supply air). Night cycling: fans run outside the HVAC's occupied
    hours only to meet a heating or cooling need; that supply air is not
    added to the rooms (the first pass already holds them at the setback)."""
    v_d = ah.supply_airflow_m3_h_m2 * area_m2
    q_h, q_c = h1["Q_H_W"].to_numpy(), h1["Q_C_W"].to_numpy()
    scheduled = np.ones(len(h1), dtype=bool) if ah.fan_operation == "continuous" else np.asarray(hvac_on, bool)
    cycling = ~scheduled & ((q_h > 0) | (q_c > 0))
    on = scheduled | cycling
    t_sup = supply_temperature_C(ah, h1["theta_e"].to_numpy())
    full = RHO_CP_WH_M3K * v_d * (h1["theta_air"].to_numpy() - t_sup)
    need = q_c - q_h
    frac = np.full(len(h1), ah.minimum_flow_fraction)
    ok = full > 0
    frac[ok] = np.clip(need[ok] / full[ok], ah.minimum_flow_fraction, 1.0)
    return on, cycling, frac, np.where(on, frac * v_d, 0.0), t_sup


@dataclass
class AirHandler:
    fans_on: np.ndarray
    supply_m3_h: np.ndarray
    outdoor_fraction: np.ndarray
    fan_W: np.ndarray
    coil_cooling_W: np.ndarray       # sensible, at the coil
    coil_latent_W: np.ndarray
    coil_heating_W: np.ndarray
    reheat_W: np.ndarray             # terminal reheat = room heating with supply air


def all_air(project: Project, zone: Zone, ah: AllAir, mv: MechanicalVentilation, h, x_e, p) -> AirHandler:
    """Coil loads from the second pass (``h`` holds supply_m3_h and flow_fraction)."""
    t_e = h["theta_e"].to_numpy()
    t_room = h["theta_air"].to_numpy()
    v = h["supply_m3_h"].to_numpy()
    on = v > 0
    cyc = h["night_cycle"].to_numpy(bool)
    run = on & ~cyc                                            # scheduled operation: coil at the supply temperature
    frac = h["flow_fraction"].to_numpy()
    v_oa = h["airflow_m3_h"].to_numpy()
    t_sup = h["supply_temperature_C"].to_numpy()
    v_d = ah.supply_airflow_m3_h_m2 * zone.net_floor_area_m2

    fan = np.where(on, ah.fan_W_per_m3_s * v_d / 3600.0 * fan_power_fraction(ah, frac), 0.0)
    v_safe = np.where(on, v, 1.0)
    dt_fan = fan / (RHO_CP_WH_M3K * v_safe)

    eta = np.full(len(h), mv.heat_recovery_efficiency)
    if mv.summer_bypass:
        eta = np.where(t_e > zone.setpoints.heating_C, 0.0, eta)
    t_oa = t_e + eta * (t_room - t_e)
    f_min = np.clip(v_oa / v_safe, 0.0, 1.0)
    f = f_min
    if ah.economizer:
        cooler = t_e < t_room
        f_need = np.divide(t_room + dt_fan - t_sup, t_room - t_e, out=np.zeros_like(t_e), where=cooler)
        f = np.where(cooler, np.clip(np.maximum(f_need, f_min), f_min, 1.0), f_min)
        t_oa = np.where(f > f_min, t_e, t_oa)                 # economizer air bypasses heat recovery
    t_in = f * t_oa + (1 - f) * t_room + dt_fan

    coil_c = np.where(run, RHO_CP_WH_M3K * v * np.maximum(t_in - t_sup, 0.0), 0.0)
    coil_h = np.where(run, RHO_CP_WH_M3K * v * np.maximum(t_sup - t_in, 0.0), 0.0)

    # moisture: the coil leaves the air saturated at the supply temperature when it condenses
    m = RHO_AIR * v_safe / 3600.0
    x_sat = humidity_ratio_at(t_sup, 100.0, p)   # per hour
    g = occupant_moisture_kg_s(project, zone, h["sched_occupancy"].to_numpy())
    x_room_ref = humidity_ratio_at(h["theta_C_set"].to_numpy(), 50.0, p)
    g = g + RHO_AIR * zone.infiltration_ach * zone.volume_m3 / 3600.0 * (x_e - x_room_ref)
    with np.errstate(divide="ignore", invalid="ignore"):
        x_dry = np.where(f > 0, x_e + (1 - f) / f * g / m, np.inf)
    x_mix = f * x_e + (1 - f) * (x_sat + g / m)
    lat = np.where(run & (x_dry > x_sat), m * H_FG * np.maximum(x_mix - x_sat, 0.0), 0.0)

    return AirHandler(on, v, np.where(run, f, 0.0), fan, coil_c, lat, coil_h, np.where(run, h["Q_H_W"].to_numpy(), 0.0))


def dhw_W(project: Project, zone: Zone, occupancy: np.ndarray, theta_e: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(useful hot-water heat, storage + distribution losses) [W] per hour."""
    use = project.use(zone.use_profile)
    d = zone.systems.dhw
    full_day = sum(use.occupancy.weekday)
    if use.dhw_L_per_person_day <= 0 or full_day <= 0:
        z = np.zeros(len(occupancy))
        return z, z
    people = zone.net_floor_area_m2 / use.occupant_density_m2_per_person
    litres = people * use.dhw_L_per_person_day * occupancy / full_day
    cold = d.cold_water_C if d.cold_water_C is not None else float(np.mean(theta_e))
    useful = litres * CP_WATER_WH_LK * max(d.hot_water_C - cold, 0.0)
    losses = np.full(len(occupancy), d.loss_fraction * useful.sum() / len(occupancy))
    return useful, losses
