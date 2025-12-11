# Building Energy Calculator - Excel Workbook Usage Guide

## Overview

The Excel workbook `Building_Energy_Calculator.xlsx` replicates the Flask-based building energy calculator functionality in a portable Excel format suitable for client meetings and presentations.

## Workbook Structure

The workbook contains 4 sheets:

### 1. Inputs Sheet
All building parameters and climate data are entered here. Organized into sections:
- **A. Building Envelope**: Floor area, opaque/window areas, U-values
- **B. Ventilation**: Air flow rates, infiltration, heat recovery
- **C. Solar Properties**: G-value, shading factor
- **D. Climate & Setpoints**: Heating/cooling setpoints, time constant
- **E. Internal Gains**: People, lighting, equipment loads
- **F. Domestic Hot Water**: Water usage, setpoint, tank losses
- **G. HVAC Systems**: System types and efficiencies (with dropdowns)
- **H. Monthly Climate Data**: 12 months of temperature, solar, form factors, cold water temps

### 2. Calculations Sheet
Contains all monthly calculations (12 rows, one per month). This sheet is protected - do not edit formulas directly. All calculations reference the Inputs sheet.

**Key Calculations:**
- Heat transfer coefficients (H_T, H_V)
- Monthly heat losses (Q_T, Q_V)
- Solar and internal gains (Q_s, Q_i)
- Gain utilization factor (η_g) - complex ISO 13790 formula
- Heating demand (Q_H)
- Cooling demand (Q_C)
- DHW demand (Q_DHW)
- Lighting and equipment energy
- Purchased energy (accounting for system efficiency)
- Fuel allocation by type

### 3. Results Sheet
Summary tables and annual totals:
- **Annual Totals**: Total delivered/purchased energy, specific energy use
- **Energy Breakdown by End Use**: Heating, Cooling, DHW, Lighting, Equipment
- **Energy Breakdown by Fuel Type**: Natural gas, Oil, Electricity, Wood pellets, Biogas, Coal, PV
- **Monthly Summary**: 12-month table of energy use by category

### 4. Charts Sheet
Visualizations:
- Pie chart: Energy breakdown by end use
- Pie chart: Energy breakdown by fuel type
- Stacked bar chart: Monthly energy use by category
- Line chart: Monthly heating and cooling demand

## How to Use

### Step 1: Enter Building Parameters
1. Open the `Inputs` sheet
2. Fill in all building envelope parameters (Section A)
3. Enter ventilation parameters (Section B)
4. Set solar properties (Section C)
5. Define climate setpoints (Section D)
6. Enter internal gains (Section E)
7. Configure DHW system (Section F)
8. Select HVAC system types from dropdowns (Section G)
9. Enter monthly climate data (Section H)

### Step 2: Review Results
1. Go to the `Results` sheet to see annual totals and breakdowns
2. Check the `Charts` sheet for visualizations
3. Review the `Calculations` sheet for detailed monthly breakdowns

### Step 3: Modify Scenarios
- Change system types in Section G to see fuel allocation changes
- Adjust building parameters to see impact on energy use
- Modify monthly climate data for different locations

## Key Features

### Data Validation
- System type dropdowns prevent invalid entries
- All numeric inputs accept decimal values

### Automatic Calculations
- All formulas update automatically when inputs change
- No manual calculation required

### Fuel Type Mapping
The workbook automatically maps system types to fuel types:
- Gas boiler → Natural gas
- Oil boiler → Oil
- Heat pump → Electricity
- Air conditioner → Electricity
- Electric water heater → Electricity
- etc.

### System Efficiency
- Heating/Cooling/DHW purchased energy = Delivered energy / Efficiency (or COP)
- Accounts for different efficiency types (thermal efficiency vs COP)

## Default Values

The workbook comes pre-filled with default values based on a typical residential building in Central Europe:
- Floor area: 200 m²
- Heating: Gas boiler (90% efficiency)
- Cooling: Air conditioner (COP 3.0)
- DHW: Gas water heater (85% efficiency)

## Formula Accuracy

All formulas match the Python implementation exactly:
- ISO 13790 quasi-steady-state heat balance method
- Gain utilization factor calculation
- Monthly timestep calculations
- System efficiency accounting

## Troubleshooting

### #REF! Errors
- Check that all Inputs sheet references are correct
- Ensure monthly climate data (Section H) is complete

### #DIV/0! Errors
- Check that floor area is not zero
- Verify system efficiencies are not zero

### Incorrect Results
- Verify all inputs are in correct units (see column C for unit hints)
- Check that monthly climate data rows match (Jan-Dec)
- Ensure system type dropdowns match expected values

## Regenerating the Workbook

If you need to regenerate the workbook (e.g., after formula fixes):

```bash
cd excel_version
source venv/bin/activate  # or create venv if needed
python create_excel_workbook.py
```

This will create/overwrite `Building_Energy_Calculator.xlsx`.

**Note**: The workbook uses named ranges (e.g., `Input_floor_area`, `Monthly_Temps`) for robust cell referencing. You can see all named ranges in Excel via Formulas → Name Manager.

## Notes

- The workbook uses monthly calculations (12 timesteps), not hourly
- All energy values are in kWh
- Temperature values are in °C
- The workbook is designed for presentation - consider protecting calculation cells before sharing
- Charts automatically update when data changes

## Future Enhancements

Potential additions (not yet implemented):
- Hourly EPW file import
- Carbon calculations
- Cost analysis
- Sensitivity analysis tools
- Building templates
