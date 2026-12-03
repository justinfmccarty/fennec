# FENNEC

A transparent early-design tool that turns a handful of building inputs into hourly and monthly heating, cooling and electricity demand plus system sizes, for teaching and pre-design.

- **Method:** ISO 13790 simple hourly method (5R1C network), the same network as SIA 2044's hourly method, in one readable module (`fennec/engine.py`). About 40 ms per zone-year.
- **Solar:** sun position and Perez sky model (pvlib) on any tilt and azimuth.
- **Electricity by end use:** heating and cooling (heat pump with a fraction of the Carnot COP), fans, lighting, equipment.
- **Sizing:** smallest heating and cooling capacity that keeps occupied unmet hours within a limit (default 150 h + 150 h, ASHRAE 90.1's 300 h); heating never below the steady-state design load.
- **Design conditions and `.ddy` file** computed from the weather file's hourly data.
- **Use profiles** from the City Energy Analyst databases (CH after SIA 2024, DE, SG).
- **Heat balance** per month for teaching; self-sufficiency against an external PV series.

The previous ISO 13790 monthly/hourly app and the Excel workbook are in `legacy/` and no longer maintained.

## Install

```bash
uv venv -p 3.13
uv pip install -e ".[dev]"
```

## Use

```python
import fennec as fn

proj = fn.load("examples/office_floor.json")
res = fn.run(proj)               # sizes capacities first if none are given

res.hourly                       # building, 8760 rows, kWh per hour
res.monthly
res.heat_balance()               # monthly heat balance, kWh
res.summary()                    # totals, unmet hours, sized capacities (for reporting and LCA)
res.to_csv("out/")

pv = fn.io.read_series("pv.csv")                     # your own hourly kWh series
fn.metrics.self_sufficiency(res.hourly["E_total_kWh"], pv)
```

`python examples/run_office_floor.py` writes CSVs, `design_days.ddy` and three figures (weeks of electricity, sizing curve, monthly heat balance).

### Use profiles

```python
from fennec import profiles
profiles.available()                         # {"CEA-CH": [...], "CEA-DE": [...], "CEA-SG": [...]}
p = profiles.get("CEA-CH", "OFFICE")
p.use_profile, p.setpoints, p.ventilation_airflow_m3_h_m2
```

The libraries are converted from the [City Energy Analyst](https://github.com/architecture-building-systems/CityEnergyAnalyst) databases (MIT, ETH Zurich A/S) by `tools/import_cea.py`; the Swiss set is derived from SIA 2024. CEA's "OFF" hours use the setback temperature; ventilation runs while the zone is occupied. Use types FENNEC cannot represent are listed by `profiles.skipped(library)`.

### Parametric studies

Size one representative case and keep its capacities for the variants; each variant is then one simulation, and its unmet hours tell you when to re-size:

```python
sz = fn.size(base)
variants = [sz.apply(v) for v in variants]
results = fn.run_batch(variants)
```

## Input format

A project has a site (`country`, optional `subdivision` such as a Swiss canton, for public holidays), an EPW weather file, libraries of constructions and use profiles, and one or more zones. Zones are thermally uncoupled. Each zone has surfaces given as **gross** area with their windows attached; FENNEC subtracts the window area. Surfaces between zones are entered as `adiabatic` (they still count as thermal mass). The full schema: `fennec.io.json_schema()`.

## Method

| Part | Model |
|---|---|
| Zone | 5R1C (ISO 13790 Annex C): air, surface and mass nodes; C_m = sum of kappa x A of all opaque surfaces |
| Control | air temperature (standard) or operative temperature (`setpoints.control`), limited by capacity |
| Transmission | U x A; ground surfaces x 0.5; thermal bridges in W/K |
| Ventilation | infiltration + mechanical airflow x (1 - heat recovery); heat recovery bypassed when outdoor air is warmer than the heating setpoint |
| Solar | Perez on each surface; windows g x 0.9 x (1 - frame fraction) x fixed shading, movable shading above an irradiance threshold; opaque alpha x R_se x U; sky radiation subtracted |
| Internal gains | occupants + all lighting and equipment power |
| Heat pump | COP = 0.45 x Carnot with 5 K approach on each side; heating supply 35 C at the design temperature to 25 C at 15 C outdoor |
| Calendar | weekday, Saturday, Sunday; public holidays use the Sunday profile. Results are dated by `run.calendar_year`; 29 February in a weather file is removed |

### Sizing

1. Design conditions from the weather file's hourly data (never its header): heating 99.6 % / 99 %, cooling 0.4 % / 1 % with mean coincident wet-bulb, daily range, wind. `fn.design_conditions.from_epw(path).to_ddy("site.ddy")` writes EnergyPlus design days (cooling days use the ASHRAE clear-sky model). Check against ASHRAE 2009 for Chicago O'Hare: heating 99.6 % -20.0 C (ASHRAE -20.0), cooling 0.4 % 32.2 C (33.3).
2. Heating minimum: steady-state loss at the 99.6 % temperature, without gains.
3. Search: the year is simulated with different capacities until each service meets its unmet-hours limit. Unmet hours are counted on the controlled temperature. If more capacity stops helping (a plateau), the search stops there and says so.

Comfort: `overheating_hours_operative` counts occupied hours with operative temperature above the cooling setpoint + 1 K, which an air system may not remove (hot surfaces); it points to shading rather than more cooling.

### Comparison with EN ISO 52016-1

`tools/compare_pbe.py` runs the same case in [pyBuildingEnergy](https://github.com/EURAC-EEBgroup/pyBuildingEnergy) (EN ISO 52016-1 hourly method, development only). Example office, Chicago TMY3, infiltration only, no shading, air-temperature control: heating need 19.9 vs 26.1 kWh/m2 (-24 %), cooling need 45.5 vs 38.9 kWh/m2 (+17 %), hourly correlation 0.87 / 0.92, same monthly pattern. Differences come from the lumped vs per-element mass, the solar models and day types.

## Limits

- One thermal mass node per zone; zones uncoupled.
- No domestic hot water; no latent loads.
- Heat pump part-load and defrost are not modelled.
- Design conditions from one year of data are less extreme than ASHRAE's multi-year tables.

## Tests

```bash
pytest          # ~2 s, includes full-year runs and sizing
```

## Data in `examples/weather`

- `2020_Milan.epw`: from the pyBuildingEnergy examples (BSD-3).
- `USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw`: from the EnergyPlus repository (BSD-3), used for the ASHRAE and EN ISO 52016-1 comparisons.

## Licence

MIT, see `LICENSE`. Profile data from City Energy Analyst (MIT, ETH Zurich A/S).
