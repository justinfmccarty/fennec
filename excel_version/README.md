# Building Energy Calculator - Excel Version

## Project Overview

This project translates the Flask-based Building Energy Use Estimate web application into a standalone Excel workbook suitable for client meetings and presentations. The Excel version should replicate the core functionality of the web application while being portable, easy to use, and visually presentable.

## Source Application Context

### Original Flask Application
- **Location**: `/Users/jmccarty/GitHub/fennec/application/`
- **Purpose**: Web-based building energy calculator using ISO 13790 quasi-steady-state heat balance method
- **Key Features**:
  - Hourly calculations (8,760 timesteps) using EPW weather files
  - Monthly calculations (12 timesteps) using manual climate inputs
  - Five energy use categories: Heating, Cooling, DHW, Lighting, Equipment
  - System efficiency accounting (delivered vs purchased energy)
  - Fuel type breakdown (natural gas, oil, electricity, wood pellets, biogas, coal, PV electricity)
  - End-use × fuel matrix for carbon calculations

### Excel Version Goals
1. **Client Meeting Tool**: Portable, professional Excel workbook
2. **Simplified Interface**: Easy-to-use input sections with clear organization
3. **Visual Results**: Charts and formatted tables for presentations
4. **Monthly Focus**: Start with monthly calculations (12 timesteps) - simpler than hourly
5. **Complete Energy Accounting**: All five energy uses with fuel breakdown
6. **System Efficiency**: Account for HVAC/DHW equipment efficiency

---

## Calculation Methods

### 1. Space Heating (ISO 13790)

**Core Equation:**
```
Q_H = Q_T + Q_V - η_g × (Q_i + Q_s)
```

**Where:**
- `Q_H` = Net heating demand (kWh/month)
- `Q_T` = Transmission heat losses (kWh/month)
- `Q_V` = Ventilation heat losses (kWh/month)
- `Q_i` = Internal heat gains (kWh/month)
- `Q_s` = Solar heat gains (kWh/month)
- `η_g` = Gain utilization factor (0-1)

**Transmission Losses (Q_T):**
```
Q_T = H_T × (T_indoor - T_outdoor) × hours_in_month
H_T = (A_opaque × U_opaque) + (A_window × U_window)
```
- `H_T` = Heat transfer coefficient (W/K)
- `A_opaque` = Opaque envelope area (m²)
- `U_opaque` = U-value of opaque surfaces (W/m²K)
- `A_window` = Window area (m²)
- `U_window` = U-value of windows (W/m²K)

**Ventilation Losses (Q_V):**
```
Q_V = H_V × (T_indoor - T_outdoor) × hours_in_month
H_V = ρ × c_p × Vdot_th × floor_area
Vdot_th = outdoor_air_flow × (1 - heat_recovery) + infiltration
```
- `H_V` = Ventilation heat transfer coefficient (W/K)
- `ρ` = Air density = 1.2 kg/m³
- `c_p` = Specific heat of air = 1005 J/(kg·K)
- `Vdot_th` = Thermally effective air flow rate (m³/h per m²)
- `outdoor_air_flow` = Mechanical ventilation rate (m³/h per m²)
- `heat_recovery` = Heat recovery efficiency (0-1)
- `infiltration` = Uncontrolled air leakage (m³/h per m²)

**Solar Gains (Q_s):**
```
Q_s = A_window × g_value × shading_factor × form_factor × solar_radiation
```
- `g_value` = Solar heat gain coefficient (0-1)
- `shading_factor` = External shading reduction (0-1)
- `form_factor` = Orientation/tilt correction (0-1, monthly)
- `solar_radiation` = Monthly solar radiation (kWh/m²)

**Internal Gains (Q_i):**
```
Q_i = (people_heat_gain × people_hours) + 
      (lighting_power × lighting_hours) + 
      (equipment_power × equipment_hours)
```
- All values in W and hours/month

