"""FENNEC input model.

One project = one site + weather + a list of thermally uncoupled zones.
All field names carry their unit. Every model validates on construction, so
an invalid case fails before any simulation starts.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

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
    """24 hourly fractions (hour 0 = 00:00-01:00) per day type.

    ``sunday`` also applies on public holidays of ``site.country``.
    ``saturday`` defaults to ``sunday`` when omitted.
    """

    weekday: list[float]
    saturday: list[float] | None = None
    sunday: list[float]

    @field_validator("weekday", "saturday", "sunday")
    @classmethod
    def _len24(cls, v, info):
        return v if v is None else _check_24(v, info.field_name)

    def day(self, kind: str) -> list[float]:
        if kind == "saturday":
            return self.saturday if self.saturday is not None else self.sunday
        return getattr(self, kind)


class UseProfile(_Base):
    """Occupancy, internal loads and operating schedules of a zone."""

    name: str
    source: str = Field("", description="where the values come from")
    occupant_density_m2_per_person: float = Field(gt=0)
    sensible_gain_W_per_person: float = Field(ge=0)
    latent_gain_W_per_person: float = Field(
        45.0, ge=0, description="moisture released per person as latent heat; 45 W = seated, very light "
        "work (ASHRAE Handbook - Fundamentals, ch. 18)"
    )
    lighting_W_m2: float = Field(ge=0)
    equipment_W_m2: float = Field(ge=0)
    occupancy: DayProfile
    lighting: DayProfile
    equipment: DayProfile
    heating: DayProfile = Field(description="1 = heating setpoint, 0 = setback")
    cooling: DayProfile = Field(description="1 = cooling setpoint, 0 = setback")
    ventilation: DayProfile = Field(description="fraction of design mechanical airflow")
    dhw_L_per_person_day: float = Field(
        0.0, ge=0, description="domestic hot water drawn per nominal occupant on a fully occupied day"
    )

    @property
    def occupant_gain_W_m2(self) -> float:
        return self.sensible_gain_W_per_person / self.occupant_density_m2_per_person


# --------------------------------------------------------------------------
# Constructions and surfaces
# --------------------------------------------------------------------------

class OpaqueConstruction(_Base):
    name: str
    u_W_m2K: float = Field(gt=0)
    areal_heat_capacity_J_m2K: float = Field(
        gt=0, description="internal areal heat capacity kappa_m (ISO 13790 / ISO 13786), room side"
    )
    solar_absorptance: float = Field(0.6, ge=0, le=1)


class WindowConstruction(_Base):
    name: str
    u_W_m2K: float = Field(gt=0, description="whole window U_w incl. frame")
    g_value: float = Field(gt=0, le=1, description="glazing g-value at normal incidence")
    frame_fraction: float = Field(0.25, ge=0, lt=1)


class MovableShading(_Base):
    """Blind or screen closed when the irradiance on the window exceeds a threshold."""

    g_value_with_shading: float = Field(gt=0, le=1, description="total g of glazing + shading")
    threshold_W_m2: float = Field(200.0, ge=0)


class Window(_Base):
    construction: str
    area_m2: float = Field(gt=0, description="incl. frame")
    fixed_shading_factor: float = Field(1.0, gt=0, le=1, description="overhangs, fins, horizon (F_sh,ob)")
    movable_shading: MovableShading | None = None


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
    """Setpoints and the temperature they apply to.

    ``control`` = "air" (ISO 13790 default) or "operative" (0.3 air + 0.7
    surface node). Unmet hours are counted on the same temperature.
    """

    control: Literal["air", "operative"] = "air"
    heating_C: float = 20.0
    heating_setback_C: float = 16.0
    cooling_C: float = 26.0
    cooling_setback_C: float = 30.0
    max_relative_humidity_pct: float | None = Field(
        60.0, gt=0, le=100,
        description="upper humidity limit at the cooling setpoint in force; the cooling system removes "
        "the moisture above it (latent load). None = no dehumidification",
    )

    @model_validator(mode="after")
    def _order(self):
        if not (self.heating_setback_C <= self.heating_C < self.cooling_C <= self.cooling_setback_C):
            raise ValueError("need heating_setback <= heating < cooling <= cooling_setback")
        return self


class MechanicalVentilation(_Base):
    """Balanced mechanical ventilation with heat recovery.

    Airflow follows the use profile's ventilation schedule. With
    ``summer_bypass``, heat recovery is off when the outdoor air is warmer
    than the heating setpoint (no recovery wanted then).
    """

    airflow_m3_h_m2: float = Field(gt=0, description="design outdoor airflow per m2 floor")
    heat_recovery_efficiency: float = Field(0.75, ge=0, lt=1)
    summer_bypass: bool = True
    supply_fan_W_per_m3_s: float = Field(1200.0, ge=0)
    extract_fan_W_per_m3_s: float = Field(900.0, ge=0)


# Rated performance defaults: EU Ecolabel minimum COP / EER for heat pumps
# (Commission Decision 2007/742/EC, criteria 1 and 2; tested to EN 14511).
# These are minimum requirements from 2007, i.e. conservative for current products.
RATED_HEATING = {  # source: (COP, source temperature C, flow temperature C)
    "air": (3.1, 2.0, 35.0),      # air/water, A2/W35
    "ground": (4.3, 0.0, 35.0),   # brine/water, B0/W35
    "water": (5.1, 10.0, 35.0),   # water/water, W10/W35
}
RATED_COOLING = {  # sink: (EER, sink temperature C, supply temperature C)
    "air": (2.2, 35.0, 18.0),     # air/water, A35/W18
    "ground": (3.0, 30.0, 18.0),  # brine/water, brine 30 -> 35, W18
    "water": (3.2, 30.0, 18.0),   # water/water, 30 -> 35, W18
}

# Emitter presets (FENNEC assumptions, typical design values; override as needed):
# heating flow temperature at the design outdoor temperature and at mild weather.
HEATING_EMITTERS = {
    "underfloor": (35.0, 25.0),
    "low_temperature_radiators": (45.0, 30.0),
    "radiators": (55.0, 35.0),
    "fan_coils": (45.0, 30.0),
}
COOLING_EMITTERS = {"radiant": 18.0, "fan_coils": 7.0}  # supply temperature


class Emitters(_Base):
    """Heat emitters set the water temperatures the generator must deliver,
    which drive heat pump efficiency (the temperature lift)."""

    heating: Literal["underfloor", "low_temperature_radiators", "radiators", "fan_coils"] = "underfloor"
    heating_flow_at_design_C: float | None = Field(None, description="override the preset")
    heating_flow_at_mild_C: float | None = Field(None, description="override the preset")
    mild_outdoor_C: float = Field(15.0, description="outdoor temperature of the mild-weather flow temperature")
    cooling: Literal["radiant", "fan_coils"] = "radiant"
    cooling_supply_C: float | None = Field(None, description="override the preset")

    def heating_flow(self) -> tuple[float, float]:
        d, m = HEATING_EMITTERS[self.heating]
        return (self.heating_flow_at_design_C if self.heating_flow_at_design_C is not None else d,
                self.heating_flow_at_mild_C if self.heating_flow_at_mild_C is not None else m)

    def cooling_supply(self) -> float:
        return self.cooling_supply_C if self.cooling_supply_C is not None else COOLING_EMITTERS[self.cooling]


class HeatPump(_Base):
    """Electric heat pump for heating.

    COP(t) = eta x T_hot / (T_hot - T_cold) [K], with T_hot = flow + approach
    and T_cold = source - approach. eta is fixed by one rating point:
    eta = rated_cop / Carnot COP at (rated_source_C, rated_flow_C).
    Defaults: EU Ecolabel minimum COP for the source type (see RATED_HEATING).
    """

    type: Literal["heat_pump"] = "heat_pump"
    source: Literal["air", "ground", "water"] = "air"
    rated_cop: float | None = Field(None, gt=1)
    rated_source_C: float | None = None
    rated_flow_C: float | None = None
    source_temperature_C: float | None = Field(
        None, description="ground/water source temperature in operation; default: the rating condition"
    )
    approach_K: float = Field(5.0, ge=0)
    max_cop: float = Field(8.0, gt=1)
    defrost: bool = Field(False, description="air source only: reduce COP in frosting conditions")
    defrost_cop_reduction: float = Field(
        0.5, ge=0, description="absolute COP reduction; REHVA reports 0.3-1.0 depending on the defrost control"
    )

    def rating(self) -> tuple[float, float, float]:
        cop, src, flow = RATED_HEATING[self.source]
        return (self.rated_cop or cop,
                self.rated_source_C if self.rated_source_C is not None else src,
                self.rated_flow_C if self.rated_flow_C is not None else flow)


Fuel = Literal["natural_gas", "oil", "biomass", "biogas", "hydrogen"]


class Boiler(_Base):
    type: Literal["boiler"] = "boiler"
    fuel: Fuel = "natural_gas"
    efficiency: float = Field(0.95, gt=0, le=1.1, description="seasonal, on the fuel's net calorific value")


class DistrictHeating(_Base):
    type: Literal["district_heating"] = "district_heating"
    efficiency: float = Field(1.0, gt=0, le=1, description="substation")


class DirectElectric(_Base):
    type: Literal["direct_electric"] = "direct_electric"
    efficiency: float = Field(1.0, gt=0, le=1)


class Chiller(_Base):
    """Electric chiller or reversible heat pump in cooling mode.

    EER(t) = eta x T_cold / (T_sink - T_cold) [K], with T_cold = supply - approach
    and T_sink = sink + approach. eta from one rating point; defaults: EU
    Ecolabel minimum EER for the sink type (see RATED_COOLING).
    """

    type: Literal["chiller"] = "chiller"
    sink: Literal["air", "ground", "water"] = "air"
    rated_eer: float | None = Field(None, gt=0)
    rated_sink_C: float | None = None
    rated_supply_C: float | None = None
    sink_temperature_C: float | None = Field(
        None, description="ground/water sink temperature in operation; default: the rating condition"
    )
    approach_K: float = Field(5.0, ge=0)
    max_eer: float = Field(8.0, gt=0)
    direct_expansion: bool = Field(False, description="refrigerant to the air-handler coil: no chilled-water pumps")

    def rating(self) -> tuple[float, float, float]:
        eer, sink, sup = RATED_COOLING[self.sink]
        return (self.rated_eer or eer,
                self.rated_sink_C if self.rated_sink_C is not None else sink,
                self.rated_supply_C if self.rated_supply_C is not None else sup)


class DistrictCooling(_Base):
    type: Literal["district_cooling"] = "district_cooling"
    efficiency: float = Field(1.0, gt=0, le=1)


class NoCooling(_Base):
    type: Literal["none"] = "none"


HeatingSystem = Annotated[Union[HeatPump, Boiler, DistrictHeating, DirectElectric], Field(discriminator="type")]
CoolingSystem = Annotated[Union[Chiller, DistrictCooling, NoCooling], Field(discriminator="type")]


class Capacity(_Base):
    """Maximum heating/cooling power delivered to the zone [W].

    Leave empty to let FENNEC size it (``fennec.sizing``): the smallest
    capacity that keeps occupied unmet hours within ``project.sizing``.
    Unlimited capacity is not an option: with operative-temperature control it
    produces single-hour spikes of several hundred W/m2.
    """

    heating_W: float | None = Field(None, ge=0)
    cooling_W: float | None = Field(None, ge=0)


class DomesticHotWater(_Base):
    """Domestic hot water (DHW) heating.

    Daily volume = nominal occupants (floor area / occupant density) x the use
    profile's litres per person and day x that day's occupancy relative to a
    full weekday; draws follow the hourly occupancy. Useful heat = volume x
    c_p x (hot - cold); storage and distribution losses add
    ``loss_fraction`` of it (FENNEC default, order of magnitude of
    EN 15316-3 values for buildings with circulation).
    """

    generator: HeatingSystem | None = Field(None, description="None = the space-heating generator")
    hot_water_C: float = Field(55.0, gt=0)
    cold_water_C: float | None = Field(None, description="None = annual mean outdoor temperature")
    loss_fraction: float = Field(0.3, ge=0)


class Auxiliary(_Base):
    """Auxiliary electricity (FENNEC defaults, order of magnitude; set to suit).

    * Pumps: fraction of the heat/cold delivered by hydronic generators
      (heat pumps, chillers, boilers, district heat/cold).
    * Heat rejection (cooling-tower fans and condenser pumps): fraction of the
      cold delivered by chillers with sink "water".
    * Continuous: always-on loads not in the use profile (controls, lifts,
      IT rooms), W per m2 floor.
    """

    pumps_heating_fraction: float = Field(0.02, ge=0)
    pumps_cooling_fraction: float = Field(0.03, ge=0)
    heat_rejection_fraction: float = Field(0.04, ge=0)
    continuous_W_m2: float = Field(0.0, ge=0)


class DedicatedOutdoorAir(_Base):
    """Outdoor air only (``ventilation``); rooms heated and cooled by hydronic
    emitters. Fans move the outdoor airflow. FENNEC's default."""

    type: Literal["dedicated_outdoor_air"] = "dedicated_outdoor_air"


