"""The only module that knows pyBuildingEnergy's input format and internals.

pyBuildingEnergy (pbe) is pinned in pyproject.toml. If the pin changes, this
module and its tests are what need checking.

Two pbe behaviours are corrected here, during a run only:

* Public holidays: pbe looks up the country with a web geocoding call and
  falls back to Italy ('IT') when that fails. FENNEC uses ``site.country``.
* Calendar year: pbe builds its weekday/weekend calendar starting in December
  of the year *before the date the code runs*, so results drift from year to
  year. FENNEC fixes it to ``run.calendar_year``.

The patches are process-wide while a run is active, so runs must not share a
process concurrently (``run_batch`` uses separate processes).
"""

from __future__ import annotations

import contextlib
import importlib.metadata
import io
import math
import os
import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .model import Project, Zone

PBE_VERSION = "2.3.0"

# pbe prepends December (31 days) as warm-up and drops it from its results.
_WARMUP_HOURS = 744

_MASS_CLASS = {
    "inside": "class_i",
    "outside": "class_e",
    "inside_and_outside": "class_ie",
    "distributed": "class_d",
    "middle": "class_m",
}

_BOUNDARY = {"outdoors": "OUTDOORS", "ground": "GROUND", "adiabatic": "ADIABATIC"}


def check_version() -> None:
    found = importlib.metadata.version("pybuildingenergy")
    if found != PBE_VERSION:
        raise RuntimeError(
            f"FENNEC is tested against pybuildingenergy=={PBE_VERSION}, found {found}. "
            "Install the pinned version."
        )


# --------------------------------------------------------------------------
# FENNEC model -> pbe building object
# --------------------------------------------------------------------------

def _sky_view_factor(tilt_deg: float, boundary: str) -> float:
    if boundary != "outdoors":
        return 0.0
    return (1.0 + math.cos(math.radians(tilt_deg))) / 2.0


def snap_orientation(tilt_deg: float, azimuth_deg: float) -> tuple[float, float]:
    """pbe computes solar irradiance only for horizontal and 8 vertical directions.

    Tilt < 45 deg -> horizontal (0), 45-135 deg -> vertical (90), > 135 deg
    (downward-facing) -> 0 with its own sky view factor. Azimuth -> nearest 45 deg.
    pbe's own rounding would send 45-90 deg tilts to north-facing vertical.
    """
    if tilt_deg < 45 or tilt_deg > 135:
        return 0.0, 0.0
    return 90.0, float(int(round(azimuth_deg / 45.0) * 45) % 360)


def _day(profile) -> dict:
    return {"weekday": list(profile.weekday), "weekend": list(profile.weekend)}


