"""FENNEC input model.

One project = one site + weather + a list of thermally uncoupled zones.
All field names carry their unit. Every model validates on construction, so
an invalid case fails before any simulation starts.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _check_24(values: list[float], name: str) -> list[float]:
    if len(values) != 24:
        raise ValueError(f"{name} needs 24 hourly values, got {len(values)}")
    if any(v < 0 or v > 1 for v in values):
        raise ValueError(f"{name} values must be between 0 and 1")
    return values


# --------------------------------------------------------------------------
# Schedules and use profiles
# --------------------------------------------------------------------------

class DayProfile(_Base):
    """24 hourly fractions (hour 0 = 00:00-01:00) for two day types.

    ``weekend`` is applied on Saturdays, Sundays and public holidays of
    ``site.country``. (pyBuildingEnergy supports two day types only.)
    """

    weekday: list[float]
    weekend: list[float]

    @field_validator("weekday", "weekend")
    @classmethod
    def _len24(cls, v, info):
        return _check_24(v, info.field_name)


class UseProfile(_Base):
    """Occupancy, internal loads and operating schedules of a zone."""

    name: str
    building_type_class: str = Field(
        "Office",
        description="pyBuildingEnergy / EN 16798-1 use class; only a fallback, "
        "all loads below override it.",
    )
    occupant_density_m2_per_person: float = Field(gt=0)
    sensible_gain_W_per_person: float = Field(ge=0)
    lighting_W_m2: float = Field(ge=0)
    equipment_W_m2: float = Field(ge=0)
    occupancy: DayProfile
    lighting: DayProfile
    equipment: DayProfile
    heating: DayProfile = Field(description="1 = heating setpoint, 0 = setback")
    cooling: DayProfile = Field(description="1 = cooling setpoint, 0 = setback")
    ventilation: DayProfile = Field(description="fraction of design mechanical airflow")

    @property
    def occupant_gain_W_m2(self) -> float:
        return self.sensible_gain_W_per_person / self.occupant_density_m2_per_person


# --------------------------------------------------------------------------
# Constructions and surfaces
# --------------------------------------------------------------------------

MassPosition = Literal["inside", "outside", "inside_and_outside", "distributed", "middle"]


class OpaqueConstruction(_Base):
    name: str
    u_W_m2K: float = Field(gt=0)
    areal_heat_capacity_J_m2K: float = Field(gt=0)
    solar_absorptance: float = Field(0.6, ge=0, le=1)
    mass_position: MassPosition = "inside"


class WindowConstruction(_Base):
    name: str
    u_W_m2K: float = Field(gt=0, description="whole window U_w incl. frame")
    g_value: float = Field(gt=0, le=1, description="glazing g-value at normal incidence")
    frame_fraction: float = Field(0.25, ge=0, lt=1)


class Window(_Base):
    construction: str
    area_m2: float = Field(gt=0, description="incl. frame")
    height_m: float | None = Field(None, gt=0)
    width_m: float | None = Field(None, gt=0)


Boundary = Literal["outdoors", "ground", "adiabatic"]


class Surface(_Base):
    name: str
    construction: str
    area_m2: float = Field(gt=0, description="gross area incl. windows")
    azimuth_deg: float = Field(0.0, ge=0, lt=360, description="0 = N, 90 = E")
    tilt_deg: float = Field(90.0, ge=0, le=180, description="0 = roof (up), 90 = wall, 180 = floor (down)")
    boundary: Boundary = "outdoors"
    windows: list[Window] = Field(default_factory=list)

    @model_validator(mode="after")
    def _windows_fit(self):
        if self.windows and self.boundary != "outdoors":
            raise ValueError(f"surface {self.name}: windows only on 'outdoors' surfaces")
        win = sum(w.area_m2 for w in self.windows)
        if win >= self.area_m2:
            raise ValueError(
                f"surface {self.name}: window area {win:.2f} m2 >= gross area {self.area_m2:.2f} m2"
            )
        return self

    @property
    def window_area_m2(self) -> float:
        return sum(w.area_m2 for w in self.windows)

    @property
    def opaque_area_m2(self) -> float:
        return self.area_m2 - self.window_area_m2


# --------------------------------------------------------------------------
# Systems
# --------------------------------------------------------------------------

class Setpoints(_Base):
    heating_C: float = 20.0
    heating_setback_C: float = 16.0
    cooling_C: float = 26.0
    cooling_setback_C: float = 30.0

    @model_validator(mode="after")
    def _order(self):
        if not (self.heating_setback_C <= self.heating_C < self.cooling_C <= self.cooling_setback_C):
            raise ValueError("need heating_setback <= heating < cooling <= cooling_setback")
        return self


class MechanicalVentilation(_Base):
    """Balanced air handling unit (EN 16798-5-1 in pyBuildingEnergy)."""

    airflow_m3_h_m2: float = Field(gt=0, description="design outdoor airflow per m2 floor")
    heat_recovery_efficiency: float = Field(0.75, ge=0, lt=1)
    supply_temperature_C: float = Field(19.0, description="fixed supply setpoint after coils")
    cooling_coil: bool = False
    supply_fan_W_per_m3_s: float = Field(1200.0, ge=0)
    extract_fan_W_per_m3_s: float = Field(900.0, ge=0)


class HeatPump(_Base):
    """Reversible heat pump (EN 15316-4-2 in pyBuildingEnergy).

    Performance maps default to pyBuildingEnergy's reference example maps
    (illustrative values, not product data). Capacities are scaled to the
    zone's peak load times ``sizing_margin``.
    """

    source_type: Literal["air", "ground"] = "air"
    heating_performance_map: list[dict] | None = None
    cooling_performance_map: list[dict] | None = None
    cooling: bool = True
    sizing_margin: float = Field(1.1, gt=0)
    design_outdoor_temperature_C: float | None = Field(
        None, description="defaults to the heating design temperature (99.6 % from the weather file)"
    )
    heating_sink_temp_at_design_C: float = 35.0
    heating_sink_temp_at_cutoff_C: float = 25.0
    heating_cutoff_temperature_C: float = 15.0
    cooling_sink_temperature_C: float = 18.0
    bin_width_C: float = Field(1.0, gt=0)
    extra: dict = Field(default_factory=dict, description="passed through to pyBuildingEnergy")


class Capacity(_Base):
    """Maximum heating/cooling power delivered to the zone [W].

    Leave empty to let FENNEC size it (``fennec.sizing``): the smallest
    capacity that keeps occupied unmet hours within ``project.sizing``.
    Unlimited capacity is not an option: with operative-temperature control it
    produces single-hour spikes of several hundred W/m2.
    """

    heating_W: float | None = Field(None, ge=0)
    cooling_W: float | None = Field(None, ge=0)


class Systems(_Base):
    heat_pump: HeatPump = Field(default_factory=HeatPump)
    ventilation: MechanicalVentilation | None = None
    capacity: Capacity = Field(default_factory=Capacity)


# --------------------------------------------------------------------------
# Zone and project
# --------------------------------------------------------------------------

class Zone(_Base):
    name: str
    net_floor_area_m2: float = Field(gt=0)
    volume_m3: float = Field(gt=0)
    use_profile: str
    setpoints: Setpoints = Field(default_factory=Setpoints)
    infiltration_ach: float = Field(0.2, ge=0)
    thermal_bridges_W_K: float = Field(0.0, ge=0)
    ground_exposed_perimeter_m: float | None = Field(
        None, gt=0, description="needed when a surface has boundary 'ground'"
    )
    surfaces: list[Surface]
    systems: Systems = Field(default_factory=Systems)

    @model_validator(mode="after")
    def _checks(self):
        names = [s.name for s in self.surfaces]
        if len(set(names)) != len(names):
            raise ValueError(f"zone {self.name}: surface names must be unique")
        if any(s.boundary == "ground" for s in self.surfaces) and self.ground_exposed_perimeter_m is None:
            raise ValueError(f"zone {self.name}: ground surface needs ground_exposed_perimeter_m")
        return self

    @property
    def height_m(self) -> float:
        return self.volume_m3 / self.net_floor_area_m2


class Site(_Base):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    country: str = Field(
        min_length=2, max_length=2,
        description="ISO 3166-1 alpha-2, sets the public-holiday calendar",
    )


class Weather(_Base):
    epw_path: str


class SizingSettings(_Base):
    """Capacity sizing: smallest capacity meeting an unmet-hours limit.

    Default follows ASHRAE 90.1 (300 occupied unmet hours a year), split
    equally between heating and cooling. An hour is unmet when the operative
    temperature is more than ``tolerance_K`` outside the setpoint in force.
    """

    unmet_hours_heating: float = Field(150, ge=0)
    unmet_hours_cooling: float = Field(150, ge=0)
    tolerance_K: float = Field(1.0, gt=0)
    relative_precision: float = Field(0.05, gt=0, lt=0.5)
    heating_design_temperature_C: float | None = Field(
        None, description="overrides the 99.6 % value computed from the weather file"
    )
    max_runs: int = Field(14, ge=3)


class RunSettings(_Base):
    calendar_year: int = Field(
        2025,
        description="year whose weekdays and holidays are used; results are indexed by its "
        "dates. The weather file supplies the hour-by-hour weather in file order.",
    )

    @field_validator("calendar_year")
    @classmethod
    def _not_leap(cls, v):
        if v % 4 == 0 and (v % 100 != 0 or v % 400 == 0):
            raise ValueError(f"calendar_year {v} is a leap year; use a non-leap year (8760 h)")
        return v


class Project(_Base):
    name: str
    site: Site
    weather: Weather
    run: RunSettings = Field(default_factory=RunSettings)
    sizing: SizingSettings = Field(default_factory=SizingSettings)
    opaque_constructions: list[OpaqueConstruction]
    window_constructions: list[WindowConstruction] = Field(default_factory=list)
    use_profiles: list[UseProfile]
    zones: list[Zone] = Field(min_length=1)

    @model_validator(mode="after")
    def _references(self):
        opq = {c.name for c in self.opaque_constructions}
        win = {c.name for c in self.window_constructions}
        use = {u.name for u in self.use_profiles}
        zones = [z.name for z in self.zones]
        if len(set(zones)) != len(zones):
            raise ValueError("zone names must be unique")
        for z in self.zones:
            if z.use_profile not in use:
                raise ValueError(f"zone {z.name}: unknown use_profile '{z.use_profile}'")
            for s in z.surfaces:
                if s.construction not in opq:
                    raise ValueError(f"surface {s.name}: unknown opaque construction '{s.construction}'")
                for w in s.windows:
                    if w.construction not in win:
                        raise ValueError(f"surface {s.name}: unknown window construction '{w.construction}'")
        return self

    # lookups
    def opaque(self, name: str) -> OpaqueConstruction:
        return next(c for c in self.opaque_constructions if c.name == name)

    def window(self, name: str) -> WindowConstruction:
        return next(c for c in self.window_constructions if c.name == name)

    def use(self, name: str) -> UseProfile:
        return next(u for u in self.use_profiles if u.name == name)
