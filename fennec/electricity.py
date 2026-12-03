"""Hourly simulation of one zone and its electricity by end use.

* Heating / cooling: thermal energy from the 5R1C model divided by the heat
  pump's hourly COP / EER (fraction of the Carnot value).
* Fans: (supply + extract specific fan power) x mechanical airflow.
* Lighting and equipment: power density x floor area x the same schedules
  that produce the internal gains.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import engine, systems, zone_model
from .model import Project, Zone
from .weather import load_weather

W_TO_KWH = 1.0 / 1000.0  # hourly mean W -> kWh per hour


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
    w = load_weather(project.weather.epw_path, project.run.calendar_year)
    res.index = w.index
    for k in ("occupancy", "lighting", "equipment", "heating", "cooling", "ventilation"):
        res[f"sched_{k}"] = getattr(sch, k)
    res["theta_H_set"], res["theta_C_set"] = x.theta_H_set, x.theta_C_set
    res["airflow_m3_h"] = flow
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
    out["heating_efficiency"] = systems.heating_efficiency(sysm.heating, sysm.emitters, te, rh, design_heating_C)
    out["cooling_efficiency"] = systems.cooling_efficiency(sysm.cooling, sysm.emitters, te)
    final_h = out["Q_H_kWh"] / out["heating_efficiency"]
    final_c = out["Q_C_kWh"] / out["cooling_efficiency"]
    elec_h = systems.heating_carrier(sysm.heating) == "electricity"
    elec_c = systems.cooling_carrier(sysm.cooling) == "electricity"
    out["E_heat_kWh"] = final_h if elec_h else 0.0
    out["E_cool_kWh"] = final_c if elec_c else 0.0
    out["F_heat_kWh"] = 0.0 if elec_h else final_h
    out["F_cool_kWh"] = 0.0 if elec_c else final_c
    mv = sysm.ventilation
    sfp = (mv.supply_fan_W_per_m3_s + mv.extract_fan_W_per_m3_s) if mv is not None else 0.0
    out["E_fans_kWh"] = sfp * h["airflow_m3_h"] / 3600.0 * W_TO_KWH
    out["E_light_kWh"] = use.lighting_W_m2 * a * h["sched_lighting"] * W_TO_KWH
    out["E_equip_kWh"] = use.equipment_W_m2 * a * h["sched_equipment"] * W_TO_KWH
    out["E_total_kWh"] = out[["E_heat_kWh", "E_cool_kWh", "E_fans_kWh", "E_light_kWh", "E_equip_kWh"]].sum(axis=1)

    for k in ("gain_internal", "gain_solar", "loss_ventilation", "loss_windows", "loss_opaque", "storage"):
        out[f"{k}_kWh"] = h[f"{k}_W"] * W_TO_KWH
    uh, uc = unmet_flags(h, project.sizing.tolerance_K, zone.setpoints.control)
    out["unmet_heating"], out["unmet_cooling"] = uh, uc
    # comfort: occupied hours with operative temperature above cooling setpoint + tolerance
    occ = h["sched_occupancy"].to_numpy() > 0
    out["overheating_op"] = occ & (h["theta_op"].to_numpy()
                                   > zone.setpoints.cooling_C + project.sizing.tolerance_K)
    return out


def zone_info(zone: Zone, zr: ZoneRun, table: pd.DataFrame) -> dict:
    sysm = zone.systems
    q_h, q_c = table["Q_H_kWh"].sum(), table["Q_C_kWh"].sum()
    final_h = (table["E_heat_kWh"] + table["F_heat_kWh"]).sum()
    final_c = (table["E_cool_kWh"] + table["F_cool_kWh"]).sum()
    carriers: dict[str, float] = {"electricity": float(table["E_total_kWh"].sum())}
    hc, cc = systems.heating_carrier(sysm.heating), systems.cooling_carrier(sysm.cooling)
    if hc != "electricity":
        carriers[hc] = carriers.get(hc, 0.0) + float(table["F_heat_kWh"].sum())
    if cc not in (None, "electricity"):
        carriers[cc] = carriers.get(cc, 0.0) + float(table["F_cool_kWh"].sum())
    return {
        "heating_system": sysm.heating.type + (f" ({sysm.heating.source})" if hasattr(sysm.heating, "source") else ""),
        "cooling_system": sysm.cooling.type + (f" ({sysm.cooling.sink})" if hasattr(sysm.cooling, "sink") else ""),
        "emitters": {"heating": sysm.emitters.heating, "cooling": sysm.emitters.cooling},
        "capacity_W": {"heating": zr.capacity_W[0], "cooling": zr.capacity_W[1]},
        "unmet_hours_heating": int(table["unmet_heating"].sum()),
        "unmet_hours_cooling": int(table["unmet_cooling"].sum()),
        "overheating_hours_operative": int(table["overheating_op"].sum()),
        "seasonal_heating_efficiency": float(q_h / final_h) if q_h > 0 else None,
        "seasonal_cooling_efficiency": float(q_c / final_c) if q_c > 0 else None,
        "final_energy_kWh": carriers,
        "notes": zr.notes,
    }
