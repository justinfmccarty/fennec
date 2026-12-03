"""Hourly electricity by end use for one zone.

* Lighting and equipment: power density x floor area x the same schedule
  pyBuildingEnergy used for the heat gains (one source of truth).
* Fans: AHU fan power from pyBuildingEnergy's EN 16798-5-1 unit.
* Heating and cooling: pyBuildingEnergy's EN 15316-4-2 heat pump works in
  outdoor-temperature bins, so it returns results per bin, not per hour.
  Each hour is mapped back to its bin: E_hour = Q_hour x (E_bin / Q_bin).
  This conserves the bin (and annual) totals exactly and keeps the COP's
  dependence on outdoor temperature. Part-load effects are bin averages.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .adapter_pbe import ZoneRun, heat_pump_config, run_heat_pump
from .model import Project, Zone
from .sizing import design_conditions, unmet_hours

W_TO_KWH = 1.0 / 1000.0  # pbe hourly values are W averaged over 1 h


AHU = "ahu"  # component name set in adapter_pbe.zone_to_bui; pbe suffixes AHU columns with it


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    """One AHU output column, e.g. 'Q_ahu_coil' -> 'Q_ahu_coil_ahu'; zeros if absent.

    Exact names only: prefixes collide (Q_ahu_coil vs Q_ahu_coil_req).
    """
    col = f"{name}_{AHU}"
    if col not in df.columns:
        return pd.Series(0.0, index=df.index)
    return pd.to_numeric(df[col], errors="coerce").fillna(0.0)


def _bins_to_hours(t_ext: pd.Series, load: pd.Series, bins: pd.DataFrame, bin_width: float,
                   energy_cols: list[str], load_col: str, aux_col: str | None) -> pd.Series:
    lower = np.floor(t_ext.to_numpy(dtype=float) / bin_width) * bin_width
    b = bins.set_index(np.round(bins["bin_lower_C"].to_numpy(dtype=float), 6))
    key = np.round(lower, 6)

    e_bin = b[energy_cols].sum(axis=1)
    q_bin = b[load_col]
    ratio = (e_bin / q_bin.where(q_bin > 0)).fillna(0.0)
    e = load.to_numpy() * ratio.reindex(key).fillna(0.0).to_numpy()

    if aux_col and aux_col in b.columns:
        # auxiliary energy of a bin: shared by load where there is load, else evenly
        aux = b[aux_col].reindex(key).fillna(0.0).to_numpy()
        load_sum = pd.Series(load.to_numpy()).groupby(key).transform("sum").to_numpy()
        hours = pd.Series(np.ones(len(key))).groupby(key).transform("sum").to_numpy()
        share = np.where(load_sum > 0, load.to_numpy() / np.where(load_sum > 0, load_sum, 1.0), 1.0 / hours)
        e = e + aux * share
    return pd.Series(e, index=load.index)


def zone_electricity(project: Project, zone: Zone, zr: ZoneRun) -> tuple[pd.DataFrame, dict]:
    use = project.use(zone.use_profile)
    h, p = zr.hourly, zr.profiles
    a = zone.net_floor_area_m2

    out = pd.DataFrame(index=h.index)
    out["weather_time"] = h["weather_time"]
    out["T_ext_C"] = h["T_ext"]
    out["T_op_C"] = h["T_op"]
    out["Q_H_zone_kWh"] = h["Q_H"].clip(lower=0) * W_TO_KWH
    out["Q_C_zone_kWh"] = h["Q_C"].abs() * W_TO_KWH
    out["Q_H_ahu_kWh"] = _col(h, "Q_ahu_coil").clip(lower=0) * W_TO_KWH
    out["Q_C_ahu_kWh"] = _col(h, "Q_ahu_cool").abs() * W_TO_KWH
    out["Q_H_kWh"] = out["Q_H_zone_kWh"] + out["Q_H_ahu_kWh"]
    out["Q_C_kWh"] = out["Q_C_zone_kWh"] + out["Q_C_ahu_kWh"]

    out["E_light_kWh"] = use.lighting_W_m2 * a * p["lighting_profile"] * W_TO_KWH
    out["E_equip_kWh"] = use.equipment_W_m2 * a * p["appliances_profile"] * W_TO_KWH
    out["E_fans_kWh"] = (_col(h, "P_ahu_fan") + _col(h, "P_ahu_aux")) * W_TO_KWH

    hp = zone.systems.heat_pump
    peak_h, peak_c = float(out["Q_H_kWh"].max()), float(out["Q_C_kWh"].max())
    t_design = hp.design_outdoor_temperature_C
    if t_design is None:
        st = project.sizing
        t_design = st.heating_design_temperature_C if st.heating_design_temperature_C is not None \
            else design_conditions(project).heating_dry_bulb_C
    cfg = heat_pump_config(hp, peak_h, peak_c, t_design)
    res = run_heat_pump(cfg, out["T_ext_C"], out["Q_H_kWh"],
                        out["Q_C_kWh"] if cfg["cooling_enabled"] else out["Q_C_kWh"] * 0.0)
    bw = cfg["bin_width_C"]
    out["E_heat_kWh"] = _bins_to_hours(out["T_ext_C"], out["Q_H_kWh"], res.bins, bw,
                                       ["H_E_hp_in_kWh", "H_E_backup_in_kWh"], "H_Q_gen_out_kWh",
                                       "W_HW_gen_aux_kWh")
    if cfg["cooling_enabled"]:
        out["E_cool_kWh"] = _bins_to_hours(out["T_ext_C"], out["Q_C_kWh"], res.bins, bw,
                                           ["C_E_hp_in_kWh", "C_E_backup_in_kWh"], "C_Q_gen_out_kWh",
                                           "W_C_gen_aux_kWh")
    else:
        out["E_cool_kWh"] = 0.0

    out["E_total_kWh"] = out[["E_heat_kWh", "E_cool_kWh", "E_fans_kWh", "E_light_kWh", "E_equip_kWh"]].sum(axis=1)

    s = res.summary
    uh, uc = unmet_hours(zone, h, p, project.sizing.tolerance_K)
    info = {
        "unmet_hours_heating": uh,
        "unmet_hours_cooling": uc,
        "capacity_W": {"heating": zr.capacity_W[0], "cooling": zr.capacity_W[1]},
        "orientation_changes": zr.orientation_changes,
        "notes": zr.notes,
        "heat_pump": {
            "source_type": hp.source_type,
            "peak_heating_kW": peak_h,
            "peak_cooling_kW": peak_c,
            "SPF_heating": s.get("SPF_HW_gen"),
            "SEER_cooling": s.get("SEER_C_gen") if cfg["cooling_enabled"] else None,
            "backup_heat_kWh": s.get("QHW_backup_out_kWh", 0.0),
            "unmet_heating_kWh": s.get("QHW_unmet_kWh", 0.0),
            "unmet_cooling_kWh": s.get("QC_unmet_kWh", 0.0),
            "E_total_pbe_kWh": s.get("E_total_electricity_kWh"),
        },
        "cooling_not_served_kWh": 0.0 if cfg["cooling_enabled"] else float(out["Q_C_kWh"].sum()),
    }
    return out, info
