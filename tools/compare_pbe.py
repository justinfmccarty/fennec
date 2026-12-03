"""Compare FENNEC (ISO 13790 5R1C) with pyBuildingEnergy (EN ISO 52016-1 hourly).

Development check only (pyBuildingEnergy is not a FENNEC dependency):

    uv pip install pybuildingenergy==2.3.0
    python tools/compare_pbe.py examples/office_floor.json <weather.epw> <country> [air|operative]

For a like-for-like comparison the case is reduced to what both models share:
no mechanical ventilation (constant infiltration only), no movable shading,
the same capacities (2 x FENNEC's sized values), the same calendar and
controlled temperature. Use an 8760 h (non-leap) weather file: pyBuildingEnergy
keeps 29 February and drops 31 December, FENNEC does the opposite.
Remaining differences: the method (5R1C vs per-element nodes), solar model
(Perez vs ISO 52010-1), opaque solar and sky radiation, and day types
(pyBuildingEnergy has weekday/weekend only; Saturday uses the Sunday profile).
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import sys
import warnings

import numpy as np
import pandas as pd

import fennec as fn
from fennec.design_conditions import read_epw


def reduce_case(project: fn.Project, epw: str, country: str, control: str) -> fn.Project:
    loc, _ = read_epw(epw)
    p = project.model_copy(deep=True)
    p.weather.epw_path = epw
    p.site.latitude, p.site.longitude, p.site.country, p.site.subdivision = loc.latitude, loc.longitude, country, None
    for z in p.zones:
        z.systems.ventilation = None
        z.infiltration_ach = 0.5
        z.setpoints.control = control
        for s in z.surfaces:
            for w in s.windows:
                w.movable_shading = None
    for u in p.use_profiles:
        for k in ("occupancy", "lighting", "equipment", "heating", "cooling", "ventilation"):
            getattr(u, k).saturday = None  # weekend = Sunday profile, as in pbe
    return p


def to_pbe(project: fn.Project, zone, cap):
    use = project.use(zone.use_profile)
    day = lambda d: {"weekday": list(d.weekday), "weekend": list(d.sunday)}  # noqa: E731
    surfaces = []
    for s in zone.surfaces:
        c = project.opaque(s.construction)
        svf = (1 + math.cos(math.radians(s.tilt_deg))) / 2 if s.boundary == "outdoors" else 0.0
        tilt = 90.0 if 45 <= s.tilt_deg <= 135 else 0.0
        az = float(int(round(s.azimuth_deg / 45.0) * 45) % 360) if tilt == 90 else 0.0
        o = {"azimuth": az, "tilt": tilt}
        surfaces.append({"name": s.name, "type": "opaque", "boundary": s.boundary.upper(), "area": s.opaque_area_m2,
                         "sky_view_factor": svf, "u_value": c.u_W_m2K, "solar_absorptance": c.solar_absorptance,
                         "thermal_capacity": c.areal_heat_capacity_J_m2K, "construction_class": "class_i",
                         "orientation": o, "name_adj_zone": None})
        for i, w in enumerate(s.windows):
            wc = project.window(w.construction)
            surfaces.append({"name": f"{s.name}_w{i}", "type": "transparent", "area": w.area_m2,
                             "sky_view_factor": svf, "u_value": wc.u_W_m2K, "g_value": wc.g_value,
                             "frame_area_fraction": wc.frame_fraction, "orientation": o, "name_adj_zone": None,
                             "height": 1.0, "width": w.area_m2})
    sp = zone.setpoints
    return {
        "building": {"name": zone.name, "azimuth_relative_to_true_north": 0.0,
                     "latitude": project.site.latitude, "longitude": project.site.longitude,
                     "exposed_perimeter": 4 * math.sqrt(zone.net_floor_area_m2), "height": zone.height_m,
                     "wall_thickness": 0.3, "n_floors": 1, "building_type_class": "Office",
                     "adj_zones_present": False, "number_adj_zone": 0, "net_floor_area": zone.net_floor_area_m2,
                     "zone_volume_m3": zone.volume_m3, "construction_class": "class_i"},
        "building_surface": surfaces,
        "units": {"area": "m2", "u_value": "W/m2K"},
        "building_parameters": {
            "temperature_setpoints": {"heating_setpoint": sp.heating_C, "heating_setback": sp.heating_setback_C,
                                      "cooling_setpoint": sp.cooling_C, "cooling_setback": sp.cooling_setback_C,
                                      "units": "°C"},
            "system_capacities": {"heating_capacity": cap[0], "cooling_capacity": cap[1], "units": "W"},
            "airflow_rates": {"infiltration_rate": zone.infiltration_ach, "units": "ACH"},
            "internal_gains": [
                {"name": "occupants", "full_load": use.occupant_gain_W_m2, **day(use.occupancy)},
                {"name": "appliances", "full_load": use.equipment_W_m2, **day(use.equipment)},
                {"name": "lighting", "full_load": use.lighting_W_m2, **day(use.lighting)},
            ],
            "construction": {"wall_thickness": 0.3, "thermal_bridge_heat_W_K": zone.thermal_bridges_W_K},
            "climate_parameters": {"coldest_month": 1},
            "heating_profile": day(use.heating), "cooling_profile": day(use.cooling),
            "ventilation_profile": day(use.ventilation),
            # pbe ignores airflow_rates.infiltration_rate unless infiltration is a ventilation component
            "ventilation": {"components": [{"name": "infiltration", "ventilation_type": "constant_ach",
                                            "air_changes_per_hour": zone.infiltration_ach,
                                            "source_temperature": "outdoor"}]},
        },
    }


def run_pbe(project: fn.Project, zone, cap, control: str) -> pd.DataFrame:
    import pybuildingenergy as pybui
    from pybuildingenergy.source import generate_profile as gp
    from pybuildingenergy.source.utils import ISO52016

    country, year = project.site.country, project.run.calendar_year
    orig_c, orig_g = gp.get_country_code_from_latlon, gp.HourlyProfileGenerator

    class Fixed(orig_g):
        def __init__(self, *a, **k):
            k["start_year"], k["country"] = year - 1, country
            super().__init__(*a, **k)

    gp.get_country_code_from_latlon, gp.HourlyProfileGenerator = (lambda *a, **k: country), Fixed
    try:
        sink = io.StringIO()
        with warnings.catch_warnings(), contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            warnings.simplefilter("ignore")
            b, _ = pybui.sanitize_and_validate_BUI(to_pbe(project, zone, cap), fix=True)
            h, _ = ISO52016.Temperature_and_Energy_needs_calculation(
                b, weather_source="epw", path_weather_file=project.weather.epw_path, hvac_control_variable=control)
    finally:
        gp.get_country_code_from_latlon, gp.HourlyProfileGenerator = orig_c, orig_g
    h = h.reset_index(drop=True)
    h.index = pd.date_range(f"{year}-01-01", periods=len(h), freq="h")
    return pd.DataFrame({"Q_H_kWh": h["Q_H"].clip(lower=0) / 1000, "Q_C_kWh": h["Q_C"].abs() / 1000,
                         "T_air_C": h["T_air"], "T_op_C": h["T_op"]})


def compare(project: fn.Project, epw: str, country: str, control: str) -> dict:
    p = reduce_case(project, epw, country, control)
    sized = fn.size(p)
    z = p.zones[0]
    cap = (2 * sized.zones[z.name].heating_W, 2 * sized.zones[z.name].cooling_W)
    p.zones[0].systems.capacity.heating_W, p.zones[0].systems.capacity.cooling_W = cap
    f = fn.run(p).zones[z.name]
    b = run_pbe(p, z, cap, control)
    a = z.net_floor_area_m2

    def stats(col):
        x, y = f[col].to_numpy(), b[col].to_numpy()
        return {"fennec_kWh_m2": x.sum() / a, "pbe_kWh_m2": y.sum() / a,
                "diff_pct": 100 * (x.sum() - y.sum()) / y.sum() if y.sum() else float("nan"),
                "fennec_peak_kW": x.max(), "pbe_peak_kW": y.max(),
                "hourly_r": float(np.corrcoef(x, y)[0, 1]),
                "cv_rmse_pct": 100 * float(np.sqrt(np.mean((x - y) ** 2)) / y.mean()) if y.mean() else float("nan")}

    monthly = pd.DataFrame({
        "fennec_QH": f["Q_H_kWh"].groupby(f.index.month).sum() / a, "pbe_QH": b["Q_H_kWh"].groupby(b.index.month).sum() / a,
        "fennec_QC": f["Q_C_kWh"].groupby(f.index.month).sum() / a, "pbe_QC": b["Q_C_kWh"].groupby(b.index.month).sum() / a,
    })
    return {"control": control, "weather": epw.split("/")[-1], "heating": stats("Q_H_kWh"),
            "cooling": stats("Q_C_kWh"), "T_air_mean_diff_K": float((f["T_air_C"] - b["T_air_C"]).mean()),
            "monthly_kWh_m2": monthly.round(2).to_dict()}


if __name__ == "__main__":
    case, epw, country = sys.argv[1], sys.argv[2], sys.argv[3]
    control = sys.argv[4] if len(sys.argv) > 4 else "air"
    print(json.dumps(compare(fn.load(case), epw, country, control), indent=1, default=float))