**Gain Utilization Factor (η_g):**
```
γ = (Q_i + Q_s) / (Q_T + Q_V)  [gain-to-loss ratio]

If γ ≤ 0:
    η_g = 0
Else if γ < 1:
    η_g = 1
Else:
    a = 1 + (time_constant / 15)
    η_g = (1 - γ^a) / (1 - γ^(a+1))
```
- `time_constant` = Building thermal mass (hours, typically 50-250)

**Excel Implementation:**
- Calculate Q_T, Q_V, Q_s, Q_i for each month
- Calculate γ and η_g for each month
- Calculate Q_H = Q_T + Q_V - η_g × (Q_i + Q_s)
- Sum monthly Q_H for annual total

---

### 2. Space Cooling

**Core Equation:**
```
Q_C = Q_T + Q_V + Q_i + Q_s  [when T_outdoor > T_cooling_setpoint]
Q_C = 0  [when T_outdoor ≤ T_cooling_setpoint]
```

**Key Differences from Heating:**
- All gains (solar + internal) ADD to cooling load
- No utilization factor (gains always contribute)
- Only active when outdoor temp exceeds cooling setpoint

**Excel Implementation:**
- Use same Q_T, Q_V, Q_i, Q_s calculations as heating
- Check: IF(T_outdoor > T_cooling_setpoint, Q_T + Q_V + Q_i + Q_s, 0)
- Sum monthly Q_C for annual total

---

### 3. Domestic Hot Water (DHW)

**Core Equation:**
```
Q_DHW = Q_heating + Q_storage + Q_distribution
```

**Water Heating Energy (Q_heating):**
```
Q_heating = m × c × ΔT × days_in_month
m = daily_water_usage × days_in_month  [L]
c = 4186 J/(kg·K) = 1.163 Wh/(L·K)  [water specific heat]
ΔT = dhw_setpoint - cold_water_temp  [°C]
```
- Convert to kWh: divide by 1000

**Storage Losses (Q_storage):**
```
Q_storage = tank_standby_loss × days_in_month
```
- `tank_standby_loss` = kWh/day

**Distribution Losses (Q_distribution):**
```
Q_distribution = Q_heating × (1 - distribution_efficiency) / distribution_efficiency
```
- `distribution_efficiency` = Pipe system efficiency (0-1, typically 0.7-0.95)

**Excel Implementation:**
- Calculate Q_heating for each month (varies with cold water temp)
- Add constant Q_storage per month
- Calculate Q_distribution based on Q_heating
- Sum for Q_DHW per month

---

### 4. Lighting Energy

**Simple Calculation:**
```
E_lighting = (lighting_power × lighting_hours) / 1000  [kWh/month]
```

**Excel Implementation:**
- Direct multiplication: power (W) × hours/month ÷ 1000
- Sum monthly for annual total

---

### 5. Equipment/Plug Loads Energy

**Simple Calculation:**
```
E_equipment = (equipment_power × equipment_hours) / 1000  [kWh/month]
```

**Excel Implementation:**
- Direct multiplication: power (W) × hours/month ÷ 1000
- Sum monthly for annual total

---

## System Efficiency & Purchased Energy

### Delivered vs Purchased Energy

**Delivered Energy** = Thermal/cooling energy delivered to the space
- This is what the calculation methods above produce
- Example: 3,824 kWh/year heating demand

**Purchased Energy** = Energy you pay for (fuel/electricity)
```
Purchased Energy = Delivered Energy / System Efficiency
```

**Examples:**
- Gas boiler (90% efficiency): 3,824 / 0.90 = 4,249 kWh natural gas
- Heat pump (COP 3.0): 3,824 / 3.0 = 1,275 kWh electricity
- AC (COP 3.0): 1,245 / 3.0 = 415 kWh electricity

### Fuel Type Mapping

Each system type maps to a fuel source:

