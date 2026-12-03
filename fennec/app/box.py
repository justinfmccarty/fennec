"""Box building: a handful of inputs -> a FENNEC project (one zone).

The web app asks for a rectangular building (length x width x floors), window
ratios per facade, U-values (or a preset), a use profile, the systems and the
operating hours, and builds the full input model from them. Everything this
module assumes is listed in ``ASSUMPTIONS`` and shown in the app.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .. import profiles
from ..model import Project, UseProfile

# Typical envelope values (W/m2K, g-value). Teaching presets, not code compliance checks: edit them.
ENVELOPE_PRESETS: dict[str, dict] = {
    "passive_house": dict(label="Passive house", wall=0.12, roof=0.10, floor=0.15, window=0.80, g=0.50),
    "new_build": dict(label="New build, well insulated", wall=0.17, roof=0.17, floor=0.25, window=1.00, g=0.50),
    "doe_office_5b": dict(label="DOE medium office, ASHRAE 90.1-2019, climate zone 5B", wall=0.312, roof=0.182,
                          floor=0.44, window=2.045, g=0.381),
    "existing_1970s": dict(label="Existing 1970s, uninsulated", wall=1.20, roof=1.00, floor=1.20, window=2.80, g=0.75),
}

# Thermal mass: internal areal heat capacity kappa (J/m2K, room side) of
# (external walls and roof, floor slabs/ceilings). FENNEC assumptions after the
# ISO 13790 Table 12 classes; edit in the JSON model for a specific construction.
MASS_CLASSES: dict[str, tuple[float, float]] = {
    "light": (20_000, 30_000),      # timber or steel frame, raised floors, suspended ceilings
    "medium": (40_000, 80_000),     # masonry, concrete slab with screed and suspended ceiling
    "heavy": (80_000, 150_000),     # exposed concrete slabs and masonry
}

ASSUMPTIONS = [
    "One zone for the whole building, or four facade zones (depth as set) and a core, each spanning all "
    "floors; zones exchange no heat; floors between storeys add thermal mass only.",
    "Perimeter/core: whole-building infiltration enters through the facade zones; the core's ground floor "
    "has almost no exposed perimeter.",
    "Volume = floor area x floor-to-floor height.",
    "Ground floor on grade (ISO 13370, exposed perimeter = building perimeter) unless 'raised' is chosen.",
    "Windows: frame fraction 25 %, no external obstruction unless a shading factor is given.",
    "Thermal mass classes: light / medium / heavy = 20/30, 40/80, 80/150 kJ/m2K (walls and roof / slabs).",
    "Envelope presets are typical values for teaching, not compliance values.",
]

HeatingType = Literal["heat_pump_air", "heat_pump_ground", "gas_boiler", "district_heating", "direct_electric"]
CoolingType = Literal["chiller_air", "chiller_water", "district_cooling", "none"]


class Hours(BaseModel):
    """HVAC operating hours (occupied mode); outside them the setback applies."""

    model_config = ConfigDict(extra="forbid")
    weekday_start: int = Field(7, ge=0, le=23)
    weekday_end: int = Field(19, ge=1, le=24)
    saturday: bool = False
    saturday_start: int = Field(8, ge=0, le=23)
    saturday_end: int = Field(14, ge=1, le=24)
    sunday: bool = False

    @model_validator(mode="after")
    def _order(self):
        if self.weekday_end <= self.weekday_start or (self.saturday and self.saturday_end <= self.saturday_start):
            raise ValueError("operating hours: end must be after start")
        return self


class BoxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field("box", min_length=1, max_length=80)
    # site and weather
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    country: str = Field(min_length=2, max_length=2)
    subdivision: str | None = None
    epw_path: str
    calendar_year: int = 2025
    # geometry
    length_m: float = Field(30.0, gt=1, le=500, description="facades facing north/south (before rotation)")
    width_m: float = Field(15.0, gt=1, le=500, description="facades facing east/west (before rotation)")
    floors: int = Field(3, ge=1, le=60)
    floor_height_m: float = Field(3.5, ge=2.2, le=10)
    rotation_deg: float = Field(0.0, ge=-180, le=180, description="clockwise; 0 = long facades face N and S")
    wwr: dict[Literal["N", "E", "S", "W"], float] = Field(
        default_factory=lambda: {"N": 0.4, "E": 0.4, "S": 0.4, "W": 0.4})
    shading_factor: float = Field(1.0, gt=0, le=1, description="fixed shading F_sh,ob for all windows")
    blinds: bool = Field(False, description="movable blinds closed above 200 W/m2, g with blinds 0.15")
    ground: Literal["on_grade", "raised"] = "on_grade"
    zoning: Literal["single", "perimeter_core"] = "single"
    perimeter_depth_m: float = Field(4.5, ge=2, le=10, description="depth of the facade zones")
    # envelope
    u_wall: float = Field(0.17, gt=0)
    u_roof: float = Field(0.17, gt=0)
    u_floor: float = Field(0.25, gt=0)
    u_window: float = Field(1.0, gt=0)
    g_window: float = Field(0.5, gt=0, le=1)
    mass: Literal["light", "medium", "heavy"] = "medium"
    infiltration_ach: float = Field(0.15, ge=0, le=5, description="while the HVAC runs")
    # use
    library: str = "CEA-CH"
    use_type: str = "OFFICE"
    hours: Hours | None = Field(None, description="None = the use profile's own HVAC hours")
    heating_C: float | None = None
    cooling_C: float | None = None
    # systems
    heating: HeatingType = "heat_pump_air"
    emitters: Literal["underfloor", "low_temperature_radiators", "radiators", "fan_coils"] = "underfloor"
    cooling: CoolingType = "chiller_air"
    air_system: Literal["dedicated_outdoor_air", "all_air"] = "dedicated_outdoor_air"
    ventilation_m3_h_m2: float | None = Field(None, ge=0, description="None = the use profile's rate")
    heat_recovery: float = Field(0.75, ge=0, lt=1)
    supply_airflow_m3_h_m2: float = Field(10.0, gt=0, description="all-air: design supply flow")
    minimum_flow_fraction: float = Field(0.3, gt=0, le=1, description="all-air VAV minimum")
    dhw: bool = True

    @model_validator(mode="after")
    def _check(self):
        for k, v in self.wwr.items():
            if not 0 <= v <= 0.9:
                raise ValueError(f"window-to-wall ratio {k} must be between 0 and 0.9")
        if self.zoning == "perimeter_core" and min(self.length_m, self.width_m) < 2 * self.perimeter_depth_m + 2:
            raise ValueError(f"perimeter/core zoning needs length and width of at least "
                             f"2 x perimeter depth + 2 m = {2 * self.perimeter_depth_m + 2:g} m")
        if self.heating_C is not None and self.cooling_C is not None and self.cooling_C <= self.heating_C:
            raise ValueError("cooling setpoint must be above the heating setpoint")
        return self


def _day(start: int, end: int) -> list[bool]:
    return [start <= h < end for h in range(24)]


def _zones(b: BoxInput, height: float, fp: float) -> list[dict]:
    """Surfaces per zone. Single: the whole box. Perimeter/core: four facade zones of
    depth d (trapezoids meeting at the corners) and a core, each spanning all floors."""
    base_az = {"N": 0.0, "E": 90.0, "S": 180.0, "W": 270.0}
    span = {"N": b.length_m, "S": b.length_m, "E": b.width_m, "W": b.width_m}
    win = dict(construction="window", fixed_shading_factor=b.shading_factor)
    if b.blinds:
        win["movable_shading"] = dict(g_value_with_shading=min(0.15, b.g_window), threshold_W_m2=200.0)

    def wall(f: str) -> dict:
        gross = span[f] * height
        s = dict(name=f"wall_{f}", construction="wall", area_m2=round(gross, 3),
                 azimuth_deg=(base_az[f] + b.rotation_deg) % 360, tilt_deg=90.0)
        if b.wwr[f] > 0:
            s["windows"] = [dict(win, area_m2=round(b.wwr[f] * gross, 3))]
        return s

    def horizontal(a: float) -> list[dict]:
        out = [dict(name="roof", construction="roof", area_m2=round(a, 3), tilt_deg=0.0)]
        if b.ground == "on_grade":
            out.append(dict(name="ground_floor", construction="floor", area_m2=round(a, 3), tilt_deg=180.0,
                            boundary="ground"))
        else:
            out.append(dict(name="exposed_floor", construction="floor", area_m2=round(a, 3), tilt_deg=180.0))
        if b.floors > 1:
            inner = round(a * (b.floors - 1), 3)
            out += [dict(name="slabs_top", construction="slab", area_m2=inner, tilt_deg=180.0, boundary="adiabatic"),
                    dict(name="slabs_underside", construction="slab", area_m2=inner, tilt_deg=0.0, boundary="adiabatic")]
        return out

    if b.zoning == "single":
        return [dict(name="building", area=fp * b.floors, facade=True, perimeter=2 * (b.length_m + b.width_m),
                     surfaces=[wall(f) for f in ("N", "E", "S", "W")] + horizontal(fp))]
    d = b.perimeter_depth_m
    out = []
    for f in ("N", "E", "S", "W"):
        a = d * (span[f] - d)                      # trapezoid: facade length x depth minus half of each corner
        out.append(dict(name=f"perimeter_{f}", area=a * b.floors, facade=True, perimeter=span[f],
                        surfaces=[wall(f)] + horizontal(a)))
    core = (b.length_m - 2 * d) * (b.width_m - 2 * d)
    # the core touches no facade: its ground floor loses heat only through the soil under the
    # perimeter zones, so its exposed perimeter is near zero (ISO 13370 then gives U close to 0)
    out.append(dict(name="core", area=core * b.floors, facade=False, perimeter=0.01,
                    surfaces=horizontal(core)))
    return out


def build(b: BoxInput) -> Project:
    lp = profiles.get(b.library, b.use_type)
    use = lp.use_profile
    if b.hours is not None:
        h = b.hours
        days = {"weekday": _day(h.weekday_start, h.weekday_end),
                "saturday": _day(h.saturday_start, h.saturday_end) if h.saturday else [False] * 24,
                "sunday": _day(h.weekday_start, h.weekday_end) if h.sunday else [False] * 24}
        on = {k: [1.0 if x else 0.0 for x in v] for k, v in days.items()}
        # outdoor air: while occupied and the HVAC runs, closed in the first HVAC hour (warm-up)
        vent = {k: [1.0 if on[k][i] and on[k][i - 1] and getattr(use.occupancy, k)[i] > 0 else 0.0
                    for i in range(24)] for k in on}
        use = UseProfile.model_validate({**use.model_dump(), "heating": on, "cooling": on, "ventilation": vent})
    sp = lp.setpoints.model_copy(update={k: v for k, v in (("heating_C", b.heating_C), ("cooling_C", b.cooling_C))
                                         if v is not None})
    sp = sp.model_copy(update={"heating_setback_C": min(sp.heating_setback_C, sp.heating_C),
                               "cooling_setback_C": max(sp.cooling_setback_C, sp.cooling_C)})

    k_ext, k_slab = MASS_CLASSES[b.mass]
    fp = b.length_m * b.width_m
    area = fp * b.floors
    height = b.floors * b.floor_height_m
    zones_geo = _zones(b, height, fp)
    facade_area = sum(z["area"] for z in zones_geo if z["facade"])
    heating = {"heat_pump_air": dict(type="heat_pump", source="air"),
               "heat_pump_ground": dict(type="heat_pump", source="ground"),
               "gas_boiler": dict(type="boiler", fuel="natural_gas"),
               "district_heating": dict(type="district_heating"),
               "direct_electric": dict(type="direct_electric")}[b.heating]
    cooling = {"chiller_air": dict(type="chiller", sink="air"), "chiller_water": dict(type="chiller", sink="water"),
               "district_cooling": dict(type="district_cooling"), "none": dict(type="none")}[b.cooling]
    v = lp.ventilation_airflow_m3_h_m2 if b.ventilation_m3_h_m2 is None else b.ventilation_m3_h_m2
    systems: dict = dict(heating=heating, cooling=cooling, emitters=dict(heating=b.emitters,
                         cooling="fan_coils" if b.air_system == "all_air" else "radiant"))
    if v > 0:
        systems["ventilation"] = dict(airflow_m3_h_m2=v, heat_recovery_efficiency=b.heat_recovery)
    if b.air_system == "all_air":
        if v <= 0:
            raise ValueError("an all-air system needs an outdoor airflow above 0")
        systems["air"] = dict(type="all_air", supply_airflow_m3_h_m2=b.supply_airflow_m3_h_m2,
                              minimum_flow_fraction=b.minimum_flow_fraction,
                              supply_air_reset=(10.0, 15.6, 21.1, 12.8))
    if not b.dhw:
        use = UseProfile.model_validate({**use.model_dump(), "dhw_L_per_person_day": 0.0})
    if b.cooling == "none":
        sp = sp.model_copy(update={"max_relative_humidity_pct": None})

    return Project.model_validate(dict(
        name=b.name,
        site=dict(latitude=b.latitude, longitude=b.longitude, country=b.country.upper(), subdivision=b.subdivision),
        weather=dict(epw_path=b.epw_path), run=dict(calendar_year=b.calendar_year),
        opaque_constructions=[
            dict(name="wall", u_W_m2K=b.u_wall, areal_heat_capacity_J_m2K=k_ext),
            dict(name="roof", u_W_m2K=b.u_roof, areal_heat_capacity_J_m2K=k_ext),
            dict(name="floor", u_W_m2K=b.u_floor, areal_heat_capacity_J_m2K=k_slab),
            dict(name="slab", u_W_m2K=1.0, areal_heat_capacity_J_m2K=k_slab)],
        window_constructions=[dict(name="window", u_W_m2K=b.u_window, g_value=b.g_window, frame_fraction=0.25)],
        use_profiles=[use],
        zones=[dict(name=z["name"], net_floor_area_m2=z["area"], volume_m3=z["area"] * b.floor_height_m,
                    use_profile=use.name, setpoints=sp,
                    # whole-building infiltration (on the total volume) enters through the facade zones
                    infiltration_ach=round(b.infiltration_ach * area / facade_area, 4) if z["facade"] else 0.0,
                    ground_exposed_perimeter_m=z["perimeter"] if b.ground == "on_grade" else None,
                    surfaces=z["surfaces"], systems=systems) for z in zones_geo],
    ))
