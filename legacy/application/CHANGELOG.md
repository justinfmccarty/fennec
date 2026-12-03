# Changelog - Building Energy Use Estimate

## Version 2.0.0 - Comprehensive Energy Calculator (October 2025)

### Major Features Added

#### Five Energy Use Categories
- **Space Heating**: Existing ISO 13790 quasi-steady-state method (enhanced)
- **Space Cooling**: NEW - Adapted heat balance method for cooling loads
- **Domestic Hot Water (DHW)**: NEW - Comprehensive water heating calculation
- **Lighting**: NEW - Electricity tracking (also generates internal heat gains)
- **Plug Loads**: NEW - Equipment/appliance electricity tracking (also generates internal heat gains)

#### New Calculation Modules
- `cooling_calc.py` - Monthly cooling demand calculation
- `dhw_calc.py` - Domestic hot water energy calculation
- `energy_summary.py` - Comprehensive energy aggregation and analysis

#### Enhanced User Interface
- **Updated Input Form**:
  - Separate heating and cooling setpoints
  - New DHW parameters section (6 inputs)
  - Renamed "Internal Heat Gains" to "Internal Gains & Energy Uses"
  - Updated labels: `lighting_power`, `equipment_power` (was `appliance`)
  - Added cold water temperature inputs (12 monthly values)
  - Enhanced tooltips with guidance on typical values

- **New Results Page** (`results_comprehensive.html`):
  - Annual energy summary with all five categories
  - Total building energy (kWh/year and kWh/m²/year)
  - Percentage breakdown by category
  - Thermal vs. electric energy totals
  - Comprehensive monthly breakdown table (6 columns)
  - Detailed results for heating, cooling, and DHW
  - Print-friendly layout

#### Updated Documentation
- **Method Page**: Expanded to document all five energy calculations
- **README**: Comprehensive documentation of new features and usage
- **CHANGELOG**: This file!

### Technical Improvements
- Integrated lighting and equipment into both thermal calculations (as internal gains) AND energy use tracking
- Proper separation of thermal energy (heating, cooling, DHW) and electric energy (lighting, equipment)
- Monthly cold water temperature input for accurate DHW calculations
- Comprehensive energy summary with percentage breakdowns
- Enhanced default values for all new parameters

### Default Values Added
```python
'heating_setpoint': 20.0,        # °C
'cooling_setpoint': 24.0,        # °C
'daily_water_usage': 50.0,       # L/day
'dhw_setpoint': 60.0,            # °C
'storage_tank_volume': 200.0,    # L
'tank_standby_loss': 1.5,        # kWh/day
'distribution_efficiency': 0.85,
'cold_water_temps': [8, 8, 9, 11, 13, 15, 16, 16, 14, 12, 10, 8]  # Monthly, °C
```

### Breaking Changes
- Results structure changed from simple heating dict to nested dict with 'heating', 'cooling', 'dhw', 'summary'
- Old `results.html` replaced with `results_comprehensive.html`
- Input parameter names changed: `indoor_temperature` → `heating_setpoint`
- Input parameter names changed: `lighting_heat_gain` → `lighting_power`, `appliance_heat_gain` → `equipment_power`

### Files Added
- `application/cooling_calc.py`
- `application/dhw_calc.py`
- `application/energy_summary.py`
- `application/templates/results_comprehensive.html`
- `application/CHANGELOG.md`

### Files Modified
- `application/app.py` - Added new routes and comprehensive calculation logic
- `application/templates/index.html` - Expanded input form with new sections
- `application/templates/method.html` - Documented all five energy calculations
- `application/templates/base.html` - Enhanced styling for new results
- `application/README.md` - Comprehensive documentation update

### Testing
All calculation modules tested with default values:
- ✓ Heating: 26,168.82 kWh/year (130.84 kWh/m²)
- ✓ Cooling: 0.0 kWh/year (climate-dependent)
- ✓ DHW: 1,753.64 kWh/year
- ✓ Lighting: 1,752.0 kWh/year
- ✓ Equipment: 15,768.0 kWh/year
- **Total: 45,442.46 kWh/year (227.21 kWh/m²)**

---

## Version 1.0.0 - Initial Release

### Features
- ISO 13790 heating demand calculation
- Monthly and hourly (EPW) calculation modes
- Multi-page navigation (Method, Estimator, Results, Plots)
- Interactive tooltips for all inputs
- EPW file upload support
- CSV export for hourly results
- Skeleton CSS minimal design
- Flask web application framework

### Core Modules
- `heating_calc.py` - Monthly heating calculation
- `heating_calc_hourly.py` - Hourly heating calculation
- `epw_parser.py` - Weather file parser
- `app.py` - Flask application