def zone_to_bui(project: Project, zone: Zone, capacity_W: tuple[float, float]) -> dict:
    """Translate one FENNEC zone into a pbe single-zone building object.

    ``capacity_W`` = (heating, cooling) maximum power delivered to the zone.
    """
    use = project.use(zone.use_profile)
    a = zone.net_floor_area_m2
    heat_W, cool_W = (float(c) for c in capacity_W)
    if not (math.isfinite(heat_W) and math.isfinite(cool_W)) or heat_W < 0 or cool_W < 0:
        raise ValueError(f"zone {zone.name}: capacities must be finite and >= 0, got {capacity_W}")

    surfaces = []
    for s in zone.surfaces:
        c = project.opaque(s.construction)
        svf = _sky_view_factor(s.tilt_deg, s.boundary)
        tilt, az = snap_orientation(s.tilt_deg, s.azimuth_deg)
        orientation = {"azimuth": az, "tilt": tilt}
        surfaces.append({
            "name": s.name,
            "type": "opaque",
            "boundary": _BOUNDARY[s.boundary],
            "area": s.opaque_area_m2,
            "sky_view_factor": svf,
            "u_value": c.u_W_m2K,
            "solar_absorptance": c.solar_absorptance,
            "thermal_capacity": c.areal_heat_capacity_J_m2K,
            "construction_class": _MASS_CLASS[c.mass_position],
            "orientation": orientation,
            "name_adj_zone": None,
        })
        for i, w in enumerate(s.windows, start=1):
            wc = project.window(w.construction)
            win = {
                "name": f"{s.name} window {i}",
                "type": "transparent",
                "area": w.area_m2,
                "sky_view_factor": svf,
                "u_value": wc.u_W_m2K,
                "g_value": wc.g_value,
                "frame_area_fraction": wc.frame_fraction,
                "orientation": orientation,
                "name_adj_zone": None,
            }
            if w.height_m:
                win["height"] = w.height_m
            if w.width_m:
                win["width"] = w.width_m
            surfaces.append(win)

    sp = zone.setpoints
    params = {
        "temperature_setpoints": {
            "heating_setpoint": sp.heating_C,
            "heating_setback": sp.heating_setback_C,
            "cooling_setpoint": sp.cooling_C,
            "cooling_setback": sp.cooling_setback_C,
            "units": "°C",
        },
        "system_capacities": {
            "heating_capacity": heat_W,
            "cooling_capacity": cool_W,
            "units": "W",
        },
        "airflow_rates": {"infiltration_rate": zone.infiltration_ach, "units": "ACH"},
        "internal_gains": [
            {"name": "occupants", "full_load": use.occupant_gain_W_m2, **_day(use.occupancy)},
            {"name": "appliances", "full_load": use.equipment_W_m2, **_day(use.equipment)},
            {"name": "lighting", "full_load": use.lighting_W_m2, **_day(use.lighting)},
        ],
        "construction": {"wall_thickness": 0.3, "thermal_bridge_heat_W_K": zone.thermal_bridges_W_K},
        "climate_parameters": {"coldest_month": 1 if project.site.latitude >= 0 else 7},
        "heating_profile": _day(use.heating),
        "cooling_profile": _day(use.cooling),
        "ventilation_profile": _day(use.ventilation),
    }

    mv = zone.systems.ventilation
    if mv is not None:
        params["ventilation"] = {"components": [
            {
                "name": "infiltration",
                "ventilation_type": "constant_ach",
                "air_changes_per_hour": zone.infiltration_ach,
                "source_temperature": "outdoor",
            },
            {
                "name": "ahu",
                "ventilation_type": "mechanical_supply",
                "supply_flow_m3_h": mv.airflow_m3_h_m2 * a,
                "sensible_heat_recovery_efficiency": mv.heat_recovery_efficiency,
                "supply_temperature_mode": "fixed",
                "supply_temperature_setpoint_c": mv.supply_temperature_C,
                "cooling_coil_enabled": mv.cooling_coil,
                "supply_fan_specific_power_w_per_m3_s": mv.supply_fan_W_per_m3_s,
                "extract_fan_specific_power_w_per_m3_s": mv.extract_fan_W_per_m3_s,
                "profile": "ventilation_profile",
            },
        ]}

    perimeter = zone.ground_exposed_perimeter_m or 4.0 * math.sqrt(a)
    return {
        "building": {
            "name": f"{project.name}:{zone.name}",
            "azimuth_relative_to_true_north": 0.0,
            "latitude": project.site.latitude,
            "longitude": project.site.longitude,
            "exposed_perimeter": perimeter,
            "height": zone.height_m,
            "wall_thickness": 0.3,
            "n_floors": 1,
            "building_type_class": use.building_type_class,
            "adj_zones_present": False,
            "number_adj_zone": 0,
            "net_floor_area": a,
            "zone_volume_m3": zone.volume_m3,
            "construction_class": "class_i",
        },
        "building_surface": surfaces,
        "units": {"area": "m2", "u_value": "W/m2K"},
        "building_parameters": params,
    }


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

@contextlib.contextmanager
def _pbe_session(country: str, calendar_year: int, quiet: bool):
    """Fix pbe's holiday country and calendar year; optionally silence it."""
    from pybuildingenergy.source import generate_profile as gp

    orig_country = gp.get_country_code_from_latlon
    orig_gen = gp.HourlyProfileGenerator

    class _FixedYearGenerator(orig_gen):
        def __init__(self, *args, **kwargs):
            kwargs["start_year"] = calendar_year - 1  # pbe starts in December of start_year
            kwargs["country"] = country
            super().__init__(*args, **kwargs)

    gp.get_country_code_from_latlon = lambda lat, lon, default="IT": country
    gp.HourlyProfileGenerator = _FixedYearGenerator
    old_tqdm = os.environ.get("TQDM_DISABLE")
    if quiet:
        os.environ["TQDM_DISABLE"] = "1"
    try:
        if quiet:
            sink = io.StringIO()
            with warnings.catch_warnings(), contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                warnings.simplefilter("ignore")
                yield _FixedYearGenerator
        else:
            yield _FixedYearGenerator
    finally:
        gp.get_country_code_from_latlon = orig_country
        gp.HourlyProfileGenerator = orig_gen
        if quiet:
            if old_tqdm is None:
                os.environ.pop("TQDM_DISABLE", None)
            else:
                os.environ["TQDM_DISABLE"] = old_tqdm


