# Reference Test Cases for Validation

This document provides reference input/output sets for validating the Excel workbook calculations. These test cases are based on published examples from ISO 13790, ASHRAE 140 BESTEST, and academic research.

---

## Test Case 1: ISO 13790 Annex J - Single Office Room

**Source**: ISO 13790:2008 Annex J (Test Case 6 from EN 15265)

### Building Parameters

**Dimensions:**
- Length: 3.6 m
- Depth: 5.5 m
- Height: 2.8 m
- Floor area: 19.8 m²

**Surface Areas:**
- External wall (including window): 10.08 m²
- Window glazing: 7.0 m²
- Opaque wall area: 10.08 - 7.0 = 3.08 m²

**Thermal Characteristics:**
- Heat transfer coefficient by transmission (H_tr,adj): 18.2 W/K
- Ventilation rate: 1.0 air change per hour
- Operational hours: 08:00 to 18:00 on weekdays

**Note**: This is a simplified office room example. For full validation, you may need to adapt it to monthly calculation format.

---

## Test Case 2: Residential Building - Sicily, Italy

**Source**: AIMS Press study on multi-story residential building

### Input Parameters

**Building Characteristics:**
- Net floor area: 3,189 m²
- Heated gross volume: 12,580.88 m³
- Surface-to-volume ratio (S/V): 0.417 m⁻¹

**Thermal Transmittance (U-values):**
- External walls: 0.43 W/m²·K
- Roof slab: 0.41 W/m²·K
- Ground floor: 0.43 W/m²·K
- Glazing surfaces: 3.16 W/m²·K

**Ventilation:**
- Ventilation rate: 0.30 air changes per hour

### Expected Output

**Annual Heating Energy Need:**
- Q_H: 155.55 MWh = 155,550 kWh
- Specific heating demand: 48.8 kWh/m²·year

**Note**: This is for a large multi-story building. Scale down proportionally for smaller test cases.

---

## Test Case 3: ASHRAE 140 BESTEST Case 600 - Low-Mass Residential

**Source**: ASHRAE Standard 140 (BESTEST)

### Input Parameters

**Building Geometry:**
- Low-mass residential building
- Base case configuration

**Construction Materials:**
- Exterior walls:
  - U-value: 0.514 W/m²·K
  - Weight: 16.9 kg/m²
- Roof:
  - U-value: 0.318 W/m²·K
  - Weight: 20.9 kg/m²
- Windows:
  - U-value: 2.72 W/m²·K
  - Solar Heat Gain Coefficient (SHGC): 0.788

**Internal Loads:**
- Total: 200 W
- 60% radiative, 40% convective
- All sensible heat

**HVAC System:**
- Ideal system (100% convective heating/cooling)
- No losses
- Perfect control

**Infiltration:**
- 0.5 air changes per hour (ACH)

### Expected Outputs (Acceptable Ranges)

**Annual Heating Load:**
- Range: 4.296 MWh to 5.709 MWh
- (4,296 kWh to 5,709 kWh)

**Annual Cooling Load:**
- Range: 6.137 MWh to 7.964 MWh
- (6,137 kWh to 7,964 kWh)

**Peak Heating Load:**
- Range: 3.437 kW to 4.354 kW

**Peak Cooling Load:**
- Range: 5.965 kW to 6.827 kW

---

## Test Case 4: Simplified Residential Building (Adapted for Monthly Method)

This test case is adapted from the above examples to work with the monthly calculation method used in the Excel workbook.

### Input Parameters

**Building Envelope:**
- Floor area: 200 m²
- Opaque area: 470 m²
- Window area: 30 m²
- U-value opaque: 0.877 W/m²·K
- U-value windows: 1.529 W/m²·K

**Ventilation:**
- Outdoor air flow: 0.612 m³/h/m²
- Infiltration: 0.148 m³/h/m²
- Heat recovery efficiency: 0.334

**Solar:**
- G-value (SHGC): 0.594
- Shading factor: 0.702

**Climate & Setpoints:**
- Heating setpoint: 20°C
- Cooling setpoint: 24°C
- Time constant: 160 hours

**Internal Gains:**
- People heat gain: 100 W
- People hours: 2920 h/month
- Lighting power: 50 W
- Lighting hours: 2920 h/month
- Equipment power: 150 W
- Equipment hours: 8760 h/month

**DHW:**
- Daily water usage: 50 L/day
- DHW setpoint: 60°C
- Tank standby loss: 1.5 kWh/day
- Distribution efficiency: 0.85

