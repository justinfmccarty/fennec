"""Sizing heating and cooling capacity.

Capacity = the smallest power that keeps occupied unmet hours within the
limits in ``project.sizing`` (default 150 h heating + 150 h cooling, i.e. the
ASHRAE 90.1 total of 300 h). An occupied hour is unmet when the operative
temperature is more than ``tolerance_K`` (default 1 K) outside the setpoint in
force that hour.

The search uses the same simulation as the final run (same setback, same
control), so the size reflects how the zone is operated. Heating and cooling
are searched together: every simulation reports both unmet counts, and each
capacity's interval is halved on its own count.

Heating capacity is never below the steady-state design load: transmission +
ventilation losses at the heating design temperature (99.6 % from the weather
file's hourly data, or the user's value), without solar or internal gains.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd

from .design_conditions import DesignConditions, from_epw
from .model import Project, Zone

RHO_CP_WH_M3K = 1.2 * 1005 / 3600  # air, Wh/(m3 K)
GROUND_FACTOR = 0.5


# ---------------------------------------------------------------- steady-state

def h_transmission_W_K(project: Project, zone: Zone) -> float:
    """Outdoor surfaces, windows, thermal bridges; ground surfaces x 0.5."""
    h = zone.thermal_bridges_W_K
    for s in zone.surfaces:
        if s.boundary == "adiabatic":
            continue
        f = GROUND_FACTOR if s.boundary == "ground" else 1.0
        h += f * project.opaque(s.construction).u_W_m2K * s.opaque_area_m2
        h += sum(project.window(w.construction).u_W_m2K * w.area_m2 for w in s.windows)
    return h


def h_ventilation_W_K(zone: Zone) -> float:
    """Infiltration + mechanical ventilation after heat recovery."""
    h = zone.infiltration_ach * zone.volume_m3 * RHO_CP_WH_M3K
    mv = zone.systems.ventilation
    if mv is not None:
        h += mv.airflow_m3_h_m2 * zone.net_floor_area_m2 * (1 - mv.heat_recovery_efficiency) * RHO_CP_WH_M3K
    return h


def heating_design_load_W(project: Project, zone: Zone, design_temperature_C: float) -> float:
    h = h_transmission_W_K(project, zone) + h_ventilation_W_K(zone)
    return h * max(0.0, zone.setpoints.heating_C - design_temperature_C)


def cooling_first_guess_W(project: Project, zone: Zone, design_temperature_C: float) -> float:
    """Upper starting point for the search only (all windows at peak sun)."""
    use = project.use(zone.use_profile)
    a = zone.net_floor_area_m2
    internal = a * (use.occupant_gain_W_m2 + use.lighting_W_m2 + use.equipment_W_m2)
    solar = 0.0
    for s in zone.surfaces:
        irr = 900.0 if s.tilt_deg < 45 else 700.0
        for w in s.windows:
            wc = project.window(w.construction)
            solar += w.area_m2 * (1 - wc.frame_fraction) * wc.g_value * irr
    h = h_transmission_W_K(project, zone) + h_ventilation_W_K(zone)
    return internal + solar + max(0.0, h * (design_temperature_C - zone.setpoints.cooling_C))


@lru_cache(maxsize=32)
def _design_conditions(epw_path: str) -> DesignConditions:
    return from_epw(epw_path)


def design_conditions(project: Project) -> DesignConditions:
    return _design_conditions(project.weather.epw_path)


# ---------------------------------------------------------------- unmet hours

def unmet_hours(zone: Zone, hourly: pd.DataFrame, profiles: pd.DataFrame, tolerance_K: float) -> tuple[int, int]:
    """Occupied hours with operative temperature beyond setpoint +/- tolerance."""
    sp = zone.setpoints
    occupied = profiles["occupancy_profile"].to_numpy() > 0
    t_op = hourly["T_op"].to_numpy(dtype=float)
    t_h = np.where(profiles["heating_profile"].to_numpy() > 0, sp.heating_C, sp.heating_setback_C)
    t_c = np.where(profiles["cooling_profile"].to_numpy() > 0, sp.cooling_C, sp.cooling_setback_C)
    heat = int(np.sum(occupied & (t_op < t_h - tolerance_K)))
    cool = int(np.sum(occupied & (t_op > t_c + tolerance_K)))
    return heat, cool


# ---------------------------------------------------------------- search

@dataclass
class ZoneSizing:
    zone: str
    heating_W: float
    cooling_W: float
    heating_design_load_W: float
    heating_design_temperature_C: float
    heating_limited_by: str            # "unmet_hours" | "design_load" | "user"
    unmet_hours_heating: int
    unmet_hours_cooling: int
    trials: list[dict] = field(default_factory=list)   # capacity vs unmet hours

    @property
    def curve(self) -> pd.DataFrame:
        return pd.DataFrame(self.trials)


def size_zone(project: Project, zone: Zone, quiet: bool = True) -> ZoneSizing:
    from .adapter_pbe import run_zone

    st = project.sizing
    dc = design_conditions(project)
    t_heat = st.heating_design_temperature_C if st.heating_design_temperature_C is not None else dc.heating_dry_bulb_C
    floor_h = heating_design_load_W(project, zone, t_heat)
    user = zone.systems.capacity
    cooling_wanted = zone.systems.heat_pump.cooling

    trials: list[dict] = []

    def simulate(cap_h: float, cap_c: float) -> tuple[int, int]:
        zr = run_zone(project, zone, (cap_h, cap_c), quiet=quiet)
        uh, uc = unmet_hours(zone, zr.hourly, zr.profiles, st.tolerance_K)
        trials.append({"heating_W": cap_h, "cooling_W": cap_c,
                       "unmet_hours_heating": uh, "unmet_hours_cooling": uc})
        return uh, uc

    # what is searched, and the fixed values of what is not
    search_h = user.heating_W is None
    search_c = user.cooling_W is None and cooling_wanted
    fixed_h = user.heating_W if user.heating_W is not None else None
    fixed_c = user.cooling_W if user.cooling_W is not None else (0.0 if not cooling_wanted else None)

    hi_h = max(2.0 * floor_h, 10.0 * zone.net_floor_area_m2)
    hi_c = max(1.5 * cooling_first_guess_W(project, zone, dc.cooling_dry_bulb_C), 10.0 * zone.net_floor_area_m2)
    # heating never ends below the design load, so the search starts there
    lo_h, lo_c = (floor_h if search_h else 0.0), 0.0
    cap_h = hi_h if search_h else fixed_h
    cap_c = hi_c if search_c else fixed_c

    ok_h = lambda u: u <= st.unmet_hours_heating  # noqa: E731
    ok_c = lambda u: u <= st.unmet_hours_cooling  # noqa: E731

    # 1. grow upper bounds until they meet the limits
    uh, uc = simulate(cap_h, cap_c)
    for _ in range(4):
        grow_h = search_h and not ok_h(uh)
        grow_c = search_c and not ok_c(uc)
        if not (grow_h or grow_c) or len(trials) >= st.max_runs:
            break
        if grow_h:
            lo_h, hi_h = max(lo_h, hi_h), 2 * hi_h
        if grow_c:
            lo_c, hi_c = hi_c, 2 * hi_c
        cap_h = hi_h if search_h else fixed_h
        cap_c = hi_c if search_c else fixed_c
        uh, uc = simulate(cap_h, cap_c)
    best = {"h": (hi_h, uh), "c": (hi_c, uc)}

    # 2. halve both intervals on their own unmet counts
    min_step = 1.0 * zone.net_floor_area_m2  # 1 W/m2: no point resolving finer

    def done(lo, hi, active):
        return (not active) or (hi - lo) <= max(st.relative_precision * hi, min_step)

    while not (done(lo_h, hi_h, search_h) and done(lo_c, hi_c, search_c)) and len(trials) < st.max_runs:
        mid_h = 0.5 * (lo_h + hi_h) if search_h and not done(lo_h, hi_h, True) else (hi_h if search_h else fixed_h)
        mid_c = 0.5 * (lo_c + hi_c) if search_c and not done(lo_c, hi_c, True) else (hi_c if search_c else fixed_c)
        uh, uc = simulate(mid_h, mid_c)
        if search_h and mid_h < hi_h:
            if ok_h(uh):
                hi_h, best["h"] = mid_h, (mid_h, uh)
            else:
                lo_h = mid_h
        if search_c and mid_c < hi_c:
            if ok_c(uc):
                hi_c, best["c"] = mid_c, (mid_c, uc)
            else:
                lo_c = mid_c

    if search_h:
        # the search starts at the design load; ending within one step of it means
        # the design load, not the unmet-hours limit, decided the size
        heat = max(hi_h, floor_h)
        near_floor = hi_h - floor_h <= max(st.relative_precision * hi_h, min_step)
        limited = "design_load" if near_floor else "unmet_hours"
    else:
        heat, limited = fixed_h, "user"
    cool = hi_c if search_c else fixed_c

    return ZoneSizing(
        zone=zone.name, heating_W=float(heat), cooling_W=float(cool),
        heating_design_load_W=float(floor_h), heating_design_temperature_C=float(t_heat),
        heating_limited_by=limited,
        unmet_hours_heating=int(best["h"][1]) if search_h else -1,
        unmet_hours_cooling=int(best["c"][1]) if search_c else -1,
        trials=trials,
    )


@dataclass
class Sizing:
    project: str
    zones: dict[str, ZoneSizing]
    design_conditions: DesignConditions

    def apply(self, project: Project) -> Project:
        """Copy of ``project`` with the sized capacities filled in."""
        out = project.model_copy(deep=True)
        for z in out.zones:
            zs = self.zones[z.name]
            z.systems.capacity.heating_W = zs.heating_W
            z.systems.capacity.cooling_W = zs.cooling_W
        return out

    def summary(self) -> pd.DataFrame:
        rows = []
        for zs in self.zones.values():
            rows.append({
                "zone": zs.zone, "heating_W": zs.heating_W, "cooling_W": zs.cooling_W,
                "heating_design_load_W": zs.heating_design_load_W,
                "heating_design_temperature_C": zs.heating_design_temperature_C,
                "heating_limited_by": zs.heating_limited_by,
                "unmet_hours_heating": zs.unmet_hours_heating,
                "unmet_hours_cooling": zs.unmet_hours_cooling,
                "simulations": len(zs.trials),
            })
        return pd.DataFrame(rows).set_index("zone")


def needs_sizing(zone: Zone) -> bool:
    c = zone.systems.capacity
    return c.heating_W is None or (c.cooling_W is None and zone.systems.heat_pump.cooling)


def size(project: Project, quiet: bool = True) -> Sizing:
    """Size every zone of ``project`` (zones with both capacities given are kept)."""
    zones = {}
    for z in project.zones:
        if needs_sizing(z):
            zones[z.name] = size_zone(project, z, quiet=quiet)
        else:
            c = z.systems.capacity
            zones[z.name] = ZoneSizing(z.name, c.heating_W, c.cooling_W if c.cooling_W is not None else 0.0,
                                       math.nan, math.nan, "user", -1, -1)
    return Sizing(project.name, zones, design_conditions(project))