| System Type | Fuel Type |
|------------|-----------|
| Gas Boiler | natural_gas |
| Oil Boiler | oil |
| Electric Resistance | electricity |
| Heat Pump | electricity |
| Air Conditioner | electricity |
| Chiller | electricity |
| Gas Water Heater | natural_gas |
| Electric Water Heater | electricity |
| Heat Pump Water Heater | electricity |
| Wood Pellet Boiler | wood_pellets |
| Biogas Boiler | biogas |

**Excel Implementation:**
- Create dropdown for system type selection
- Auto-populate efficiency/COP based on system type
- Calculate purchased energy = delivered / efficiency
- Allocate to appropriate fuel column

---

## Excel Workbook Structure

### Recommended Sheet Layout

#### Sheet 1: "Inputs"
**Section A: Building Envelope**
- Floor area (m²)
- Opaque area (m²)
- Window area (m²)
- U-value opaque (W/m²K)
- U-value windows (W/m²K)

**Section B: Ventilation**
- Outdoor air flow (m³/h/m²)
- Infiltration (m³/h/m²)
- Heat recovery efficiency (0-1)

**Section C: Solar**
- G-value (0-1)
- Shading factor (0-1)

**Section D: Climate & Setpoints**
- Heating setpoint (°C)
- Cooling setpoint (°C)
- Time constant (hours)

**Section E: Internal Gains**
- People heat gain (W)
- People hours (h/month) - can be same for all months or vary
- Lighting power (W)
- Lighting hours (h/month)
- Equipment power (W)
- Equipment hours (h/month)

**Section F: DHW**
- Daily water usage (L/day)
- DHW setpoint (°C)
- Storage tank volume (L) - informational
- Tank standby loss (kWh/day)
- Distribution efficiency (0-1)

**Section G: HVAC Systems**
- Heating system type (dropdown)
- Heating efficiency/COP
- Cooling system type (dropdown)
- Cooling COP
- DHW system type (dropdown)
- DHW efficiency/COP

**Section H: Monthly Climate Data (12 rows)**
- Month name
- Outdoor temperature (°C)
- Solar radiation (kWh/m²)
- Form factor (0-1)
- Cold water temperature (°C)
- Days in month
- Hours in month

---

#### Sheet 2: "Calculations"
**Monthly Calculation Table (12 rows × many columns)**

**Columns:**
1. Month (Jan-Dec)
2. Days in month
3. Hours in month
4. T_outdoor (°C)
5. Solar radiation (kWh/m²)
6. Form factor
7. T_cold_water (°C)

**Heating Calculations:**
8. H_T (W/K)
9. H_V (W/K)
10. Q_T (kWh) = H_T × (T_heating_setpoint - T_outdoor) × hours
11. Q_V (kWh) = H_V × (T_heating_setpoint - T_outdoor) × hours
12. Q_s (kWh) = window_area × g_value × shading_factor × form_factor × solar_radiation
13. Q_i (kWh) = (people_heat + lighting_heat + equipment_heat) × hours
14. γ (gain/loss ratio) = (Q_i + Q_s) / (Q_T + Q_V)
15. η_g (utilization factor) = IF formula based on γ
16. Q_H_delivered (kWh) = Q_T + Q_V - η_g × (Q_i + Q_s)

**Cooling Calculations:**
17. Q_C_delivered (kWh) = IF(T_outdoor > T_cooling_setpoint, Q_T + Q_V + Q_i + Q_s, 0)
   - Note: Use cooling setpoint for Q_T and Q_V

**DHW Calculations:**
18. ΔT (°C) = dhw_setpoint - T_cold_water
19. Q_heating (kWh) = daily_water_usage × days × 1.163 × ΔT / 1000
20. Q_storage (kWh) = tank_standby_loss × days
21. Q_distribution (kWh) = Q_heating × (1 - dist_eff) / dist_eff
22. Q_DHW_delivered (kWh) = Q_heating + Q_storage + Q_distribution

