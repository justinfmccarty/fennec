"""Benchmark FENNEC against the DOE prototype buildings run in EnergyPlus.

Reference: ASHRAE 90.1-2019 prototypes shipped with EnergyPlus 26.1
(``ASHRAE901_OfficeMedium_STD2019_Denver.idf``,
``ASHRAE901_ApartmentMidRise_STD2019_Denver.idf``), run with
* Denver-Aurora-Buckley AFB, CO TMY3 (dry, CZ 5B; the IDF's own design days), and
* Tampa, FL TMY3 (humid, CZ 2A; site, design days and water-mains
  correlation changed to Tampa, envelope unchanged).
The prototype IDFs carry three run periods (January, April, July); the annual
run keeps only one (1 January - 31 December), otherwise the tabular reports add
the April and July months a second time. End uses are read from EnergyPlus'
AnnualBuildingUtilityPerformanceSummary
(exported to JSON by the EnergyPlus MCP server's ``query_sql_tabular``).

FENNEC is given the prototype's inputs as far as its input format allows
(taken from the IDF and EnergyPlus' Envelope/Equipment summaries):
* Medium office, 4,982 m2, one zone: walls N/S 593 m2, E/W 396 m2 gross,
  33 % glazing (U 2.045, SHGC 0.381, no frame), wall U 0.312, roof U 0.182
  on 1,661 m2, slab on grade 1,661 m2 (ISO 13370 in FENNEC, F-factor in
  EnergyPlus), infiltration 0.097 ach (the PNNL schedule while the HVAC runs).
* DOE-90.1-2019 MediumOffice use profile (FENNEC library, same source).
* Packaged VAV: supply 10.1 m3/h.m2 (sum of autosized fans, Tampa), 25 %
  minimum flow, supply 12.8 C reset to 15.6 C below 10 C outdoors (as the
  prototype), differential dry-bulb economizer, fans
  2,180 W per m3/s at design, scheduled. DX cooling rated COP 3.4 at 35 C
  (modelled as an air-cooled chiller rated at 35 C / 7 C coil, no pumps).
  Heating: gas furnace (0.81) + electric reheat in the prototype; FENNEC has
  one heating generator, so heating is compared as delivered heat.
* Two gain cases: "library" (FENNEC's DOE MediumOffice library loads) and
  "aligned" (lighting and equipment scaled to the prototype's annual energy),
  to separate input from model effects.
* Hot water: library volume, 60 C, gas heater 0.81 (office) / electric 1.0
  (apartment); cold water = mean outdoor temperature (FENNEC).

    python tools/doe_benchmark.py <EnergyPlus weather folder> <folder with *_abups.json> [gate]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import fennec
from fennec import model as fm, profiles

GJ_KWH = 277.778
# PNNL infiltration: 0.000569 m3/s per m2 of envelope at 100 % with the HVAC off, 25 % while it runs
# (0.386 ach at 100 %); FENNEC takes one constant: the operating value (HVAC on), 25 % = 0.097 ach
INFILTRATION_ACH = 0.097

CASES = {
    "office_denver": ("USA_CO_Denver-Aurora-Buckley.AFB.724695_TMY3.epw", "office_denver_abups.json", 39.72, -104.75, "CO"),
    "office_tampa": ("USA_FL_Tampa.Intl.AP.722110_TMY3.epw", "office_tampa_abups.json", 27.97, -82.53, "FL"),
}


def end_uses(path: Path) -> pd.DataFrame:
    t = pd.DataFrame(json.loads(path.read_text())["tabular_data"])
    e = t[t.TableName == "End Uses"].copy()
    e["v"] = pd.to_numeric(e.Value, errors="coerce")
    return e.pivot_table(index="RowName", columns="ColumnName", values="v", aggfunc="first")


def office(epw: str, lat: float, lon: float, state: str, equipment_scale: float = 1.0, lighting_scale: float = 1.0,
           **air) -> fm.Project:
    lp = profiles.get("DOE-90.1-2019", "MediumOffice")
    use = lp.use_profile.model_copy(update={"equipment_W_m2": lp.use_profile.equipment_W_m2 * equipment_scale,
                                            "lighting_W_m2": lp.use_profile.lighting_W_m2 * lighting_scale})
    a, fp = 4982.19, 1660.73
    win = lambda area: [dict(construction="proto_window", area_m2=area)]
    surfaces = [
        dict(name="wall_N", construction="proto_wall", area_m2=593.31, azimuth_deg=0, windows=win(195.77)),
        dict(name="wall_S", construction="proto_wall", area_m2=593.31, azimuth_deg=180, windows=win(195.77)),
        dict(name="wall_E", construction="proto_wall", area_m2=395.55, azimuth_deg=90, windows=win(130.52)),
        dict(name="wall_W", construction="proto_wall", area_m2=395.55, azimuth_deg=270, windows=win(130.52)),
        dict(name="roof", construction="proto_roof", area_m2=fp, tilt_deg=0),
        dict(name="slab", construction="proto_slab", area_m2=fp, tilt_deg=180, boundary="ground"),
        dict(name="floors", construction="int_floor", area_m2=2 * fp, tilt_deg=180, boundary="adiabatic"),
        dict(name="ceilings", construction="int_ceiling", area_m2=2 * fp, tilt_deg=0, boundary="adiabatic"),
    ]
    vav = dict(type="all_air", supply_airflow_m3_h_m2=round(13.97 * 3600 / a, 2), supply_air_temperature_C=12.8,
               supply_air_reset=(10.0, 15.6, 21.1, 12.8), minimum_flow_fraction=0.25, economizer=True,
               fan_W_per_m3_s=2180.0)
    vav.update(air)
    return fm.Project(
        name=f"doe_medium_office_{state}", site=dict(latitude=lat, longitude=lon, country="US", subdivision=state),
        weather=dict(epw_path=epw), run=dict(calendar_year=2023),          # prototype run period starts on a Sunday
        opaque_constructions=[
            dict(name="proto_wall", u_W_m2K=0.312, areal_heat_capacity_J_m2K=20000),
            dict(name="proto_roof", u_W_m2K=0.182, areal_heat_capacity_J_m2K=20000),
            dict(name="proto_slab", u_W_m2K=0.44, areal_heat_capacity_J_m2K=80000),
            dict(name="int_floor", u_W_m2K=1.0, areal_heat_capacity_J_m2K=80000),
            dict(name="int_ceiling", u_W_m2K=1.0, areal_heat_capacity_J_m2K=20000)],
        window_constructions=[dict(name="proto_window", u_W_m2K=2.045, g_value=0.381, frame_fraction=0.0)],
        use_profiles=[use],
        zones=[dict(name="office", net_floor_area_m2=a, volume_m3=a * 2.74, use_profile=use.name,
                    setpoints=lp.setpoints, infiltration_ach=INFILTRATION_ACH, ground_exposed_perimeter_m=166.4, surfaces=surfaces,
                    systems=dict(ventilation=dict(airflow_m3_h_m2=lp.ventilation_airflow_m3_h_m2, heat_recovery_efficiency=0.0),
                                 air=vav, heating=dict(type="direct_electric"),
                                 cooling=dict(type="chiller", sink="air", rated_eer=3.4, rated_sink_C=35.0, rated_supply_C=7.0,
                                              direct_expansion=True),
                                 dhw=dict(generator=dict(type="boiler", fuel="natural_gas", efficiency=0.81), hot_water_C=60.0),
                                 auxiliary=dict(pumps_heating_fraction=0.0, pumps_cooling_fraction=0.0,
                                                heat_rejection_fraction=0.0)))])


# core + 4 perimeter zones (floors combined): area per floor, facade, design supply and
# minimum flows summed over the three floors (EnergyPlus sizing, Tampa run)
ZONES5 = {  # name: (floor area per floor m2, azimuth, wall gross m2, window m2, supply m3/s, minimum m3/s)
    "core": (983.47, None, 0.0, 0.0, 7.57, 2.25),
    "south": (207.34, 180, 593.31, 195.77, 2.14, 0.48),
    "east": (131.26, 90, 395.55, 130.52, 2.20, 0.30),
    "north": (207.34, 0, 593.31, 195.77, 1.64, 0.48),
    "west": (131.25, 270, 395.55, 130.52, 2.29, 0.30),
}


def office5(epw: str, lat: float, lon: float, state: str, equipment_scale: float = 1.0, lighting_scale: float = 1.0,
            **air) -> fm.Project:
    """Same building as ``office`` in five zones (core / four perimeters), each with its own VAV unit."""
    one = office(epw, lat, lon, state, equipment_scale, lighting_scale, **air).model_dump()
    z0 = one["zones"][0]
    zones = []
    for name, (af, az, wall, win, sup, mn) in ZONES5.items():
        a = 3 * af
        surf = [dict(name="roof", construction="proto_roof", area_m2=af, tilt_deg=0),
                dict(name="slab", construction="proto_slab", area_m2=af, tilt_deg=180, boundary="ground"),
                dict(name="floors", construction="int_floor", area_m2=2 * af, tilt_deg=180, boundary="adiabatic"),
                dict(name="ceilings", construction="int_ceiling", area_m2=2 * af, tilt_deg=0, boundary="adiabatic")]
        if az is not None:
            surf.append(dict(name="wall", construction="proto_wall", area_m2=wall, azimuth_deg=az,
                             windows=[dict(construction="proto_window", area_m2=win)]))
        sysm = {**z0["systems"], "air": {**z0["systems"]["air"], "supply_airflow_m3_h_m2": round(sup * 3600 / a, 2),
                                         "minimum_flow_fraction": round(mn / sup, 3)}}
        zones.append({**z0, "name": name, "net_floor_area_m2": a, "volume_m3": a * 2.74, "surfaces": surf,
                      # whole-building infiltration placed in the perimeter zones (2.45 x their volume share)
                      "systems": sysm, "infiltration_ach": 0.0 if az is None else round(z0["infiltration_ach"] * 13651 / 5567, 2),
                      "ground_exposed_perimeter_m": 1.0 if az is None else round(wall / (3 * 3.96), 1)})
    one["zones"] = zones
    return fm.Project.model_validate(one)


def compare(ep: pd.DataFrame, r) -> pd.DataFrame:
    a = r.annual
    el, gas = ep["Electricity"] * GJ_KWH, ep["Natural Gas"] * GJ_KWH
    rows = {
        "interior lighting": (el["Interior Lighting"], a["E_light_kWh"]),
        "interior equipment": (el["Interior Equipment"], a["E_equip_kWh"]),
        "fans": (el["Fans"], a["E_fans_kWh"]),
        "cooling electricity": (el["Cooling"], a["E_cool_kWh"]),
        "heating delivered (gas x 0.81 + electric)": (gas["Heating"] * 0.81 + el["Heating"], a["Q_H_sys_kWh"]),
        "hot water fuel": (gas["Water Systems"] + el["Water Systems"], a["F_dhw_kWh"] + a["E_dhw_kWh"]),
    }
    out = pd.DataFrame(rows, index=["EnergyPlus_kWh", "FENNEC_kWh"]).T
    out["diff_pct"] = 100 * (out.FENNEC_kWh / out.EnergyPlus_kWh - 1)
    return out.round(1)


def apartment_dhw(epw: str) -> tuple[float, float]:
    """FENNEC hot-water electricity of the mid-rise apartment (electric heaters, 60 C) on its floor area."""
    lp = profiles.get("DOE-90.1-2019", "MidriseApartment")
    a = 2823.98
    p = fm.Project(
        name="doe_apartment_dhw", site=dict(latitude=39.74, longitude=-105.18, country="US", subdivision="CO"),
        weather=dict(epw_path=epw), run=dict(calendar_year=2023),
        opaque_constructions=[dict(name="w", u_W_m2K=0.3, areal_heat_capacity_J_m2K=60000)],
        use_profiles=[lp.use_profile],
        zones=[dict(name="apt", net_floor_area_m2=a, volume_m3=a * 2.7, use_profile=lp.use_profile.name, setpoints=lp.setpoints,
                    surfaces=[dict(name="wall", construction="w", area_m2=1000.0)],
                    systems=dict(heating=dict(type="direct_electric"), dhw=dict(hot_water_C=60.0),
                                 capacity=dict(heating_W=200000, cooling_W=200000)))])
    z = fennec.run(p).annual
    return float(z["E_dhw_kWh"]), float(z["Q_DHW_kWh"])


def main(weather: Path, results: Path) -> dict[str, pd.DataFrame]:
    """Library gains, then "aligned" gains: lighting and equipment power scaled so their
    annual energy equals the prototype's (its daylighting and occupancy controls, plug
    loads and elevators), which separates input differences from model differences."""
    out = {}
    for case, (epw, ref, lat, lon, st) in CASES.items():
        ep = end_uses(results / ref)
        for label, build in (("1 zone", office), ("5 zones", office5)):
            r = fennec.run(build(str(weather / epw), lat, lon, st))
            out[f"{case}, {label}, library gains"] = c = compare(ep, r)
            light = c.loc["interior lighting", "EnergyPlus_kWh"] / c.loc["interior lighting", "FENNEC_kWh"]
            equip = c.loc["interior equipment", "EnergyPlus_kWh"] / c.loc["interior equipment", "FENNEC_kWh"]
            r = fennec.run(build(str(weather / epw), lat, lon, st, equipment_scale=equip, lighting_scale=light))
            out[f"{case}, {label}, aligned gains"] = compare(ep, r)
    ep = end_uses(results / "apartment_denver_abups.json")
    e_dhw, _ = apartment_dhw(str(weather / CASES["office_denver"][0]))
    ref = ep.loc["Water Systems", "Electricity"] * GJ_KWH
    out["apartment_denver"] = pd.DataFrame({"EnergyPlus_kWh": [ref], "FENNEC_kWh": [e_dhw],
                                            "diff_pct": [100 * (e_dhw / ref - 1)]}, index=["hot water electricity"]).round(1)
    return out


# EnergyPlus 26.1 ideal-loads runs of the prototype (HVAC replaced by ZoneHVAC:IdealLoadsAirSystem,
# no humidity control, infiltration constant at 25 % of design = 1,318 m3/h in the conditioned
# zones, outdoor air 1.5545 m3/h.m2 on MinOA_MotorizedDamper_Sched), annual sensible MWh, one run period:
# room = Zone Ideal Loads Zone Sensible Heating/Cooling Energy; room + OA = ... Supply Air Sensible ...
IDEAL_REF = {
    "office_denver": {"room": (19.8, 299.5), "room + outdoor air": (46.1, 228.3)},
    "office_tampa": {"room": (0.3, 455.7), "room + outdoor air": (0.2, 456.7)},
}
ROOM_TOL, SYSTEM_TOL = 0.15, 0.30
ABS_FLOOR_KWH_M2 = 2.0        # differences below this (per m2 floor) pass whatever the percentage


def ideal(case: str, outdoor_air: bool, weather: Path, light: float, equip: float) -> tuple[float, float]:
    """FENNEC sensible heating / cooling need [MWh] of the 1-zone office set up like the ideal-loads run."""
    epw, _, lat, lon, st = CASES[case]
    p = office(str(weather / epw), lat, lon, st, equipment_scale=equip, lighting_scale=light)
    z = p.zones[0]
    z.systems.air = fm.DedicatedOutdoorAir()
    z.infiltration_ach = round(1318 / 13651, 4)
    z.setpoints.max_relative_humidity_pct = None
    z.systems.capacity.heating_W = z.systems.capacity.cooling_W = 2e6
    if not outdoor_air:
        z.systems.ventilation.airflow_m3_h_m2 = 0.0
    hb = fennec.run(p).heat_balance(freq="year").iloc[0] / 1000
    return float(hb.Q_H_kWh), float(hb.Q_C_kWh)


def _ok(fennec_v: float, ref: float, tol: float, area: float, unit_to_kwh: float) -> bool:
    return abs(fennec_v - ref) <= max(tol * abs(ref), ABS_FLOOR_KWH_M2 * area / unit_to_kwh)


def gate(weather: Path, results: Path) -> pd.DataFrame:
    """Merge gate: room level (ideal loads) within 15 %, each system end use within 30 %
    (5-zone office, aligned gains); differences under 2 kWh/m2 pass."""
    sysres = main(weather, results)
    rows, area = [], 4982.19
    for case, refs in IDEAL_REF.items():
        c = sysres[f"{case}, 5 zones, library gains"]
        light = c.loc["interior lighting", "EnergyPlus_kWh"] / c.loc["interior lighting", "FENNEC_kWh"]
        equip = c.loc["interior equipment", "EnergyPlus_kWh"] / c.loc["interior equipment", "FENNEC_kWh"]
        for scope, (h_ref, c_ref) in refs.items():
            h, cl = ideal(case, scope != "room", weather, light, equip)
            for name, v, r in (("heating need", h, h_ref), ("cooling need", cl, c_ref)):
                rows.append(dict(case=case, level=f"ideal, {scope}", item=name, EnergyPlus=r, FENNEC=round(v, 1),
                                 diff_pct=round(100 * (v / r - 1), 1) if r else float("nan"),
                                 passed=_ok(v, r, ROOM_TOL, area, 1000.0)))
        s = sysres[f"{case}, 5 zones, aligned gains"]
        for item, r in s.iterrows():
            if item in ("interior lighting", "interior equipment"):
                continue
            rows.append(dict(case=case, level="system, 5 zones", item=item, EnergyPlus=round(r.EnergyPlus_kWh / 1000, 1),
                             FENNEC=round(r.FENNEC_kWh / 1000, 1), diff_pct=r.diff_pct,
                             passed=_ok(r.FENNEC_kWh, r.EnergyPlus_kWh, SYSTEM_TOL, area, 1.0)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[3] == "gate":
        g = gate(Path(sys.argv[1]), Path(sys.argv[2]))
        print(g.to_string(index=False))
        print("GATE", "PASSED" if g.passed.all() else f"FAILED ({(~g.passed).sum()} of {len(g)})")
        sys.exit(0 if g.passed.all() else 1)
    for k, v in main(Path(sys.argv[1]), Path(sys.argv[2])).items():
        print("==", k)
        print(v.to_string())
