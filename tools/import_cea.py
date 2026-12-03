"""Convert City Energy Analyst (CEA) use types into FENNEC profile libraries.

Source: CEA databases (MIT licence, (c) Architecture and Building Systems, ETH
Zurich), ``cea/databases/<REGION>/ARCHETYPES/USE``. CEA derives its Swiss
schedules from SIA 2024.

    python tools/import_cea.py <path to CEA checkout> <commit hash>

Mapping:
* occupancy / appliances / lighting: hourly fractions as given.
* heating / cooling: SETPOINT -> 1; SETBACK and OFF -> 0 (FENNEC uses the
  setback temperature for both).
* ventilation: 1 when occupancy > 0, else 0 (constant airflow while occupied).
* airflow [m3/h per m2] = Ve_lsp [L/s per person] x 3.6 / Occ_m2p.
Types without occupants or with setpoints FENNEC cannot represent are listed
under "skipped".
"""

import csv
import json
import sys
from pathlib import Path

OUT = Path(__file__).parents[1] / "fennec" / "profiles"


def day(rows, prefix, col, mapping=None):
    vals = []
    for h in range(24):
        v = rows[f"{prefix}_{h:02d}"][col]
        vals.append(mapping[v] if mapping else float(v))
    return vals


def convert(cea: Path, region: str, commit: str) -> dict:
    base = cea / "cea" / "databases" / region / "ARCHETYPES" / "USE"
    types = list(csv.DictReader((base / "USE_TYPES.csv").open()))
    hvac = {"SETPOINT": 1.0, "SETBACK": 0.0, "OFF": 0.0}
    profiles, skipped = {}, {}
    for t in types:
        name = t["use_type"]
        occ = float(t["Occ_m2p"])
        th, tc = float(t["Ths_set_C"]), float(t["Tcs_set_C"])
        thb, tcb = float(t["Ths_setb_C"]), float(t["Tcs_setb_C"])
        if occ <= 0:
            skipped[name] = "no occupants (Occ_m2p = 0)"
            continue
        if not (thb <= th < tc <= tcb):
            skipped[name] = f"setpoints not in order heating setback <= heating < cooling <= cooling setback ({thb}, {th}, {tc}, {tcb})"
            continue
        f = base / "SCHEDULES" / "SCHEDULES_LIBRARY" / f"{name}.csv"
        rows = {r["hour"]: r for r in csv.DictReader(f.open())}
        prof = {}
        for key, col, mp in [("occupancy", "occupancy", None), ("lighting", "lighting", None),
                             ("equipment", "appliances", None), ("heating", "heating", hvac),
                             ("cooling", "cooling", hvac)]:
            prof[key] = {d: day(rows, p, col, mp) for d, p in
                         (("weekday", "Weekday"), ("saturday", "Saturday"), ("sunday", "Sunday"))}
        prof["ventilation"] = {d: [1.0 if v > 0 else 0.0 for v in prof["occupancy"][d]] for d in prof["occupancy"]}
        profiles[name] = {
            "use_profile": {
                "name": f"CEA-{region}/{name}",
                "source": f"City Energy Analyst {region} database (after SIA 2024 for CH), MIT, commit {commit[:10]}",
                "occupant_density_m2_per_person": occ,
                "sensible_gain_W_per_person": float(t["Qs_Wp"]),
                "lighting_W_m2": float(t["El_Wm2"]),
                "equipment_W_m2": float(t["Ea_Wm2"]),
                **prof,
            },
            "setpoints": {"heating_C": th, "heating_setback_C": thb, "cooling_C": tc, "cooling_setback_C": tcb},
            "ventilation_airflow_m3_h_m2": round(float(t["Ve_lsp"]) * 3.6 / occ, 4),
            "dhw_L_per_person_day": float(t["Vww_ldp"]),
        }
    return {
        "library": f"CEA-{region}",
        "source": "City Energy Analyst databases, https://github.com/architecture-building-systems/CityEnergyAnalyst",
        "licence": "MIT, Copyright (c) 2013 Architecture and Building Systems - ETH Zurich",
        "commit": commit,
        "mapping": "SETPOINT->1, SETBACK/OFF->0 (setback temperature); ventilation on while occupied",
        "profiles": profiles,
        "skipped": skipped,
    }


if __name__ == "__main__":
    cea, commit = Path(sys.argv[1]), sys.argv[2]
    for region in ("CH", "DE", "SG"):
        lib = convert(cea, region, commit)
        (OUT / f"cea_{region.lower()}.json").write_text(json.dumps(lib, indent=1), encoding="utf-8")
        print(region, len(lib["profiles"]), "profiles, skipped:", sorted(lib["skipped"]))