**Lighting & Equipment:**
23. E_lighting (kWh) = lighting_power × lighting_hours / 1000
24. E_equipment (kWh) = equipment_power × equipment_hours / 1000

**Purchased Energy (by Fuel):**
25. Heating purchased (kWh) = Q_H_delivered / heating_efficiency
26. Cooling purchased (kWh) = Q_C_delivered / cooling_efficiency
27. DHW purchased (kWh) = Q_DHW_delivered / dhw_efficiency
28. Lighting purchased (kWh) = E_lighting (always electricity)
29. Equipment purchased (kWh) = E_equipment (always electricity)

**Fuel Allocation (create columns for each fuel):**
30. Natural gas (kWh) = IF(heating_fuel="natural_gas", heating_purchased, 0) + IF(dhw_fuel="natural_gas", dhw_purchased, 0)
31. Oil (kWh) = IF(heating_fuel="oil", heating_purchased, 0)
32. Electricity (kWh) = IF(heating_fuel="electricity", heating_purchased, 0) + IF(cooling_fuel="electricity", cooling_purchased, 0) + IF(dhw_fuel="electricity", dhw_purchased, 0) + lighting_purchased + equipment_purchased
33. Wood pellets (kWh) = IF(heating_fuel="wood_pellets", heating_purchased, 0)
34. Biogas (kWh) = IF(heating_fuel="biogas", heating_purchased, 0)
35. Coal (kWh) = IF(heating_fuel="coal", heating_purchased, 0)
36. PV electricity (kWh) = 0 (future feature)

**Totals:**
37. Total delivered (kWh) = Q_H + Q_C + Q_DHW + E_lighting + E_equipment
38. Total purchased (kWh) = Sum of all fuel columns

---

#### Sheet 3: "Results Summary"
**Annual Totals Section:**
- Total delivered energy (kWh/year)
- Total purchased energy (kWh/year)
- Specific energy use (kWh/m²/year)
- Floor area (m²) reference

**Energy Breakdown by End Use:**
- Heating: delivered (kWh), purchased (kWh), % of total
- Cooling: delivered (kWh), purchased (kWh), % of total
- DHW: delivered (kWh), purchased (kWh), % of total
- Lighting: purchased (kWh), % of total
- Equipment: purchased (kWh), % of total

**Energy Breakdown by Fuel Type:**
- Natural gas: total (kWh), % of total
  - Breakdown: heating (kWh), cooling (kWh), DHW (kWh), lighting (kWh), equipment (kWh)
- Oil: total (kWh), % of total
  - Breakdown: heating, cooling, DHW, lighting, equipment
- Electricity: total (kWh), % of total
  - Breakdown: heating, cooling, DHW, lighting, equipment
- Wood pellets: total (kWh), % of total
- Biogas: total (kWh), % of total
- Coal: total (kWh), % of total
- PV electricity: total (kWh), % of total

**Monthly Summary Table:**
- 12 rows (Jan-Dec)
- Columns: Heating, Cooling, DHW, Lighting, Equipment, Total (all in kWh)

---

#### Sheet 4: "Charts"
**Recommended Visualizations:**
1. **Pie Chart**: Energy breakdown by end use (%)
2. **Pie Chart**: Energy breakdown by fuel type (%)
3. **Stacked Bar Chart**: Monthly energy use (all 5 categories)
4. **Line Chart**: Monthly heating and cooling demand
5. **Bar Chart**: Fuel type totals with end-use breakdown (stacked)

---

## Key Excel Formulas Reference

### Gain Utilization Factor (η_g)
```
=IF(gamma<=0, 0, 
   IF(gamma<1, 1, 
      (1-gamma^(1+time_constant/15))/(1-gamma^(2+time_constant/15))
   )
)
```
Where `gamma` = (Q_i + Q_s) / (Q_T + Q_V)

### Transmission Loss Coefficient (H_T)
```
=opaque_area * u_value_opaque + window_area * u_value_window
```

