# Excel Workbook Architecture - Version 2

## Overview

The Excel workbook generator uses a robust, systematic approach to ensure accurate cell references and maintainable code.

## Key Design Principles

### 1. Named Ranges
All key inputs and calculation results use named ranges instead of hardcoded cell references:
- **Input parameters**: `Input_floor_area`, `Input_heating_setpoint`, etc.
- **Monthly climate data**: `Monthly_Temps`, `Monthly_Solar`, `Monthly_FormFactor`, etc.
- **Calculation results**: `Calc_Q_H`, `Calc_Q_C`, `Calc_Total_Delivered`, etc.

**Benefits:**
- Formulas are more readable: `=Input_floor_area*2` vs `=Inputs!$B$3*2`
- Less error-prone: No need to track exact cell positions
- Easier to maintain: Change cell location without updating formulas

### 2. CellManager Class
Systematic tracking of cell locations:
```python
cm = CellManager('Inputs')
cm.set('floor_area', row=3, col=2)
ref = cm.get('floor_area')  # Returns "Inputs!$B$3"
```

**Benefits:**
- Single source of truth for cell locations
- Easy to debug and verify
- Prevents reference errors

### 3. INDEX() Functions for Monthly Data
Instead of hardcoded row references, monthly climate data uses INDEX():
```excel
=INDEX(Monthly_Temps, 1)  // January temperature
=INDEX(Monthly_Temps, 2)  // February temperature
```

**Benefits:**
- Works regardless of where data is located
- Easy to extend or modify
- More robust to sheet changes

### 4. Column Mapping Dictionary
The Calculations sheet uses a column mapping dictionary:
```python
cols = {'Q_H_delivered': 16, 'Q_C_delivered': 17, ...}
```

**Benefits:**
- Easy to reference columns by name
- Prevents column number errors
- Self-documenting code

## Formula Structure

### Input References
All formulas reference inputs using named ranges:
```excel
=Input_floor_area * Input_u_value_opaque
=Input_heating_setpoint - T_outdoor
```

### Monthly Calculations
Each month's calculation uses INDEX() to get climate data:
```excel
=INDEX(Monthly_Temps, 1)      // Month 1 (January)
=INDEX(Monthly_Solar, 1)      // Month 1 solar
=INDEX(Monthly_Hours, 1)      // Month 1 hours
```

### Cross-Sheet References
Results sheet references calculations using named ranges:
```excel
=SUM(Calc_Q_H)               // Sum of all heating
=SUM(Calc_Total_Delivered)    // Total delivered energy
```

## Sheet Dependencies

```
Inputs (named ranges)
    ↓
Calculations (formulas using named ranges)
    ↓
Results (formulas referencing Calculations named ranges)
    ↓
Charts (references Results sheet cells)
```

## Error Prevention

1. **No Hardcoded Row Numbers**: All monthly data uses INDEX()
2. **Named Ranges**: All inputs use named ranges
3. **Systematic Column Mapping**: Column positions tracked in dictionary
4. **CellManager**: All cell locations tracked systematically

## Testing Strategy

1. **Verify Named Ranges**: Check that all named ranges are created correctly
2. **Formula Validation**: Open in Excel and verify formulas calculate correctly
3. **Cross-Reference Check**: Ensure Results sheet references match Calculations columns
4. **Chart Data**: Verify charts reference correct data ranges

## Maintenance

### Adding a New Input Parameter
1. Add to `inputs_*` list in `create_inputs_sheet()`
2. Add to `DEFAULTS` dictionary
3. Named range is automatically created
4. Use `Input_parameter_name` in formulas

### Adding a New Calculation Column
1. Add header to `headers` list
2. Add to `cols` dictionary mapping
3. Create formula using column letter from mapping
4. Optionally create named range for results

### Modifying Monthly Climate Structure
1. Update `MONTHLY_CLIMATE` array
2. Named ranges automatically update
3. INDEX() functions continue to work

## Comparison with Version 1

| Feature | Version 1 | Version 2 |
|---------|-----------|-----------|
| Cell References | Hardcoded (`Inputs!$B$3`) | Named ranges (`Input_floor_area`) |
| Monthly Data | Direct row references | INDEX() functions |
| Cell Tracking | Manual | CellManager class |
| Error Risk | High (easy to break) | Low (systematic) |
| Maintainability | Low | High |
| Readability | Low | High |

## Future Improvements

1. **Formula Validation**: Add checks to ensure formulas are syntactically correct
2. **Unit Testing**: Test formulas against known Python outputs
3. **Template System**: Allow customization of sheet structure
4. **Documentation Generation**: Auto-generate formula documentation
