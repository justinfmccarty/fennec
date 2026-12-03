"""Sizing heating and cooling capacity.

Capacity = the smallest power that keeps occupied unmet hours within the
limits in ``project.sizing`` (default 150 h heating + 150 h cooling, i.e. the
ASHRAE 90.1 total of 300 h). An occupied hour is unmet when the controlled
temperature (air, or operative if ``setpoints.control = "operative"``) is more
than ``tolerance_K`` (default 1 K) outside the setpoint in force that hour.

If more capacity stops reducing unmet hours (e.g. hot surfaces keep the
temperature up whatever the air system does), the search stops at the
smallest capacity within 2 h of that plateau and reports
``limited_by = "plateau"``.

The search repeats the same 5R1C simulation as the final run (same setback,
same control) with different capacities; each run takes tens of milliseconds. Heating and cooling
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

from . import zone_model
from .design_conditions import DesignConditions, from_epw
from .model import Project, Zone

PLATEAU_H = 2  # unmet hours: if doubling capacity gains less than this, more capacity does not help

def h_total_design_W_K(project: Project, zone: Zone) -> float:
    """Transmission to outdoor air (5R1C H_tr_w + H_tr_op without the ground floor)
    + infiltration + full mechanical airflow after heat recovery."""
    par = zone_model.parameters(project, zone)
    h = par.H_tr_w + par.H_tr_op - zone_model.ground_W_K(project, zone)[0] + zone.infiltration_ach * zone.volume_m3 * zone_model.RHO_CP_WH_M3K
    mv = zone.systems.ventilation
    if mv is not None:
        h += mv.airflow_m3_h_m2 * zone.net_floor_area_m2 * (1 - mv.heat_recovery_efficiency) * zone_model.RHO_CP_WH_M3K
    return h


def heating_design_load_W(project: Project, zone: Zone, design_temperature_C: float) -> float:
    """Steady-state loss at the design temperature, without solar or internal gains;
    the ground floor loses to the annual mean outdoor temperature (EN 12831 style)."""
    h_g = zone_model.ground_W_K(project, zone)[0]
    ground = 0.0
    if h_g > 0:
        mean = zone_model.load_weather(project.weather.epw_path, project.run.calendar_year).data["dry_bulb_C"].mean()
        ground = h_g * max(0.0, zone.setpoints.heating_C - float(mean))
    return h_total_design_W_K(project, zone) * max(0.0, zone.setpoints.heating_C - design_temperature_C) + ground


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
    h = h_total_design_W_K(project, zone)
    return internal + solar + max(0.0, h * (design_temperature_C - zone.setpoints.cooling_C))


@lru_cache(maxsize=32)
def _design_conditions(epw_path: str) -> DesignConditions:
    return from_epw(epw_path)


def design_conditions(project: Project) -> DesignConditions:
    return _design_conditions(project.weather.epw_path)


# ---------------------------------------------------------------- unmet hours

def unmet_flags(hourly: pd.DataFrame, tolerance_K: float, control: str = "air") -> tuple[np.ndarray, np.ndarray]:
    """Occupied hours where the controlled temperature (air or operative) is more
    than ``tolerance_K`` outside the setpoint in force. Only these hours can be
    removed by more capacity."""
    occupied = hourly["sched_occupancy"].to_numpy() > 0
    t = hourly["theta_air" if control == "air" else "theta_op"].to_numpy(dtype=float)
    heat = occupied & (t < hourly["theta_H_set"].to_numpy() - tolerance_K)
    cool = occupied & (t > hourly["theta_C_set"].to_numpy() + tolerance_K)
    return heat, cool


def unmet_hours(hourly: pd.DataFrame, tolerance_K: float, control: str = "air") -> tuple[int, int]:
    h, c = unmet_flags(hourly, tolerance_K, control)
    return int(h.sum()), int(c.sum())


# ---------------------------------------------------------------- search

@dataclass
class ZoneSizing:
    zone: str
    heating_W: float
    cooling_W: float
    heating_design_load_W: float
    heating_design_temperature_C: float
    heating_limited_by: str            # "unmet_hours" | "design_load" | "plateau" | "user"
    unmet_hours_heating: int
    unmet_hours_cooling: int
    trials: list[dict] = field(default_factory=list)   # capacity vs unmet hours
    cooling_limited_by: str = "unmet_hours"            # "unmet_hours" | "plateau" | "user" | "no_cooling"

    @property
    def curve(self) -> pd.DataFrame:
        return pd.DataFrame(self.trials)


def size_zone(project: Project, zone: Zone) -> ZoneSizing:
    from . import electricity

    st = project.sizing
    dc = design_conditions(project)
    t_heat = st.heating_design_temperature_C if st.heating_design_temperature_C is not None else dc.heating_dry_bulb_C
    floor_h = heating_design_load_W(project, zone, t_heat)
    user = zone.systems.capacity
    cooling_wanted = zone.systems.has_cooling

    trials: list[dict] = []

    def simulate(cap_h: float, cap_c: float) -> tuple[int, int]:
        zr = electricity.simulate_zone(project, zone, (cap_h, cap_c))
        uh, uc = unmet_hours(zr.hourly, st.tolerance_K, zone.setpoints.control)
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

    # unmet-hour targets; raised to the plateau if more capacity stops helping
    target = {"h": st.unmet_hours_heating, "c": st.unmet_hours_cooling}
    plateau = {"h": False, "c": False}
    ok_h = lambda u: u <= target["h"]  # noqa: E731
    ok_c = lambda u: u <= target["c"]  # noqa: E731

    # 1. grow upper bounds until they meet the limits (or stop improving)
    uh, uc = simulate(cap_h, cap_c)
    for _ in range(6):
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
        prev = (uh, uc)
        uh, uc = simulate(cap_h, cap_c)
        for key, grew, before, after in (("h", grow_h, prev[0], uh), ("c", grow_c, prev[1], uc)):
            if grew and before - after < PLATEAU_H:
                target[key] = after + PLATEAU_H
                plateau[key] = True
                if key == "h":
                    lo_h = floor_h if search_h else 0.0
                else:
                    lo_c = 0.0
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
        # the search starts at the design load; if every tried capacity met the
        # limit, check the design load itself: then it, not unmet hours, decides
        heat = max(hi_h, floor_h)
        limited = "plateau" if plateau["h"] else "unmet_hours"
        if lo_h <= floor_h and floor_h > 0 and len(trials) < st.max_runs + 1:
            uh_floor, _ = simulate(floor_h, hi_c if search_c else fixed_c)
            if ok_h(uh_floor):
                heat, limited, best["h"] = floor_h, "design_load", (floor_h, uh_floor)
    else:
        heat, limited = fixed_h, "user"
    cool = hi_c if search_c else fixed_c
    if search_c:
        cool_limited = "plateau" if plateau["c"] else "unmet_hours"
    else:
        cool_limited = "user" if user.cooling_W is not None else "no_cooling"

    return ZoneSizing(
        zone=zone.name, heating_W=float(heat), cooling_W=float(cool),
        heating_design_load_W=float(floor_h), heating_design_temperature_C=float(t_heat),
        heating_limited_by=limited,
        unmet_hours_heating=int(best["h"][1]) if search_h else -1,
        unmet_hours_cooling=int(best["c"][1]) if search_c else -1,
        trials=trials, cooling_limited_by=cool_limited,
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
    return c.heating_W is None or (c.cooling_W is None and zone.systems.has_cooling)


def size(project: Project) -> Sizing:
    """Size every zone of ``project`` (zones with both capacities given are kept)."""
    zones = {}
    for z in project.zones:
        if needs_sizing(z):
            zones[z.name] = size_zone(project, z)
        else:
            c = z.systems.capacity
            zones[z.name] = ZoneSizing(z.name, c.heating_W, c.cooling_W if c.cooling_W is not None else 0.0,
                                       math.nan, math.nan, "user", -1, -1)
    return Sizing(project.name, zones, design_conditions(project))
