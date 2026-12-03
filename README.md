# FENNEC

Hourly building energy and electricity demand profiles for teaching, pre-design studies and parametric workflows.

FENNEC is a layer around [pyBuildingEnergy](https://github.com/EURAC-EEBgroup/pyBuildingEnergy) (EURAC, BSD-3), which provides the thermal calculation (EN ISO 52016-1 hourly method) and the system models (EN 15316, EN 16798). FENNEC adds:

- an input format with units in every field name and validation before any run;
- hourly electricity by end use (heating, cooling, fans, lighting, equipment);
- a fixed holiday calendar and calendar year, so results are reproducible;
- capacity sizing: the smallest heating/cooling capacity that keeps occupied unmet hours within a limit;
- design conditions and an EnergyPlus `.ddy` file computed from the weather file's hourly data;
- batch runs in parallel processes;
- metrics such as self-sufficiency against an external generation series (e.g. PV).

Status: **v0.2 development (Phase 1)**. The previous ISO 13790 monthly/hourly app and the Excel workbook are kept in `legacy/` and are no longer maintained.

## Install

```bash
uv venv -p 3.13
uv pip install -e ".[dev]"
```

pyBuildingEnergy is pinned to `2.3.0`. FENNEC checks the installed version before each run.

## Use

```python
import fennec as fn

proj = fn.load("examples/office_floor.json")
res = fn.run(proj)

res.hourly            # building, 8760 rows, kWh per hour
res.monthly
res.summary()         # totals, unmet hours and sized capacities (for reporting and LCA)
res.to_csv("out/")

pv = fn.io.read_series("pv.csv")                     # your own hourly kWh series
fn.metrics.self_sufficiency(res.hourly["E_total_kWh"], pv)
```

Command-line example: `python examples/run_office_floor.py`.

## Sizing

If a zone has no `systems.capacity`, `fn.run` sizes it first:

1. **Design conditions** come from the weather file's hourly data (not its header, which is often wrong or empty): heating 99.6 % / 99 %, cooling 0.4 % / 1 % with mean coincident wet-bulb, daily range of the warmest month, coincident wind. `fn.design_conditions.from_epw(path).to_ddy("site.ddy")` writes them as EnergyPlus design days. One year of data gives less extreme values than ASHRAE's multi-year tables.
2. **Heating minimum:** steady-state transmission + ventilation loss at the 99.6 % temperature (or `sizing.heating_design_temperature_C`), without solar or internal gains.
3. **Unmet-hours search:** the same hourly simulation is repeated with different capacities until each service meets its limit (default 150 h heating + 150 h cooling = ASHRAE 90.1's 300 h). An occupied hour is unmet when the operative temperature is more than 1 K outside the setpoint in force. Heating and cooling are searched together, about 6–8 simulations per zone.

Unlimited capacity is not used for sizing: with operative-temperature control, pyBuildingEnergy then asks for single-hour spikes of several hundred W/m² (the air is driven far from the setpoint to offset hot or cold surfaces).

For parametric studies, size one representative case and keep the capacities for its variants:

```python
sz = fn.size(base)                 # design conditions + search
variants = [sz.apply(v) for v in variants]
results = fn.run_batch(variants)   # one simulation each; check summary()["unmet_hours_*"]
```

## Input format

A project has a site (with `country` for public holidays), a weather file (EPW), libraries of constructions and use profiles, and one or more zones. Zones are thermally uncoupled. Each zone has surfaces given as **gross** area with their windows attached; FENNEC subtracts the window area.

The full schema is available from `fennec.io.json_schema()`. See `examples/office_floor.json`.

## How the electricity profile is built

| End use | Source |
|---|---|
| Lighting, equipment | power density × floor area × the same hourly schedule pyBuildingEnergy uses for the heat gains |
| Fans | AHU fan power from pyBuildingEnergy (EN 16798-5-1) |
| Heating, cooling | pyBuildingEnergy's EN 15316-4-2 heat pump, run on the hourly heating/cooling needs (zone + AHU coils) |

The heat pump model works in 1 K outdoor-temperature bins and returns results per bin. FENNEC maps each hour back to its bin, `E_hour = Q_hour × E_bin / Q_bin`, which keeps the bin and annual totals exactly and keeps the COP's dependence on outdoor temperature. Part-load effects become bin averages.

Heat pump capacities are scaled to each zone's peak load × `sizing_margin`. Default performance maps are pyBuildingEnergy's reference examples, not product data.

## Limits (v0.2)

- Two day types (weekday, weekend/holiday), as in pyBuildingEnergy.
- No domestic hot water yet.
- Zones are thermally uncoupled; surfaces between zones are entered as `adiabatic`.
- Use profiles in the example are illustrative; ISO 18523-1 and SIA 2024 libraries come in Phase 2.
- About 5–15 s per zone-year; sizing adds about 6–8 simulations per zone.
- Cooling design days use the ASHRAE clear-sky model, not fitted tau values.

## Tests

```bash
pytest -m "not slow"   # fast checks
pytest                 # includes full 8760 h runs
```

## Weather data in `examples/weather`

`2020_Milan.epw` is copied from the pyBuildingEnergy examples (BSD-3) for the example and tests only.

## Licence

MIT, see `LICENSE`. pyBuildingEnergy is BSD-3-Clause (EURAC).
