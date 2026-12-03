"""Convert DOE prototype-building schedules and ASHRAE 90.1-2019 loads into a
FENNEC profile library.

Source: NREL openstudio-standards (BSD-3-style licence, (c) Alliance for
Sustainable Energy, LLC), release v0.6.3:
* lib/openstudio-standards/standards/ashrae_90_1/data/ashrae_90_1.schedules.json
* lib/openstudio-standards/standards/ashrae_90_1/ashrae_90_1_2019/data/ashrae_90_1_2019.spc_typ.json

    python tools/import_doe.py <openstudio-standards checkout> <tag or commit>

Choices (FENNEC):
* One representative space type per building type (whole-building type for
  offices, otherwise the main occupied space); no area weighting.
* Day types: weekday = Wkdy|Default, saturday = Sat|Wknd|Default,
  sunday (and holidays) = Sun|Wknd|Hol|Default; design days ignored.
  Schedules with seasonal rules use the rule valid on 15 March.
* Setpoints: occupied = max (heating) / min (cooling) of the weekday schedule,
  setback = min / max over all day types; hours closer to the occupied value
  than to the setback count as "on".
* Sensible heat per person: 70 W (the data gives activity levels only).
* Mechanical ventilation: per person + per area rates (ASHRAE 62.1 values in
  the data), running while occupied and the HVAC is in occupied mode (heating or
  cooling setpoint "on"), closed in the first hour of each occupied-mode period
  (warm-up), as the prototypes' outdoor-air dampers do.
* Domestic hot water: litres per person and day = service water heating peak
  flow per area x the sum of the weekday SWH schedule x m2 per person (the
  draw is then spread by FENNEC over occupied hours); space types without
  SWH data get 0.
* Units: W/ft2 x 10.7639 -> W/m2; people per 1000 ft2 -> m2/person;
  cfm/ft2 x 18.288 -> m3/h per m2; gal/h per ft2 x 3.78541 / 0.0929 -> L/h per m2.
"""

import json
import sys


def ventilation_profile(occ: dict, heat: dict, cool: dict) -> dict:
    """On (1) while occupied and the HVAC is in occupied mode, else 0; closed in the
    first hour of each occupied-mode period (morning warm-up / cool-down with the
    outdoor-air dampers shut, as in the prototypes)."""
    out = {}
    for k, d in occ.items():
        hvac = [h > 0 or c > 0 for h, c in zip(heat[k], cool[k])]
        out[k] = [1.0 if o > 0 and on and hvac[i - 1] else 0.0 for i, (o, on) in enumerate(zip(d, hvac))]
    return out
from datetime import date
from pathlib import Path

OUT = Path(__file__).parents[1] / "fennec" / "profiles" / "doe_90_1_2019.json"
FT2_M2 = 0.09290304
W_FT2 = 1 / FT2_M2
CFM_FT2 = 0.00047194745 * 3600 / FT2_M2          # m3/h per m2
GAL_L = 3.785411784

PICK = {
    "SmallOffice": ("Office", "WholeBuilding - Sm Office"),
    "MediumOffice": ("Office", "WholeBuilding - Md Office"),
    "LargeOffice": ("Office", "WholeBuilding - Lg Office"),
    "PrimarySchool": ("PrimarySchool", "Classroom"),
    "RetailStandalone": ("Retail", "Retail"),
    "LargeHotel": ("LargeHotel", "GuestRoom"),
    "Hospital": ("Hospital", "PatRoom"),
    "MidriseApartment": ("MidriseApartment", "Apartment"),
}
# Guest-room setpoint schedules hold heating and cooling at the same value while
# occupied (occupancy-based control); use the prototype's building setpoints.
SETPOINT_OVERRIDE = {"LargeHotel": ("HotelLarge HTGSETP_SCH", "HotelLarge CLGSETP_SCH")}
DAY_RULES = {"weekday": ["Wkdy", "Default"], "saturday": ["Sat", "Wknd", "Default"],
             "sunday": ["Sun", "Wknd", "Hol", "Default"]}
REF_DAY = date(2014, 3, 15)


def day_values(rows, kind):
    valid = [r for r in rows
             if date.fromisoformat(r["start_date"][:10]) <= REF_DAY <= date.fromisoformat(r["end_date"][:10])]
    for token in DAY_RULES[kind]:
        for r in valid:
            if token in r["day_types"].split("|"):
                v = r["values"]
                return [float(v[0])] * 24 if len(v) == 1 else [float(x) for x in v]
    raise KeyError(f"no {kind} rule")


def profile(sched, name):
    rows = [r for r in sched if r["name"] == name]
    if not rows:
        raise KeyError(f"schedule {name!r} not found")
    seasonal = len({(r["start_date"][:10], r["end_date"][:10]) for r in rows}) > 1
    return {k: day_values(rows, k) for k in DAY_RULES}, seasonal


