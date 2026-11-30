"""Rule-of-thumb design loads, used when the user gives no capacities.

These are simple steady-state estimates for pre-design, not EN 12831 or
cooling-load calculations. Override them with your own sizing when known.

Heating:  reheat_factor x (H_tr + H_ve) x (heating setpoint - design outdoor)
Cooling:  peak internal gains + peak solar through windows
          + max(0, (H_tr + H_ve) x (design outdoor - cooling setpoint))

H_tr includes outdoor surfaces, thermal bridges and ground surfaces (x 0.5).
H_ve includes infiltration and mechanical ventilation after heat recovery.
Peak solar irradiance on the window plane: 700 W/m2 vertical, 900 W/m2
horizontal, interpolated by tilt.
"""

from __future__ import annotations

import math

from .model import Project, Zone

RHO_CP_WH_M3K = 1.2 * 1005 / 3600  # air, Wh/(m3 K)
GROUND_FACTOR = 0.5


def h_transmission_W_K(project: Project, zone: Zone) -> float:
    h = zone.thermal_bridges_W_K
    for s in zone.surfaces:
        if s.boundary == "adiabatic":
            continue
        f = GROUND_FACTOR if s.boundary == "ground" else 1.0
        h += f * project.opaque(s.construction).u_W_m2K * s.opaque_area_m2
        h += sum(project.window(w.construction).u_W_m2K * w.area_m2 for w in s.windows)
    return h


def h_ventilation_W_K(zone: Zone) -> float:
    h = zone.infiltration_ach * zone.volume_m3 * RHO_CP_WH_M3K
    mv = zone.systems.ventilation
    if mv is not None:
        h += mv.airflow_m3_h_m2 * zone.net_floor_area_m2 * (1 - mv.heat_recovery_efficiency) * RHO_CP_WH_M3K
    return h


def _peak_irradiance(tilt_deg: float) -> float:
    w = abs(math.cos(math.radians(tilt_deg)))
    return 700.0 * (1 - w) + 900.0 * w


def design_loads(project: Project, zone: Zone) -> dict:
    cap = zone.systems.capacity
    sp = zone.setpoints
    h = h_transmission_W_K(project, zone) + h_ventilation_W_K(zone)
    use = project.use(zone.use_profile)
    a = zone.net_floor_area_m2

    heat = cap.heating_reheat_factor * h * max(0.0, sp.heating_C - cap.design_outdoor_heating_C)
    internal = a * (
        use.occupant_gain_W_m2 * max(use.occupancy.weekday + use.occupancy.weekend)
        + use.lighting_W_m2 * max(use.lighting.weekday + use.lighting.weekend)
        + use.equipment_W_m2 * max(use.equipment.weekday + use.equipment.weekend)
    )
    solar = 0.0
    for s in zone.surfaces:
        for w in s.windows:
            wc = project.window(w.construction)
            solar += w.area_m2 * (1 - wc.frame_fraction) * wc.g_value * _peak_irradiance(s.tilt_deg)
    cool = internal + solar + max(0.0, h * (cap.design_outdoor_cooling_C - sp.cooling_C))
    return {
        "H_W_K": h,
        "heating_W": cap.heating_W or heat,
        "cooling_W": cap.cooling_W or cool,
        "heating_source": "user" if cap.heating_W else "rule_of_thumb",
        "cooling_source": "user" if cap.cooling_W else "rule_of_thumb",
    }