class AllAir(_Base):
    """Central air handler (VAV, constant volume, rooftop unit) that heats and
    cools the rooms with supply air.

    The supply air is a mix of outdoor air (at least ``ventilation``'s
    airflow; more with the economizer) and return air at room temperature,
    plus fan heat, cooled or heated to the supply temperature at the coil
    (fixed, or reset by outdoor temperature). Terminals reheat when the
    supply air over-cools a room. VAV: the flow drops to
    ``minimum_flow_fraction`` when the room needs less cooling; fan power
    follows the cubic ``fan_part_load_curve`` of the flow fraction (default:
    the variable-speed fan with static-pressure reset of the ASHRAE 90.1-2019
    prototype buildings), never below the value at 25 % flow. The fans run
    while the HVAC is in occupied mode (heating or cooling schedule on);
    outside those hours the unit only cycles to hold the setback (no outdoor
    air, supply at whatever temperature the room needs, no reheat).
    ``ventilation``'s specific fan powers are not used (``fan_W_per_m3_s``).
    """

    type: Literal["all_air"] = "all_air"
    supply_airflow_m3_h_m2: float = Field(gt=0, description="design supply airflow per m2 floor")
    supply_air_temperature_C: float = Field(13.0, description="coil leaving air; 13 C is a typical VAV value")
    supply_air_reset: tuple[float, float, float, float] | None = Field(
        None, description="outdoor-air reset (outdoor low C, supply at low C, outdoor high C, supply at high C), "
        "e.g. (10, 15.6, 21.1, 12.8); linear between, held outside. None = fixed supply temperature",
    )
    minimum_flow_fraction: float = Field(1.0, gt=0, le=1, description="1 = constant volume")
    economizer: bool = Field(True, description="differential dry-bulb: more outdoor air when cooler than return air")
    fan_operation: Literal["scheduled", "continuous"] = Field(
        "scheduled", description="scheduled: while the HVAC is in occupied mode, or when the room needs heat/cold"
    )
    fan_W_per_m3_s: float = Field(2000.0, ge=0, description="supply + return fans at design flow")
    fan_part_load_curve: tuple[float, float, float, float] = Field(
        (0.0408, 0.088, -0.0729, 0.9437),
        description="power fraction = c0 + c1 x + c2 x^2 + c3 x^3 of flow fraction x (x >= 0.25)",
    )
    coil_medium_C: float = Field(7.0, description="chilled water / evaporating temperature for the chiller EER")