@dataclass
class ZoneRun:
    zone: str
    hourly: pd.DataFrame          # pbe hourly results (8760 rows)
    annual: pd.Series             # pbe annual results
    profiles: pd.DataFrame        # schedules pbe applied, aligned to `hourly`
    bui: dict                     # building object sent to pbe
    capacity_W: tuple[float, float] = (0.0, 0.0)  # (heating, cooling) used
    orientation_changes: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)


def run_zone(project: Project, zone: Zone, capacity_W: tuple[float, float], quiet: bool = True) -> ZoneRun:
    """Run pbe's EN ISO 52016-1 hourly calculation for one zone."""
    check_version()
    import pybuildingenergy as pybui
    from pybuildingenergy.source.utils import ISO52016

    bui = zone_to_bui(project, zone, capacity_W)
    with _pbe_session(project.site.country, project.run.calendar_year, quiet) as gen_cls:
        checked, issues = pybui.sanitize_and_validate_BUI(bui, fix=True)
        errors = [i for i in issues if i.get("level") == "ERROR"]
        if errors:
            raise ValueError(f"zone {zone.name}: pyBuildingEnergy rejected the input: {errors}")
        hourly, annual = ISO52016.Temperature_and_Energy_needs_calculation(
            checked, weather_source="epw", path_weather_file=project.weather.epw_path
        )
        # Rebuild the schedules exactly as pbe built them (same code, same calendar).
        cat = ISO52016().generate_category_profile(checked, None, None, None, None, None, None)
        prof = gen_cls(num_months=13, category_profiles=cat).generate()

    n = len(hourly)
    prof = prof.iloc[_WARMUP_HOURS:_WARMUP_HOURS + n].copy()
    if len(prof) != n:
        raise RuntimeError("schedule calendar shorter than the simulation; check calendar_year")
    prof.index = hourly.index
    for cat_name in ("heating", "cooling", "ventilation"):  # pbe falls back to occupancy if flat zero
        col = f"{cat_name}_profile"
        if not (prof[col].to_numpy() > 0).any():
            prof[col] = prof["occupancy_profile"]

    _check_alignment(checked, hourly, prof, zone.name)

    # Index results by the calendar the schedules follow; keep the weather timestamps.
    notes = []
    weather_time = pd.DatetimeIndex(hourly.index)
    if ((weather_time.month == 2) & (weather_time.day == 29)).any():
        notes.append(
            "weather file contains 29 February: pyBuildingEnergy keeps it and drops 31 December, "
            "so from March the weather is one day behind the calendar dates. Prefer 8760 h typical-year files."
        )
    cal = pd.date_range(f"{project.run.calendar_year}-01-01", periods=n, freq="h")
    hourly = hourly.copy()
    hourly.index, prof.index = cal, cal
    hourly.insert(0, "weather_time", weather_time)
    annual_s = annual.iloc[:, 0] if isinstance(annual, pd.DataFrame) and annual.shape[1] == 1 else annual
    return ZoneRun(
        zone=zone.name, hourly=hourly, annual=annual_s, profiles=prof, bui=checked,
        issues=_relevant(issues), capacity_W=(float(capacity_W[0]), float(capacity_W[1])),
        orientation_changes=orientation_changes(zone), notes=notes,
    )


def orientation_changes(zone: Zone) -> list[dict]:
    """Surfaces whose tilt or azimuth pbe cannot represent exactly."""
    out = []
    for s in zone.surfaces:
        if s.boundary != "outdoors":
            continue
        tilt, az = snap_orientation(s.tilt_deg, s.azimuth_deg)
        given_az = s.azimuth_deg if tilt == 90 else 0.0
        if abs(tilt - s.tilt_deg) > 1e-9 or abs(az - given_az) > 1e-9:
            out.append({"surface": s.name, "given": [s.tilt_deg, s.azimuth_deg], "used": [tilt, az]})
    return out


def _relevant(issues: list[dict]) -> list[dict]:
    """Drop INFO and pbe's window height/width defaults (only used for overhangs/fins)."""
    out = []
    for i in issues:
        if i.get("level") == "INFO":
            continue
        path = str(i.get("path", ""))
        if path.endswith(".height") or path.endswith(".width"):
            continue
        out.append(i)
    return out


