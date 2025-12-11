# Excel Translation - Quick Reference

## Core Formulas Cheat Sheet

### Constants
```
Air density (ρ) = 1.2 kg/m³
Air specific heat (c_p) = 1005 J/(kg·K)
Water specific heat = 4186 J/(kg·K) = 1.163 Wh/(L·K)
```

### Heat Transfer Coefficients

**H_T (Transmission):**
```
= opaque_area * u_value_opaque + window_area * u_value_window
```

**H_V (Ventilation):**
```
= 1.2 * 1005 / 3600 * floor_area * (outdoor_air_flow * (1 - heat_recovery) + infiltration)
```
Note: `/3600` converts J to Wh

### Monthly Energy Components

**Q_T (Transmission Loss):**
```
= H_T * (T_heating_setpoint - T_outdoor) * hours_in_month / 1000
```

**Q_V (Ventilation Loss):**
```
= H_V * (T_heating_setpoint - T_outdoor) * hours_in_month / 1000
```

**Q_s (Solar Gain):**
```
= window_area * g_value * shading_factor * form_factor * solar_radiation
```

**Q_i (Internal Gain):**
```
= (people_heat_gain * people_hours + 
   lighting_power * lighting_hours + 
   equipment_power * equipment_hours) / 1000
```

### Gain Utilization Factor (η_g)

```
gamma = (Q_i + Q_s) / (Q_T + Q_V)

=IF(gamma<=0, 0,
   IF(gamma<1, 1,
      (1-gamma^(1+time_constant/15))/(1-gamma^(2+time_constant/15))
   )
)
```

### Heating Demand

```
Q_H = Q_T + Q_V - η_g * (Q_i + Q_s)
```

### Cooling Demand

```
=IF(T_outdoor > T_cooling_setpoint, 
   Q_T + Q_V + Q_i + Q_s, 
   0)
```

### DHW Components

**Q_heating:**
```
= daily_water_usage * days_in_month * 1.163 * (dhw_setpoint - T_cold_water) / 1000
```

**Q_storage:**
```
= tank_standby_loss * days_in_month
```

**Q_distribution:**
```
= Q_heating * (1 - distribution_efficiency) / distribution_efficiency
```

**Q_DHW:**
```
= Q_heating + Q_storage + Q_distribution
```

### Purchased Energy

```
heating_purchased = Q_H_delivered / heating_efficiency
cooling_purchased = Q_C_delivered / cooling_efficiency
dhw_purchased = Q_DHW_delivered / dhw_efficiency
```

### Fuel Allocation (Natural Gas Example)

```
=IF(heating_fuel="natural_gas", heating_purchased, 0) + 
 IF(dhw_fuel="natural_gas", dhw_purchased, 0)
```

### Electricity (Always)

```
=IF(heating_fuel="electricity", heating_purchased, 0) + 
 IF(cooling_fuel="electricity", cooling_purchased, 0) + 
 IF(dhw_fuel="electricity", dhw_purchased, 0) + 
 lighting_purchased + 
 equipment_purchased
```

## Sheet Structure Quick Guide

### Inputs Sheet
- A1-A50: Building envelope parameters
- B1-B30: Ventilation parameters
- C1-C20: Solar parameters
- D1-D30: Climate & setpoints
- E1-E40: Internal gains
- F1-F30: DHW parameters
- G1-G30: HVAC systems
- H1-H12: Monthly climate data (12 rows)

### Calculations Sheet
- Row 1: Headers
- Rows 2-13: Monthly calculations (Jan-Dec)
- Columns: Time → Heating → Cooling → DHW → Lighting → Equipment → Purchased → Fuel allocation

### Results Sheet
- Annual totals (top)
- End-use breakdown (middle)
- Fuel breakdown (middle)
- Monthly summary table (bottom)

### Charts Sheet
- Pie charts for breakdowns
- Stacked bar for monthly
- Line chart for heating/cooling

## Testing Checklist

- [ ] One month calculation matches Python output
- [ ] All 12 months calculate correctly
- [ ] Annual totals match Python
- [ ] Fuel allocation works for different system types
- [ ] Edge cases handled (zero values, extreme temps)
- [ ] Charts update when inputs change
- [ ] Formatting is professional
- [ ] Protected cells prevent accidental edits


