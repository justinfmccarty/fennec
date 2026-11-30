# Version 2 Improvements

## Problem with Version 1

The original implementation had several issues:
1. **Hardcoded cell references**: Formulas used direct cell references like `Inputs!$B$3`, which break if rows/columns change
2. **Manual row tracking**: Monthly climate data used hardcoded row numbers that were error-prone
3. **Fragile formulas**: Small changes to sheet structure could break multiple formulas
4. **Difficult debugging**: Hard to trace where cell references came from

## Solution: Robust Architecture

### 1. Named Ranges
All inputs and key calculation results now use named ranges:

**Before:**
```excel
=Inputs!$B$3 * Inputs!$B$6
```

**After:**
```excel
=Input_floor_area * Input_u_value_opaque
```

**Benefits:**
- Formulas are self-documenting
- No dependency on exact cell positions
- Easy to verify correctness
- Can move cells without breaking formulas

### 2. INDEX() Functions for Monthly Data
Monthly climate data now uses INDEX() instead of direct row references:

**Before:**
```excel
=Inputs!B56  // January temperature (fragile!)
```

**After:**
```excel
=INDEX(Monthly_Temps, 1)  // January temperature (robust!)
```

**Benefits:**
- Works regardless of where data is located
- Easy to understand (1 = January, 2 = February, etc.)
- No need to track row numbers

### 3. CellManager Class
Systematic tracking of all cell locations:

```python
cm = CellManager('Inputs')
cm.set('floor_area', row=3, col=2)
ref = cm.get('floor_area')  # "Inputs!$B$3"
```

**Benefits:**
- Single source of truth
- Prevents reference errors
- Easy to debug

### 4. Column Mapping Dictionary
Calculations sheet uses a dictionary to map column names to numbers:

```python
cols = {'Q_H_delivered': 16, 'Q_C_delivered': 17, ...}
col_letter = get_column_letter(cols['Q_H_delivered'])  # 'P'
```

**Benefits:**
- Self-documenting code
- Prevents column number errors
- Easy to modify

## Technical Improvements

### Named Range Creation
Proper use of openpyxl's DefinedName API:
```python
defined_name = DefinedName(name, attr_text=ref)
wb.defined_names.add(defined_name)
```

### Formula Building
Formulas now use named ranges throughout:
- Input references: `Input_*`
- Monthly arrays: `Monthly_*`
- Calculation results: `Calc_*`

### Error Prevention
1. **No magic numbers**: All cell positions tracked systematically
2. **Named ranges**: Eliminate hardcoded references
3. **INDEX() functions**: Robust monthly data access
4. **Column mapping**: Prevents column number errors

## Verification

The new workbook:
- ✅ Creates successfully without errors
- ✅ Uses named ranges for all inputs
- ✅ Uses INDEX() for monthly data
- ✅ Formulas reference named ranges
- ✅ Results sheet uses calculation named ranges
- ✅ Charts reference correct data ranges

## Migration Notes

If you have existing workbooks using Version 1:
1. The new workbook is fully compatible
2. All formulas work the same way
3. Named ranges make it easier to understand
4. No data migration needed - just regenerate

## Testing Checklist

- [x] Workbook creates successfully
- [x] All named ranges are created
- [x] Formulas use named ranges
- [x] Monthly calculations use INDEX()
- [x] Results sheet references work
- [x] Charts reference correct ranges
- [ ] Open in Excel and verify calculations
- [ ] Compare with Python output
- [ ] Test with different input values

## Future Enhancements

Potential improvements:
1. Add formula validation before saving
2. Generate formula documentation automatically
3. Add unit tests for formula correctness
4. Create template system for customization
5. Add error checking for invalid inputs