def _check_alignment(bui: dict, hourly: pd.DataFrame, prof: pd.DataFrame, zone: str) -> None:
    """Rebuilt schedules must reproduce pbe's internal gains hour by hour."""
    if "Q_internal_gains" not in hourly.columns:
        raise RuntimeError("pbe output lacks Q_internal_gains; adapter needs updating")
    a = bui["building"]["net_floor_area"]
    g = {x["name"]: x["full_load"] for x in bui["building_parameters"]["internal_gains"]}
    rebuilt = a * (
        g["occupants"] * prof["occupancy_profile"].to_numpy()
        + g["appliances"] * prof["appliances_profile"].to_numpy()
        + g["lighting"] * prof["lighting_profile"].to_numpy()
    )
    err = np.abs(rebuilt - hourly["Q_internal_gains"].to_numpy()).max()
    if err > 1e-6 * max(1.0, rebuilt.max()):
        raise RuntimeError(
            f"zone {zone}: rebuilt schedules differ from pbe's by up to {err:.1f} W; "
            "the calendar alignment no longer matches this pbe version"
        )


# --------------------------------------------------------------------------
# Heat pump (EN 15316-4-2) -> hourly electricity
# --------------------------------------------------------------------------

def _reference_maps(source_type: str) -> tuple[list[dict], list[dict]]:
    from pybuildingenergy.source.composer import CATALOG_DIR
    import json

    ref = json.loads((CATALOG_DIR / "heat_pump_configuration_reference.json").read_text("utf-8"))
    maps = ref["example_configurations"]["_shared_maps"]
    heat = maps["ground_heating_map"] if source_type == "ground" else maps["air_to_water_heating_map"]
    return heat, maps["cooling_map"]


def _scale_map(rows: list[dict], peak_kW: float, margin: float, src_pick, target_sink: float) -> tuple[list[dict], float]:
    """Scale capacities so the map delivers margin * peak at the design point."""
    df = pd.DataFrame(rows).copy()
    src = src_pick(df["source_temperature_C"])
    sub = df[df["source_temperature_C"] == src]
    ref = sub.iloc[(sub["sink_temperature_C"] - target_sink).abs().argsort().iloc[0]]
    factor = margin * peak_kW / float(ref["capacity_kW"]) if ref["capacity_kW"] > 0 and peak_kW > 0 else 1.0
    df["capacity_kW"] = df["capacity_kW"] * factor
    return df.to_dict("records"), factor


def heat_pump_config(hp, peak_heat_kW: float, peak_cool_kW: float, design_outdoor_C: float) -> dict:
    heat_map, cool_map = _reference_maps(hp.source_type)
    heat_map = hp.heating_performance_map or heat_map
    cool_map = hp.cooling_performance_map or cool_map
    heat_map, _ = _scale_map(heat_map, peak_heat_kW, hp.sizing_margin, min, hp.heating_sink_temp_at_design_C)
    cool_map, _ = _scale_map(cool_map, peak_cool_kW, hp.sizing_margin, max, hp.cooling_sink_temperature_C)
    cfg = {
        "source_type": hp.source_type,
        "demand_unit": "kWh",
        "heating_enabled": True,
        "cooling_enabled": bool(hp.cooling) and peak_cool_kW > 0,
        "dhw_enabled": False,
        "bin_width_C": hp.bin_width_C,
        "design_outdoor_temperature_C": design_outdoor_C,
        "heating_sink_temp_at_design_C": hp.heating_sink_temp_at_design_C,
        "heating_sink_temp_at_cutoff_C": hp.heating_sink_temp_at_cutoff_C,
        "heating_cutoff_temperature_C": hp.heating_cutoff_temperature_C,
        "cooling_sink_temperature_C": hp.cooling_sink_temperature_C,
        "heating_performance_map": heat_map,
        "cooling_performance_map": cool_map,
    }
    cfg.update(hp.extra)
    return cfg


def run_heat_pump(cfg: dict, t_ext_C: pd.Series, q_heat_kWh: pd.Series, q_cool_kWh: pd.Series):
    from pybuildingenergy.source.heat_pump_15316_4_2 import HeatPumpSystemCalculator

    df = pd.DataFrame({"T_ext": t_ext_C, "Q_H_kWh": q_heat_kWh, "Q_C_kWh": q_cool_kWh})
    sink = io.StringIO()
    with warnings.catch_warnings(), contextlib.redirect_stdout(sink):
        warnings.simplefilter("ignore")
        return HeatPumpSystemCalculator(cfg).run_timeseries(df)