def setpoint_profile(days, heating):
    weekday = days["weekday"]
    all_vals = [v for d in days.values() for v in d]
    occ = max(weekday) if heating else min(weekday)
    back = min(all_vals) if heating else max(all_vals)
    mid = 0.5 * (occ + back)
    on = {k: [1.0 if ((v >= mid) if heating else (v <= mid)) and occ != back else 0.0 for v in d]
          for k, d in days.items()}
    if occ == back:  # constant setpoint: always on
        on = {k: [1.0] * 24 for k in days}
    return round(occ, 2), round(back, 2), on


def main(oss: Path, ref: str):
    sched = json.loads((oss / "lib/openstudio-standards/standards/ashrae_90_1/data/ashrae_90_1.schedules.json")
                       .read_text())["schedules"]
    spc = json.loads((oss / "lib/openstudio-standards/standards/ashrae_90_1/ashrae_90_1_2019/data/"
                      "ashrae_90_1_2019.spc_typ.json").read_text())
    spc = spc if isinstance(spc, list) else spc[next(iter(spc))]
    profiles, skipped = {}, {}
    for key, (bt, st) in PICK.items():
        try:
            r = next(x for x in spc if x["building_type"] == bt and x["space_type"] == st)
            occ, s1 = profile(sched, r["occupancy_schedule"])
            light, s2 = profile(sched, r["lighting_schedule"])
            equip, s3 = profile(sched, r["electric_equipment_schedule"])
            h_name, c_name = SETPOINT_OVERRIDE.get(key, (r["heating_setpoint_schedule"], r["cooling_setpoint_schedule"]))
            heat, _ = profile(sched, h_name)
            cool, _ = profile(sched, c_name)
        except (StopIteration, KeyError) as e:
            skipped[key] = str(e)
            continue
        h_on, h_back, h_prof = setpoint_profile(heat, True)
        c_on, c_back, c_prof = setpoint_profile(cool, False)
        if not (h_back <= h_on < c_on <= c_back):
            skipped[key] = f"setpoints not in order ({h_back}, {h_on}, {c_on}, {c_back})"
            continue
        density = r["occupancy_per_area"]
        if not density:
            skipped[key] = "no occupants"
            continue
        m2_per_person = 1000 * FT2_M2 / density
        vent = ((r.get("ventilation_per_person") or 0.0) * density / 1000 + (r.get("ventilation_per_area") or 0.0)) * CFM_FT2
        dhw = 0.0
        if r.get("service_water_heating_peak_flow_per_area") and r.get("service_water_heating_schedule"):
            swh, _ = profile(sched, r["service_water_heating_schedule"])
            l_m2_day = r["service_water_heating_peak_flow_per_area"] * GAL_L / FT2_M2 * sum(swh["weekday"])
            dhw = round(l_m2_day * m2_per_person, 2)
        notes = []
        if key in SETPOINT_OVERRIDE:
            notes.append("setpoints from the prototype's building schedules ({}, {})".format(*SETPOINT_OVERRIDE[key]))
        if s1 or s2 or s3:
            notes.append("seasonal schedule: rule valid on 15 March used (e.g. term time)")
        if not vent:
            notes.append("no ventilation rate in the source")
        profiles[key] = {
            "use_profile": {
                "name": f"DOE-90.1-2019/{key}",
                "source": f"DOE prototype schedules + ASHRAE 90.1-2019 loads, openstudio-standards {ref} "
                          f"({bt} / {st})",
                "occupant_density_m2_per_person": round(m2_per_person, 3),
                "sensible_gain_W_per_person": 70.0,
                "lighting_W_m2": round(r["lighting_per_area"] * W_FT2, 3),
                "equipment_W_m2": round(r["electric_equipment_per_area"] * W_FT2, 3),
                "occupancy": occ, "lighting": light, "equipment": equip,
                "heating": h_prof, "cooling": c_prof,
                "ventilation": ventilation_profile(occ, h_prof, c_prof),
            },
            "setpoints": {"heating_C": h_on, "heating_setback_C": h_back, "cooling_C": c_on, "cooling_setback_C": c_back},
            "ventilation_airflow_m3_h_m2": round(vent, 4),
            "dhw_L_per_person_day": dhw,
            "notes": notes,
        }
    lib = {
        "library": "DOE-90.1-2019",
        "source": "NREL openstudio-standards, https://github.com/NREL/openstudio-standards",
        "licence": "BSD-3-Clause style, OpenStudio(R), Copyright (c) 2008-2023, Alliance for Sustainable Energy, LLC",
        "commit": ref,
        "mapping": __doc__.split("Choices (FENNEC):")[1].strip(),
        "profiles": profiles,
        "skipped": skipped,
    }
    OUT.write_text(json.dumps(lib, indent=1), encoding="utf-8")
    print(len(profiles), "profiles; skipped:", skipped)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
