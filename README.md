# FENNEC

A transparent early-design tool that turns a handful of building inputs into hourly and monthly heating, cooling and electricity demand plus system sizes, for teaching and pre-design.

- **Method:** ISO 13790 simple hourly method (5R1C network), the same network as SIA 2044's hourly method, in one readable module (`fennec/engine.py`). About 40 ms per zone-year.
- **Solar:** sun position and Perez sky model (pvlib) on any tilt and azimuth.
- **Systems and carriers:** heat pump (air, ground, water), boiler, district heating or direct electric for heating; chiller, district cooling or none for cooling; emitters (underfloor, radiators, fan coils, radiant cooling). Electricity by end use and final energy by carrier for LCA.
- **Sizing:** smallest heating and cooling capacity that keeps occupied unmet hours within a limit (default 150 h + 150 h, ASHRAE 90.1's 300 h); heating never below the steady-state design load.
- **Design conditions and `.ddy` file** computed from the weather file's hourly data.
- **Use profiles:** City Energy Analyst (CH after SIA 2024, DE, SG) and DOE prototype buildings with ASHRAE 90.1-2019 loads.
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
profiles.available()     # {"CEA-CH": [...], "CEA-DE": [...], "CEA-SG": [...], "DOE-90.1-2019": [...]}
p = profiles.get("CEA-CH", "OFFICE")
p.use_profile, p.setpoints, p.ventilation_airflow_m3_h_m2
```

| Library | Source | Types |
|---|---|---|
| `CEA-CH`, `CEA-DE`, `CEA-SG` | [City Energy Analyst](https://github.com/architecture-building-systems/CityEnergyAnalyst) databases (MIT, ETH Zurich A/S); CH derived from SIA 2024. Converted by `tools/import_cea.py`. | 16 / 16 / 13 |
| `DOE-90.1-2019` | DOE prototype-building schedules with ASHRAE 90.1-2019 space-type loads, from [openstudio-standards](https://github.com/NREL/openstudio-standards) v0.6.3 (BSD-3 style, Alliance for Sustainable Energy). Converted by `tools/import_doe.py`. | small/medium/large office, primary school, standalone retail, large hotel, hospital, mid-rise apartment |

Conversion choices: "OFF" HVAC hours use the setback temperature; ventilation runs while occupied and the HVAC is in occupied mode; DOE types use one representative space type (whole building for offices, otherwise the main occupied space) and 70 W sensible heat per person; seasonal DOE schedules use the rule valid on 15 March. Each profile lists its source; types that could not be converted are listed by `profiles.skipped(library)`.

### Parametric studies

Size one representative case and keep its capacities for the variants; each variant is then one simulation, and its unmet hours tell you when to re-size:

```python
sz = fn.size(base)
variants = [sz.apply(v) for v in variants]
results = fn.run_batch(variants)
```

## Web app

A browser front end for a box building (length x width x floors, one zone or perimeter + core, window ratio per facade, U-values, use profile, systems, operating hours): monthly needs, electricity by end use, load duration, heat balance, sized capacities, per-zone results, and side-by-side variants (downloadable as JSON and CSV, and reopened from the JSON). Weather: search the 17,311 Climate.OneBuilding TMYx stations (the boundary-conditions list) by name or nearest to a location, or upload an EPW. Results download as hourly CSV or as the full FENNEC JSON model.

```bash
pip install "fennec[app]"
fennec-app                      # http://127.0.0.1:8000
```

Server deployment (systemd + nginx): `deploy/README.md`.

## Input format

A project has a site (`country`, optional `subdivision` such as a Swiss canton, for public holidays), an EPW weather file, libraries of constructions and use profiles, and one or more zones. Zones are thermally uncoupled. Each zone has surfaces given as **gross** area with their windows attached; FENNEC subtracts the window area. Surfaces between zones are entered as `adiabatic` (they still count as thermal mass). The full schema: `fennec.io.json_schema()`.

## Method

| Part | Model |
|---|---|
| Zone | 5R1C (ISO 13790 Annex C): air, surface and mass nodes; C_m = sum of kappa x A of all opaque surfaces |
| Control | air temperature (standard) or operative temperature (`setpoints.control`), limited by capacity |
| Transmission | U x A; thermal bridges in W/K. Ground floors: ISO 13370 slab on ground (equivalent U from area, exposed perimeter and floor insulation; soil 2 W/mK) to a ground temperature (annual mean outdoor temperature plus a damped swing lagged one month) |
| Ventilation | infiltration + mechanical airflow x (1 - heat recovery); heat recovery bypassed when outdoor air is warmer than the heating setpoint |
| Air system (`systems.air`) | `dedicated_outdoor_air` (default): fans move the outdoor airflow, rooms heated/cooled by emitters. `all_air` (VAV, constant volume, rooftop units): supply airflow, supply air temperature, minimum flow fraction, economizer (differential dry-bulb), fan operation. Two 5R1C passes: the first sets the VAV flow, the second adds the supply air as ventilation at the supply temperature, so rooms float in the deadband and the remaining heating is terminal reheat. The coil treats the whole supply flow (outdoor + return air + fan heat) |
| Latent load | outdoor-air systems: moisture above `max_relative_humidity_pct` (60 %) at the cooling setpoint, from outdoor air, infiltration and occupants (45 W latent per person), removed by the chiller at 7 C. All-air: the coil dehumidifies to saturation at the supply temperature |
| Domestic hot water | litres per person and day (libraries) x occupancy, heated from the mean outdoor temperature to 55 C, + 30 % storage and distribution losses; heat pump COP at the hot-water temperature; own generator optional |
| Auxiliary | pumps 2 % of heat and 3 % of cold delivered, heat rejection 4 % of cold for water-cooled chillers, optional continuous load in W/m2 (FENNEC defaults, editable) |
| Solar | Perez on each surface; windows g x 0.9 x (1 - frame fraction) x fixed shading, movable shading above an irradiance threshold; opaque alpha x R_se x U; sky radiation subtracted |
| Internal gains | occupants + all lighting and equipment power |
| Heat pump / chiller | COP (EER) = eta x Carnot COP with 5 K approach on each side; eta fixed by one rating point. Defaults: EU Ecolabel minimum values (Decision 2007/742/EC): air/water COP 3.1 at A2/W35, brine/water 4.3 at B0/W35, water/water 5.1 at W10/W35; EER 2.2 (air), 3.0 (brine), 3.2 (water) at 35 C sink / 18 C supply. These are 2007 minimums, so conservative: enter the datasheet value (EN 14511) when known. Ground/water units run at their rating source/sink temperature unless given. |
| Emitters | flow temperature from the heating curve: underfloor 35 to 25 C, low-temperature radiators 45 to 30 C, radiators 55 to 35 C, fan coils 45 to 30 C (design outdoor temperature to 15 C); cooling supply: radiant 18 C, fan coils 7 C (FENNEC presets, editable) |
| Defrost | optional, air source: COP reduced by 0.5 (REHVA: 0.3-1.0) between -7 and +5 C at relative humidity >= 70 % |
| Other generators | boiler (fuel, efficiency), district heating, direct electric, district cooling: fixed efficiency |
| Calendar | weekday, Saturday, Sunday; public holidays use the Sunday profile. Results are dated by `run.calendar_year`; 29 February in a weather file is removed |

### Sizing

1. Design conditions from the weather file's hourly data (never its header): heating 99.6 % / 99 %, cooling 0.4 % / 1 % with mean coincident wet-bulb, daily range, wind. `fn.design_conditions.from_epw(path).to_ddy("site.ddy")` writes EnergyPlus design days (cooling days use the ASHRAE clear-sky model). Check against ASHRAE 2009 for Chicago O'Hare: heating 99.6 % -20.0 C (ASHRAE -20.0), cooling 0.4 % 32.2 C (33.3).
2. Heating minimum: steady-state loss at the 99.6 % temperature, without gains.
3. Search: the year is simulated with different capacities until each service meets its unmet-hours limit. Unmet hours are counted on the controlled temperature. If more capacity stops helping (a plateau), the search stops there and says so.

Comfort: `overheating_hours_operative` counts occupied hours with operative temperature above the cooling setpoint + 1 K, which an air system may not remove (hot surfaces); it points to shading rather than more cooling.

### Check against measurements: LBNL Building 59

`tools/b59_check.py` compares FENNEC with the metered HVAC electricity (fans + DX cooling) of the two rooftop units serving 1,630 m2 of LBNL Building 59, Berkeley, April-December 2019 (Luo et al. 2022, Dryad doi:10.7941/D1N33Q, CC0; data not in the repository). Hourly, 4,115 h with valid data:

| Run | NMBE | CV(RMSE) | r |
|---|---|---|---|
| library loads, outdoor-air system (FENNEC default) | -88 % | 104 % | 0.64 |
| library loads, all-air VAV with rule-of-thumb inputs | -71 % | 84 % | 0.78 |
| measured loads and measured air-handler operation, all-air | -7 % | 44 % | 0.76 |

With the system and its operation described, FENNEC meets the ASHRAE Guideline 14 hourly bias limit (+/-10 %) but not its scatter limit (30 %). The blind runs miss mostly because the fans ran 24/7 at 2x the outdoor airflow, and the library loads overpredict this building's plug loads by 78 % and lighting by 64 %. Envelope assumptions (orientation, glazing ratio 30-60 %, g-value, shading) changed the bias by about 1 point.

### Comparison with EnergyPlus: DOE medium office

`tools/doe_benchmark.py ... gate` compares FENNEC with the ASHRAE 90.1-2019 medium-office prototype (4,982 m2) in EnergyPlus 26.1, Denver (CZ 5B) and Tampa (CZ 2A), same weather files, lighting and plug energy aligned to the prototype's. Gate: building loads within 15 % of EnergyPlus run with ideal loads (same envelope, gains, infiltration, outdoor-air schedule), system end uses within 30 % (5-zone FENNEC model of the packaged VAV system); differences under 2 kWh/m2 pass.

| | Denver | Tampa |
|---|---|---|
| Heating need, room only | +33 % (6.6 MWh, under 2 kWh/m2) | < 1 MWh |
| Cooling need, room only | **-18 %** | -1 % |
| Heating need, room + outdoor air | **+79 %** (82 vs 46 MWh) | < 1 MWh |
| Cooling need, room + outdoor air | -11 % | 0 % |
| Fan electricity (VAV) | -6 % | -21 % |
| Cooling electricity (VAV) | -3 % | -16 % |
| Delivered heating (VAV) | **+148 %** (120 vs 48 MWh) | < 1 kWh/m2 |
| Hot-water fuel | -4 % | -13 % |

Humid-climate cooling passes. In the cold climate FENNEC's building runs cooler than EnergyPlus': less cooling, more heating, and the error grows with outdoor air (it is the same with the night setback removed in both tools, so it is not the setback recovery). Until this is resolved, treat FENNEC's heating in cold climates as an upper estimate, about 1.5-2.5 x EnergyPlus for an office with outdoor air.

### Comparison with EN ISO 52016-1

`tools/compare_pbe.py` runs the same case in [pyBuildingEnergy](https://github.com/EURAC-EEBgroup/pyBuildingEnergy) (EN ISO 52016-1 hourly method, development only). Example office, Chicago TMY3, infiltration only, no shading, air-temperature control: heating need 19.9 vs 26.1 kWh/m2 (-24 %), cooling need 45.5 vs 38.9 kWh/m2 (+17 %), hourly correlation 0.87 / 0.92, same monthly pattern. Differences come from the lumped vs per-element mass, the solar models and day types.

## Limits

- One thermal mass node per zone; zones uncoupled.
- No humidification; no process loads beyond the use profile; zone moisture is a steady-state balance per hour.
- Heating in cold climates is overstated against EnergyPlus (DOE medium office, Denver: room + outdoor air +79 %, VAV delivered heating +148 %); cooling there is understated by 10-20 %. Humid-climate cooling agrees within a few percent.
- All-air systems: rooms are fully mixed, so stratified systems (underfloor air) deliver less cooling per m3 than FENNEC assumes.
- Heat pump part-load and capacity loss at low outdoor temperature are not modelled.
- Design conditions from one year of data are less extreme than ASHRAE's multi-year tables.

## Tests

```bash
pytest          # ~2 s, includes full-year runs and sizing
```

## Data in `fennec/app/data`

- `stations.csv.gz`: index of the 17,311 Climate.OneBuilding TMYx weather stations (open data, climate.onebuilding.org), via the boundary-conditions station list; see `fennec/app/data/README.md`.

## Data in `examples/weather`

- `2020_Milan.epw`: from the pyBuildingEnergy examples (BSD-3).
- `USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw`: from the EnergyPlus repository (BSD-3), used for the ASHRAE and EN ISO 52016-1 comparisons.

## Licence

MIT, see `LICENSE`. Profile data from City Energy Analyst (MIT, ETH Zurich A/S).