### Ventilation Loss Coefficient (H_V)
```
=1.2 * 1005 / 3600 * floor_area * (outdoor_air_flow * (1-heat_recovery) + infiltration)
```
Note: 1.2 = air density (kg/m³), 1005 = specific heat (J/kg·K), 3600 = seconds/hour

### Solar Gains (Q_s)
```
=window_area * g_value * shading_factor * form_factor * solar_radiation
```

### Cooling Check
```
=IF(T_outdoor > T_cooling_setpoint, Q_T + Q_V + Q_i + Q_s, 0)
```

### Fuel Allocation (Example: Natural Gas)
```
=IF(heating_fuel="natural_gas", heating_purchased, 0) + 
 IF(dhw_fuel="natural_gas", dhw_purchased, 0)
```

---

## Implementation Checklist

### Phase 1: Basic Structure
- [ ] Create workbook with 4 sheets: Inputs, Calculations, Results, Charts
- [ ] Set up Input sheet with all parameter sections
- [ ] Add data validation (dropdowns, number ranges)
- [ ] Format input sheet with clear sections and labels

### Phase 2: Monthly Calculations
- [ ] Implement heating calculation (Q_T, Q_V, Q_s, Q_i, η_g, Q_H)
- [ ] Implement cooling calculation (Q_C)
- [ ] Implement DHW calculation (Q_heating, Q_storage, Q_distribution)
- [ ] Implement lighting calculation
- [ ] Implement equipment calculation
- [ ] Test with sample data

### Phase 3: System Efficiency
- [ ] Add system type dropdowns
- [ ] Add efficiency/COP inputs
- [ ] Calculate purchased energy for each end use
- [ ] Map to fuel types
- [ ] Create fuel allocation columns

### Phase 4: Results Summary
- [ ] Calculate annual totals
- [ ] Create end-use breakdown table
- [ ] Create fuel breakdown table
- [ ] Create monthly summary table
- [ ] Format for presentation

### Phase 5: Visualizations
- [ ] Create pie chart for end-use breakdown
- [ ] Create pie chart for fuel breakdown
- [ ] Create stacked bar chart for monthly energy
- [ ] Create line chart for heating/cooling
- [ ] Format charts professionally

### Phase 6: Polish
- [ ] Add instructions/help text
- [ ] Add typical value ranges in comments
- [ ] Protect calculation cells (lock formulas)
- [ ] Add print-friendly formatting
- [ ] Test with multiple scenarios

---

## Default Values Reference

Use these as starting points for the Excel workbook:

**Building Envelope:**
- Floor area: 200 m²
- Opaque area: 470 m²
- Window area: 30 m²
- U-value opaque: 0.877 W/m²K
- U-value windows: 1.529 W/m²K

**Ventilation:**
- Outdoor air flow: 0.612 m³/h/m²
- Infiltration: 0.148 m³/h/m²
- Heat recovery: 0.334

**Solar:**
- G-value: 0.594
- Shading factor: 0.702

**Climate & Setpoints:**
- Heating setpoint: 20°C
- Cooling setpoint: 24°C
- Time constant: 160 hours

**Internal Gains:**
- People heat gain: 100 W
- People hours: 2920 h/month (same all months)
- Lighting power: 50 W
- Lighting hours: 2920 h/month
- Equipment power: 150 W
- Equipment hours: 8760 h/month

**DHW:**
- Daily water usage: 50 L/day
- DHW setpoint: 60°C
- Storage tank volume: 200 L
- Tank standby loss: 1.5 kWh/day
- Distribution efficiency: 0.85

**System Efficiencies:**
- Heating: Gas boiler, 0.90 efficiency
- Cooling: Air conditioner, 3.0 COP
- DHW: Gas water heater, 0.85 efficiency

