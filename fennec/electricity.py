"""Hourly simulation of one zone and its energy by end use.

* Plant loads: the 5R1C sensible need (``Q_H``, ``Q_C``) plus the latent
  load, or, with an all-air system, the coil and reheat loads (``airside``).
  ``Q_H_sys`` / ``Q_C_sys`` are what the generators deliver.
* Heating / cooling energy: plant load / hourly COP or EER (rating-point
  fraction of the Carnot value). Latent and air-handler coil loads use the
  coil medium temperature for the EER (7 C), not the emitter's.
* Fans: dedicated outdoor air = (supply + extract specific fan power) x
  outdoor airflow; all-air = fan power at the supply flow.
* Domestic hot water: useful heat + losses / generator efficiency at the
  hot-water temperature.
* Auxiliary: pumps and heat rejection as fractions of the heat/cold
  delivered, plus a continuous load (``Auxiliary``).
* Lighting and equipment: power density x floor area x the same schedules
  that produce the internal gains.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import airside, engine, systems, zone_model
from .model import AllAir, Chiller, DirectElectric, NoCooling, Project, Zone
from .weather import load_weather

W_TO_KWH = 1.0 / 1000.0  # hourly mean W -> kWh per hour
COIL_MEDIUM_C = 7.0      # chilled-water temperature for dehumidification (dedicated outdoor air)


@dataclass
class ZoneRun:
    zone: str
    hourly: pd.DataFrame          # temperatures, heat balance [W], schedules
    capacity_W: tuple[float, float]
    notes: list[str] = field(default_factory=list)


def simulate_zone(project: Project, zone: Zone, capacity_W: tuple[float, float]) -> ZoneRun:
    """Thermal simulation only (used by sizing and by `zone_results`)."""
    par = zone_model.parameters(project, zone)
    x, sch, flow = zone_model.inputs(project, zone, capacity_W)
    res = engine.simulate(par, x)
    supply = frac = cycling = t_sup = None
    if isinstance(zone.systems.air, AllAir):
        # second pass: supply air enters the rooms as ventilation at the supply temperature
        on, cycling, frac, supply, t_sup = airside.supply_flow(zone.systems.air, zone.net_floor_area_m2, res,
                                                                (sch.heating > 0) | (sch.cooling > 0))
        h_sup = airside.RHO_CP_WH_M3K * np.where(cycling, 0.0, supply)   # night cycling: room stays as in pass 1
        h_ve = x.H_ve + h_sup
        x.theta_sup = np.divide(x.H_ve * x.theta_e + h_sup * t_sup, h_ve, out=x.theta_e.astype(float).copy(), where=h_ve > 0)
        x.H_ve = h_ve
        res = engine.simulate(par, x)
    w = load_weather(project.weather.epw_path, project.run.calendar_year)
    res.index = w.index
    for k in ("occupancy", "lighting", "equipment", "heating", "cooling", "ventilation"):
        res[f"sched_{k}"] = getattr(sch, k)
    res["theta_H_set"], res["theta_C_set"] = x.theta_H_set, x.theta_C_set
    res["airflow_m3_h"] = flow
    if supply is not None:
        res["supply_m3_h"], res["flow_fraction"] = supply, frac
        res["night_cycle"], res["supply_temperature_C"] = cycling, t_sup
    notes = []
    if w.dropped_feb29:
        notes.append("weather file contains 29 February; it was removed to fit the 365-day calendar")
    return ZoneRun(zone.name, res, (float(capacity_W[0]), float(capacity_W[1])), notes)


def zone_results(project: Project, zone: Zone, zr: ZoneRun, design_heating_C: float) -> pd.DataFrame:
    """Hourly energy table of one zone (kWh per hour, temperatures in deg C).

    E_* columns are electricity; F_heat / F_cool are non-electric final energy
    (fuel, district heat or cold) of the heating / cooling system.
    """
    from .sizing import unmet_flags

    use = project.use(zone.use_profile)
    h = zr.hourly
    a = zone.net_floor_area_m2
    te = h["theta_e"].to_numpy()
    sysm = zone.systems
    w = load_weather(project.weather.epw_path, project.run.calendar_year)
    rh = w.data["rh_pct"].to_numpy(dtype=float)

    out = pd.DataFrame(index=h.index)
    out["T_ext_C"] = te
    out["T_air_C"] = h["theta_air"]
    out["T_op_C"] = h["theta_op"]
    out["Q_H_kWh"] = h["Q_H_W"] * W_TO_KWH
    out["Q_C_kWh"] = h["Q_C_W"] * W_TO_KWH

    x_e = airside.outdoor_humidity_ratio(w.data["dew_point_C"].to_numpy(float), w.data["pressure_Pa"].to_numpy(float))
    p = w.data["pressure_Pa"].to_numpy(float)
    eff_h = systems.heating_efficiency(sysm.heating, sysm.emitters, te, rh, design_heating_C)
    if isinstance(sysm.air, AllAir):
        ah = airside.all_air(project, zone, sysm.air, sysm.ventilation, h, x_e, p)
        cyc = h["night_cycle"].to_numpy(bool)
        heat_sys = ah.coil_heating_W + ah.reheat_W + np.where(cyc, h["Q_H_W"].to_numpy(), 0.0)
        sens_sys, lat = ah.coil_cooling_W + h["Q_C_W"].to_numpy(), ah.coil_latent_W
        eff_sens = eff_lat = systems.cooling_efficiency(sysm.cooling, sysm.emitters, te, sysm.air.coil_medium_C)
        fans_W = ah.fan_W
        out["Q_reheat_kWh"] = ah.reheat_W * W_TO_KWH
        out["outdoor_air_fraction"] = ah.outdoor_fraction
    else:
        heat_sys = h["Q_H_W"].to_numpy()
        sens_sys = h["Q_C_W"].to_numpy()
        lat = airside.latent_dedicated_W(project, zone, h, x_e, p)
        eff_sens = systems.cooling_efficiency(sysm.cooling, sysm.emitters, te)
        eff_lat = systems.cooling_efficiency(sysm.cooling, sysm.emitters, te, COIL_MEDIUM_C)
        mv = sysm.ventilation
        sfp = (mv.supply_fan_W_per_m3_s + mv.extract_fan_W_per_m3_s) if mv is not None else 0.0
        fans_W = sfp * h["airflow_m3_h"].to_numpy() / 3600.0
        out["Q_reheat_kWh"] = 0.0
    if isinstance(sysm.cooling, NoCooling):
        sens_sys, lat = np.zeros(len(h)), np.zeros(len(h))

    out["Q_C_latent_kWh"] = lat * W_TO_KWH
    out["Q_H_sys_kWh"] = heat_sys * W_TO_KWH
    out["Q_C_sys_kWh"] = (sens_sys + lat) * W_TO_KWH
    out["heating_efficiency"] = eff_h
    final_h = out["Q_H_sys_kWh"] / eff_h
    final_c = (sens_sys / eff_sens + lat / eff_lat) * W_TO_KWH
    q_c_sys = out["Q_C_sys_kWh"].to_numpy()
    out["cooling_efficiency"] = np.divide(q_c_sys, final_c, out=np.full(len(h), np.nan), where=final_c > 0)
    elec_h = systems.heating_carrier(sysm.heating) == "electricity"
    elec_c = systems.cooling_carrier(sysm.cooling) == "electricity"
    out["E_heat_kWh"] = final_h if elec_h else 0.0
    out["E_cool_kWh"] = final_c if elec_c else 0.0
    out["F_heat_kWh"] = 0.0 if elec_h else final_h
    out["F_cool_kWh"] = 0.0 if elec_c else final_c

    gen_w = sysm.dhw.generator or sysm.heating
    useful, losses = airside.dhw_W(project, zone, h["sched_occupancy"].to_numpy(), te)
    q_dhw = (useful + losses) * W_TO_KWH
    out["Q_DHW_kWh"] = q_dhw
    final_w = q_dhw / systems.hot_water_efficiency(gen_w, sysm.dhw.hot_water_C, te, rh)
    elec_w = systems.heating_carrier(gen_w) == "electricity"
    out["E_dhw_kWh"] = final_w if elec_w else 0.0
    out["F_dhw_kWh"] = 0.0 if elec_w else final_w

    aux = sysm.auxiliary
    hydronic_h = 0.0 if isinstance(sysm.heating, DirectElectric) else 1.0
    hydronic_w = 0.0 if isinstance(gen_w, DirectElectric) else 1.0
    hydronic_c = 0.0 if isinstance(sysm.cooling, Chiller) and sysm.cooling.direct_expansion else 1.0
    out["E_pumps_kWh"] = (aux.pumps_heating_fraction * (hydronic_h * out["Q_H_sys_kWh"] + hydronic_w * q_dhw)
                          + aux.pumps_cooling_fraction * hydronic_c * out["Q_C_sys_kWh"])
    water_sink = isinstance(sysm.cooling, Chiller) and sysm.cooling.sink == "water"
    out["E_aux_kWh"] = (aux.heat_rejection_fraction * out["Q_C_sys_kWh"] * (1.0 if water_sink else 0.0)
                        + aux.continuous_W_m2 * a * W_TO_KWH)
    out["E_fans_kWh"] = fans_W * W_TO_KWH
    out["E_light_kWh"] = use.lighting_W_m2 * a * h["sched_lighting"] * W_TO_KWH
    out["E_equip_kWh"] = use.equipment_W_m2 * a * h["sched_equipment"] * W_TO_KWH
    out["E_total_kWh"] = out[["E_heat_kWh", "E_cool_kWh", "E_dhw_kWh", "E_fans_kWh", "E_pumps_kWh",
                              "E_aux_kWh", "E_light_kWh", "E_equip_kWh"]].sum(axis=1)

    for k in ("gain_internal", "gain_solar", "loss_ventilation", "loss_windows", "loss_opaque", "storage"):
        out[f"{k}_kWh"] = h[f"{k}_W"] * W_TO_KWH
    uh, uc = unmet_flags(h, project.sizing.tolerance_K, zone.setpoints.control)
    out["unmet_heating"], out["unmet_cooling"] = uh, uc
    # comfort: occupied hours with operative temperature above cooling setpoint + tolerance
    occ = h["sched_occupancy"].to_numpy() > 0
    out["overheating_op"] = occ & (h["theta_op"].to_numpy()
                                   > zone.setpoints.cooling_C + project.sizing.tolerance_K)
    return out


def plant_load_W(series_kWh: pd.Series, unmet_hours: float) -> float:
    """Generator load exceeded in no more hours than the unmet-hours limit."""
    v = np.sort(series_kWh.to_numpy() / W_TO_KWH)[::-1]
    k = min(int(unmet_hours), len(v) - 1)
    return float(v[k])


def zone_info(zone: Zone, zr: ZoneRun, table: pd.DataFrame, sizing=None) -> dict:
    sysm = zone.systems
    q_h, q_c = table["Q_H_sys_kWh"].sum(), table["Q_C_sys_kWh"].sum()
    final_h = (table["E_heat_kWh"] + table["F_heat_kWh"]).sum()
    final_c = (table["E_cool_kWh"] + table["F_cool_kWh"]).sum()
    carriers: dict[str, float] = {"electricity": float(table["E_total_kWh"].sum())}
    hc, cc = systems.heating_carrier(sysm.heating), systems.cooling_carrier(sysm.cooling)
    wc = systems.heating_carrier(sysm.dhw.generator or sysm.heating)
    if hc != "electricity":
        carriers[hc] = carriers.get(hc, 0.0) + float(table["F_heat_kWh"].sum())
    if cc not in (None, "electricity"):
        carriers[cc] = carriers.get(cc, 0.0) + float(table["F_cool_kWh"].sum())
    if wc != "electricity":
        carriers[wc] = carriers.get(wc, 0.0) + float(table["F_dhw_kWh"].sum())
    uh = sizing.unmet_hours_heating if sizing is not None else 0
    uc = sizing.unmet_hours_cooling if sizing is not None else 0
    return {
        "heating_system": sysm.heating.type + (f" ({sysm.heating.source})" if hasattr(sysm.heating, "source") else ""),
        "cooling_system": sysm.cooling.type + (f" ({sysm.cooling.sink})" if hasattr(sysm.cooling, "sink") else ""),
        "air_system": sysm.air.type,
        "emitters": {"heating": sysm.emitters.heating, "cooling": sysm.emitters.cooling},
        "capacity_W": {"heating": zr.capacity_W[0], "cooling": zr.capacity_W[1]},
        "plant_load_W": {"heating": plant_load_W(table["Q_H_sys_kWh"], uh),
                         "cooling": plant_load_W(table["Q_C_sys_kWh"], uc),
                         "dhw": plant_load_W(table["Q_DHW_kWh"], 0)},
        "unmet_hours_heating": int(table["unmet_heating"].sum()),
        "unmet_hours_cooling": int(table["unmet_cooling"].sum()),
        "overheating_hours_operative": int(table["overheating_op"].sum()),
        "seasonal_heating_efficiency": float(q_h / final_h) if final_h > 0 else None,
        "seasonal_cooling_efficiency": float(q_c / final_c) if final_c > 0 else None,
        "final_energy_kWh": carriers,
        "notes": zr.notes,
    }