AirSystem = Annotated[Union[DedicatedOutdoorAir, AllAir], Field(discriminator="type")]


class Systems(_Base):
    heating: HeatingSystem = Field(default_factory=HeatPump)
    cooling: CoolingSystem = Field(default_factory=Chiller)
    emitters: Emitters = Field(default_factory=Emitters)
    ventilation: MechanicalVentilation | None = None
    air: AirSystem = Field(default_factory=DedicatedOutdoorAir)
    dhw: DomesticHotWater = Field(default_factory=DomesticHotWater)
    auxiliary: Auxiliary = Field(default_factory=Auxiliary)
    capacity: Capacity = Field(default_factory=Capacity)

    @model_validator(mode="after")
    def _air(self):
        if self.air.type == "all_air" and self.ventilation is None:
            raise ValueError("an all-air system needs 'ventilation' for its minimum outdoor airflow")
        return self

    @property
    def has_cooling(self) -> bool:
        return self.cooling.type != "none"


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
    subdivision: str | None = Field(
        None, description="state/canton code for regional holidays, e.g. 'ZH' (Swiss holidays are cantonal)"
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
    relative_precision: float = Field(0.02, gt=0, lt=0.5)
    heating_design_temperature_C: float | None = Field(
        None, description="overrides the 99.6 % value computed from the weather file"
    )
    max_runs: int = Field(30, ge=3)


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
