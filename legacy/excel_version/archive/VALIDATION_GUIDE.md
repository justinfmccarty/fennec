# Excel Workbook Validation Guide

This guide helps you validate that the Excel workbook calculations are correct by comparing against reference test cases and the Python implementation.

## Quick Validation Checklist

- [ ] Open Excel workbook
- [ ] Enter Test Case 4 inputs (from `test_case_4_inputs.csv`)
- [ ] Enter monthly climate data (from `test_case_4_monthly_climate.csv`)
- [ ] Check Results sheet for annual totals
- [ ] Compare with Python Flask app output
- [ ] Verify formulas in Calculations sheet
- [ ] Check charts display correctly

## Step-by-Step Validation

### 1. Prepare Test Data

**Option A: Use CSV files**
- Open `test_case_4_inputs.csv` and copy values to Inputs sheet
- Open `test_case_4_monthly_climate.csv` and copy to Section H

**Option B: Use default values**
- The workbook comes pre-filled with Test Case 4 default values
- Verify they match the reference data

### 2. Verify Input Sheet

Check that all inputs are entered correctly:
- Building envelope parameters (Section A)
- Ventilation parameters (Section B)
- Solar properties (Section C)
- Climate setpoints (Section D)
- Internal gains (Section E)
- DHW parameters (Section F)
- HVAC systems (Section G)
- Monthly climate data (Section H)

### 3. Check Calculations Sheet

**Constant Values (should be same for all months):**
- H_T (Transmission coefficient): Should be ~47-50 W/K
- H_V (Ventilation coefficient): Should be ~15-20 W/K

**Monthly Values (should vary by month):**
- Q_T (Transmission loss): Higher in winter, lower in summer
- Q_V (Ventilation loss): Higher in winter, lower in summer
- Q_s (Solar gain): Higher in summer months
- Q_i (Internal gain): Constant if hours are same
- gamma (gain/loss ratio): Varies by month
- eta_g (utilization factor): Should be 0-1, varies by month
- Q_H (Heating demand): Should be highest in winter, zero in summer
- Q_C (Cooling demand): Should be highest in summer, zero in winter

**Sanity Checks:**
- Heating demand should be positive in cold months
- Cooling demand should be positive in hot months
- Utilization factor should be between 0 and 1
- Purchased energy should be >= delivered energy (due to efficiency)

### 4. Verify Results Sheet

**Annual Totals:**
- Total delivered energy: Should be ~7,000-13,000 kWh/year
- Total purchased energy: Should be ~8,000-15,000 kWh/year
- Specific energy use: Should be ~40-75 kWh/m²/year

**End-Use Breakdown:**
- Heating: Largest component in cold climates
- Cooling: Smaller than heating in moderate climates
- DHW: Relatively constant year-round
- Lighting: Constant monthly
- Equipment: Constant monthly

**Fuel Breakdown:**
- Natural gas: Should include heating + DHW (if gas systems)
- Electricity: Should include cooling + lighting + equipment + (heating/DHW if electric)
- Other fuels: Should match system type selections

### 5. Compare with Python Implementation

**Run Python Flask App:**
```bash
cd application
python app.py
# Navigate to monthly estimator
# Enter same inputs
# Run calculation
# Compare results
```

**Key Comparisons:**
- Annual heating demand: Should match within 1%
- Annual cooling demand: Should match within 1%
- Annual DHW demand: Should match within 1%
- Monthly breakdowns: Should match closely
- Fuel allocation: Should match exactly

### 6. Test Edge Cases

**Very Cold Month:**
- Set January temp to -10°C
- Heating demand should increase significantly
- Cooling demand should be zero

**Very Hot Month:**
- Set July temp to 30°C
- Cooling demand should increase significantly
- Heating demand should be zero

**Zero Gains:**
- Set all internal gains to zero
- Utilization factor should be 0
- Heating demand should equal losses

**High Gains:**
- Set very high internal gains
- Utilization factor should approach 1
- Heating demand should decrease

### 7. Verify Charts

**Charts Sheet:**
- Pie chart (End Use): Should show all 5 categories
- Pie chart (Fuel Type): Should show selected fuel types
- Stacked bar (Monthly): Should show seasonal patterns
- Line chart (Heating/Cooling): Should show inverse relationship

**Sanity Checks:**
- Charts should update when inputs change
- Percentages should sum to 100%
- Monthly patterns should be realistic

## Common Issues and Solutions

### Issue: Formulas show #REF! errors
**Solution:** Check that named ranges are created correctly. Go to Formulas → Name Manager and verify all `Input_*` and `Monthly_*` ranges exist.

### Issue: Results don't match Python output
**Solution:** 
1. Verify all inputs match exactly
2. Check monthly climate data is in correct order
3. Verify system efficiency values match
4. Check for rounding differences

### Issue: Negative heating/cooling demand
**Solution:** This shouldn't happen - check that MAX(0, ...) formulas are working. Negative values should be clamped to zero.

### Issue: Utilization factor > 1
**Solution:** Check eta_g formula. Should be clamped between 0 and 1.

### Issue: Purchased energy < Delivered energy
**Solution:** This shouldn't happen. Check efficiency values - should be <= 1 for thermal efficiency, or >= 1 for COP.

## Expected Calculation Ranges

Based on Test Case 4 (200 m² residential building, Central Europe climate):

| Metric | Expected Range |
|--------|----------------|
| Specific heating demand | 15-25 kWh/m²/year |
| Specific cooling demand | 2.5-10 kWh/m²/year |
| Specific DHW demand | 10-15 kWh/m²/year |
| Specific total energy | 35-60 kWh/m²/year |
| Heating season | Oct - Apr |
| Cooling season | May - Sep |

## Validation Report Template

After validation, document your findings:

```
Validation Date: __________
Excel Workbook Version: __________
Python Implementation Version: __________

Test Case Used: __________

Results Comparison:
- Annual Heating: Excel = _____, Python = _____, Difference = _____%
- Annual Cooling: Excel = _____, Python = _____, Difference = _____%
- Annual DHW: Excel = _____, Python = _____, Difference = _____%
- Annual Total: Excel = _____, Python = _____, Difference = _____%

Issues Found:
1. __________
2. __________

Status: [ ] Pass [ ] Fail [ ] Needs Review
```

## Next Steps

After successful validation:
1. Document any discrepancies
2. Update formulas if needed
3. Re-run validation
4. Update this guide with any new findings