**Monthly Climate (Central Europe example):**
| Month | Temp (°C) | Solar (kWh/m²) | Form Factor | Cold Water (°C) |
|-------|-----------|----------------|-------------|-----------------|
| Jan   | -1        | 20             | 0.84        | 8               |
| Feb   | 0         | 40             | 0.78        | 8               |
| Mar   | 4         | 80             | 0.69        | 9               |
| Apr   | 8         | 120            | 0.60        | 11              |
| May   | 13        | 150            | 0.63        | 13              |
| Jun   | 16        | 160            | 0.62        | 15              |
| Jul   | 18        | 155            | 0.63        | 16              |
| Aug   | 17        | 130            | 0.67        | 16              |
| Sep   | 14        | 95             | 0.66        | 14              |
| Oct   | 9         | 50             | 0.75        | 12              |
| Nov   | 4         | 25             | 0.75        | 10              |
| Dec   | 1         | 15             | 0.75        | 8               |

---

## Testing Scenarios

### Test Case 1: Standard Residential Building
- Use all default values above
- Expected results:
  - Heating: ~3,000-5,000 kWh/year
  - Cooling: ~500-2,000 kWh/year
  - DHW: ~2,000-3,000 kWh/year
  - Lighting: ~400-600 kWh/year
  - Equipment: ~1,300-2,000 kWh/year
  - Total: ~7,000-13,000 kWh/year

### Test Case 2: High-Performance Building
- Lower U-values (0.2 opaque, 0.8 windows)
- Higher heat recovery (0.75)
- Lower infiltration (0.05)
- Expected: 30-50% reduction in heating/cooling

### Test Case 3: Different Fuel Types
- Test oil boiler instead of gas
- Test heat pump instead of gas boiler
- Verify fuel allocation changes correctly

---

## Future Enhancements (Post-MVP)

1. **Hourly Mode**: Add EPW file import capability
2. **Carbon Calculations**: Add carbon intensity factors and calculate operational carbon
3. **Cost Analysis**: Add fuel prices and calculate annual costs
4. **Sensitivity Analysis**: Parametric study sheet
5. **Building Templates**: Pre-filled templates for common building types
6. **Export Functions**: Export results to PDF or CSV

---

## File References

**Source Code Location:**
- `/Users/jmccarty/GitHub/fennec/application/`

**Key Python Files:**
- `heating_calc.py` - Monthly heating calculation
- `cooling_calc.py` - Monthly cooling calculation
- `dhw_calc.py` - DHW calculation
- `energy_summary.py` - Energy aggregation
- `app.py` - Main application (contains defaults and fuel mapping)

**Documentation:**
- `README.md` - Application overview
- `ARCHITECTURE.md` - System architecture and data flow
- `DATAFLOW_QUICK.md` - Quick reference for data flow

---

## Notes for AI Agent (Composer)

### Key Priorities
1. **Accuracy First**: Ensure all formulas match the Python implementation exactly
2. **User Experience**: Make it intuitive for non-technical users
3. **Visual Appeal**: Professional formatting suitable for client presentations
4. **Flexibility**: Allow easy modification of inputs without breaking formulas

### Common Pitfalls to Avoid
1. **Circular References**: Be careful with formula dependencies
2. **Unit Conversions**: Watch for W vs kW, J vs kWh conversions
3. **Division by Zero**: Add IFERROR or IF checks for edge cases
4. **Month-Specific Logic**: Ensure formulas work for all 12 months (different days/hours)

### Formula Testing Strategy
1. Start with one month calculation
2. Verify against Python output for same inputs
3. Copy formulas to all 12 months
4. Check annual totals match
5. Test edge cases (very cold/hot months, zero values)

### Excel Best Practices
- Use named ranges for key inputs (easier formulas, less error-prone)
- Group related sections with Excel grouping
- Use data validation for dropdowns and input ranges
- Lock calculation cells (protect sheet, allow only input editing)
- Add comments explaining complex formulas
- Use consistent formatting (colors, fonts, borders)

---

**Version**: 1.0.0  
**Created**: January 2025  
**Status**: Initial specification for Excel translation project