**HVAC Systems:**
- Heating: Gas boiler, 90% efficiency
- Cooling: Air conditioner, COP 3.0
- DHW: Gas water heater, 85% efficiency

**Monthly Climate Data (Central Europe example):**

| Month | Temp (°C) | Solar (kWh/m²) | Form Factor | Cold Water (°C) | Days | Hours |
|-------|-----------|----------------|-------------|-----------------|------|-------|
| Jan   | -1        | 20             | 0.84        | 8               | 31   | 744   |
| Feb   | 0         | 40             | 0.78        | 8               | 28   | 672   |
| Mar   | 4         | 80             | 0.69        | 9               | 31   | 744   |
| Apr   | 8         | 120            | 0.60        | 11              | 30   | 720   |
| May   | 13        | 150            | 0.63        | 13              | 31   | 744   |
| Jun   | 16        | 160            | 0.62        | 15              | 30   | 720   |
| Jul   | 18        | 155            | 0.63        | 16              | 31   | 744   |
| Aug   | 17        | 130            | 0.67        | 16              | 31   | 744   |
| Sep   | 14        | 95             | 0.66        | 14              | 30   | 720   |
| Oct   | 9         | 50             | 0.75        | 12              | 31   | 744   |
| Nov   | 4         | 25             | 0.75        | 10              | 30   | 720   |
| Dec   | 1         | 15             | 0.75        | 8               | 31   | 744   |

### Expected Outputs (Approximate)

**Annual Totals:**
- Total delivered energy: ~7,000-13,000 kWh/year
- Total purchased energy: ~8,000-15,000 kWh/year
- Specific energy use: ~40-75 kWh/m²/year

**Breakdown by End Use (Approximate):**
- Heating: ~3,000-5,000 kWh/year (delivered)
- Cooling: ~500-2,000 kWh/year (delivered)
- DHW: ~2,000-3,000 kWh/year (delivered)
- Lighting: ~400-600 kWh/year
- Equipment: ~1,300-2,000 kWh/year

**Note**: These are approximate ranges. Exact values depend on the specific implementation of the gain utilization factor and other calculation details.

---

## Validation Procedure

### Step 1: Enter Test Case Inputs
1. Open the Excel workbook
2. Enter all input parameters from Test Case 4 (or your chosen test case)
3. Verify all monthly climate data is entered correctly

### Step 2: Check Intermediate Calculations
1. Go to Calculations sheet
2. Verify H_T and H_V are constant across all months
3. Check that Q_T, Q_V, Q_s, Q_i are calculated correctly for each month
4. Verify gamma and eta_g (utilization factor) calculations
5. Check that Q_H, Q_C, Q_DHW are reasonable

### Step 3: Verify Annual Totals
1. Go to Results sheet
2. Check annual totals match expected ranges
3. Verify specific energy use is reasonable (typically 30-150 kWh/m²/year for residential)

### Step 4: Compare with Python Implementation
1. Run the Flask application with the same inputs
2. Compare annual totals
3. Compare monthly breakdowns
4. Differences should be minimal (< 1% typically acceptable)

### Step 5: Check Fuel Allocation
1. Verify purchased energy calculations (delivered / efficiency)
2. Check fuel allocation matches system types
3. Ensure electricity includes lighting and equipment

---

## Known Calculation Ranges

Based on typical residential buildings:

**Specific Heating Demand:**
- Poor insulation: 100-200 kWh/m²/year
- Standard insulation: 50-100 kWh/m²/year
- Good insulation: 20-50 kWh/m²/year
- Excellent insulation: < 20 kWh/m²/year

**Specific Cooling Demand:**
- Moderate climate: 10-30 kWh/m²/year
- Hot climate: 30-80 kWh/m²/year

**Specific Total Energy:**
- Standard residential: 50-150 kWh/m²/year
- High-performance: 20-50 kWh/m²/year

---

## References

1. ISO 13790:2008 - Energy performance of buildings — Calculation of energy use for space heating and cooling
2. ASHRAE Standard 140-2017 - Standard Method of Test for the Evaluation of Building Energy Analysis Computer Programs
3. AIMS Press study on residential building energy calculation in Sicily, Italy
4. EN 15265 - Energy performance of buildings — Calculation of energy needs for space heating and cooling using dynamic methods

---

## Notes

- These test cases are provided for validation purposes
- Results may vary slightly due to implementation differences
- The monthly method in ISO 13790 is an approximation; exact results depend on specific formula implementations
- For critical applications, compare against multiple test cases and the Python implementation
- Consider seasonal variations and edge cases (very cold/hot months)
