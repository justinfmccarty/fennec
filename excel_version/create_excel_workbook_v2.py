"""
Excel Workbook Generator for Building Energy Calculator - Version 2
Robust implementation using named ranges and systematic cell management
"""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import PieChart, BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.workbook.defined_name import DefinedName

# Constants
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
HOURS_IN_MONTH = [d * 24 for d in DAYS_IN_MONTH]

# Default values
DEFAULTS = {
    'floor_area': 200.0,
    'opaque_area': 470.0,
    'window_area': 30.0,
    'u_value_opaque': 0.877,
    'u_value_window': 1.529,
    'outdoor_air_flow': 0.612,
    'infiltration': 0.148,
    'heat_recovery': 0.334,
    'g_value': 0.594,
    'shading_factor': 0.702,
    'heating_setpoint': 20.0,
    'cooling_setpoint': 24.0,
    'time_constant': 160.0,
    'people_heat_gain': 100.0,
    'people_hours': 2920.0,
    'lighting_power': 50.0,
    'lighting_hours': 2920.0,
    'equipment_power': 150.0,
    'equipment_hours': 8760.0,
    'daily_water_usage': 50.0,
    'dhw_setpoint': 60.0,
    'storage_tank_volume': 200.0,
    'tank_standby_loss': 1.5,
    'distribution_efficiency': 0.85,
    'heating_system_type': 'gas_boiler',
    'heating_efficiency': 0.90,
    'cooling_system_type': 'air_conditioner',
    'cooling_efficiency': 3.0,
    'dhw_system_type': 'gas_water_heater',
    'dhw_efficiency': 0.85,
}

MONTHLY_CLIMATE = [
    {'temp': -1, 'solar': 20, 'form_factor': 0.84, 'cold_water': 8},
    {'temp': 0, 'solar': 40, 'form_factor': 0.78, 'cold_water': 8},
    {'temp': 4, 'solar': 80, 'form_factor': 0.69, 'cold_water': 9},
    {'temp': 8, 'solar': 120, 'form_factor': 0.60, 'cold_water': 11},
    {'temp': 13, 'solar': 150, 'form_factor': 0.63, 'cold_water': 13},
    {'temp': 16, 'solar': 160, 'form_factor': 0.62, 'cold_water': 15},
    {'temp': 18, 'solar': 155, 'form_factor': 0.63, 'cold_water': 16},
    {'temp': 17, 'solar': 130, 'form_factor': 0.67, 'cold_water': 16},
    {'temp': 14, 'solar': 95, 'form_factor': 0.66, 'cold_water': 14},
    {'temp': 9, 'solar': 50, 'form_factor': 0.75, 'cold_water': 12},
    {'temp': 4, 'solar': 25, 'form_factor': 0.75, 'cold_water': 10},
    {'temp': 1, 'solar': 15, 'form_factor': 0.75, 'cold_water': 8},
]

MONTHLY_CARBON_FACTOR = [
    400, 400, 400, 400, 400, 400, 400, 400, 400, 400, 400, 400
]

SYSTEM_TYPES = {
    'heating': ['gas_boiler', 'oil_boiler', 'electric_resistance', 'heat_pump', 'wood_pellet_boiler', 'biogas_boiler'],
    'cooling': ['air_conditioner', 'chiller', 'heat_pump_cooling'],
    'dhw': ['gas_water_heater', 'electric_water_heater', 'heat_pump_water_heater']
}


class CellManager:
    """Manages cell locations and provides reference methods."""
    
    def __init__(self, sheet_name):
        self.sheet_name = sheet_name
        self.locations = {}
    
    def set(self, key, row, col):
        """Set a cell location."""
        self.locations[key] = (row, col)
    
    def get(self, key):
        """Get cell reference string."""
        if key not in self.locations:
            raise KeyError(f"Cell location '{key}' not found")
        row, col = self.locations[key]
        col_letter = get_column_letter(col)
        return f"{self.sheet_name}!${col_letter}${row}"
    
    def get_relative(self, key, row_offset=0, col_offset=0):
        """Get relative cell reference."""
        if key not in self.locations:
            raise KeyError(f"Cell location '{key}' not found")
        row, col = self.locations[key]
        col_letter = get_column_letter(col + col_offset)
        return f"{self.sheet_name}!${col_letter}${row + row_offset}"
    
    def get_cell(self, key):
        """Get (row, col) tuple."""
        return self.locations.get(key)


class FormulaBuilder:
    """Helper class for building Excel formulas."""
    
    @staticmethod
    def ref(cell_ref):
        """Create a cell reference."""
        return cell_ref
    
    @staticmethod
    def sum_range(start_ref, end_ref):
        """Create SUM formula."""
        return f"=SUM({start_ref}:{end_ref})"
    
    @staticmethod
    def if_condition(condition, true_val, false_val):
        """Create IF formula."""
        return f"=IF({condition}, {true_val}, {false_val})"
    
    @staticmethod
    def max(*values):
        """Create MAX formula."""
        vals = ",".join(str(v) for v in values)
        return f"=MAX({vals})"


def create_named_range(wb, name, ref, scope=None):
    """Create a named range in the workbook."""
    # openpyxl's defined_names dict accepts string references directly
    if scope is None:
        wb.defined_names.add(DefinedName(name, attr_text=ref))
    else:
        scope.defined_names.add(DefinedName(name, attr_text=ref))

# Default efficiency/COP values for each system type
SYSTEM_EFFICIENCIES = {
    # Heating systems
    'gas_boiler': 0.90,
    'oil_boiler': 0.85,
    'electric_resistance': 1.0,
    'heat_pump': 3.0,
    'wood_pellet_boiler': 0.85,
    'biogas_boiler': 0.90,
    # Cooling systems
    'air_conditioner': 3.0,
    'chiller': 4.0,
    'heat_pump_cooling': 3.5,
    # DHW systems
    'gas_water_heater': 0.85,
    'electric_water_heater': 0.95,
    'heat_pump_water_heater': 2.5,
}

def create_lists_sheet(wb):
    """Create a hidden sheet with dropdown list options."""
    ws = wb.create_sheet('_Lists', 0)  # Underscore makes it less visible
    # ws.sheet_state = 'hidden'  # Hide the sheet
    
    # Heating system types
    row = 1
    ws.cell(row, 1).value = 'Heating Systems'
    heating_start_row = 1
    for i, sys_type in enumerate(SYSTEM_TYPES['heating'], start=1):
        ws.cell(row + i, 1).value = sys_type
        ws.cell(heating_start_row + i, 2).value = SYSTEM_EFFICIENCIES[sys_type]
    heating_end_row = heating_start_row + len(SYSTEM_TYPES['heating']) - 1
    
    # Cooling system types
    row = 10
    ws.cell(row, 1).value = 'Cooling Systems'
    cooling_start_row = row
    for i, sys_type in enumerate(SYSTEM_TYPES['cooling'], start=1):
        ws.cell(row + i, 1).value = sys_type
        ws.cell(cooling_start_row + i, 2).value = SYSTEM_EFFICIENCIES[sys_type]
    cooling_end_row = cooling_start_row + len(SYSTEM_TYPES['cooling']) - 1
    
    # DHW system types
    row = 20
    ws.cell(row, 1).value = 'DHW Systems'
    dhw_start_row = row
    for i, sys_type in enumerate(SYSTEM_TYPES['dhw'], start=1):
        ws.cell(row + i, 1).value = sys_type
        ws.cell(dhw_start_row + i, 2).value = SYSTEM_EFFICIENCIES[sys_type]
    dhw_end_row = dhw_start_row + len(SYSTEM_TYPES['dhw']) - 1
    
    # Store ranges for data validation
    sheet_name_lists = '_Lists'
    wb._heating_list_range = f"{sheet_name_lists}!$A${heating_start_row}:$A${heating_end_row}"
    wb._cooling_list_range = f"{sheet_name_lists}!$A${cooling_start_row}:$A${cooling_end_row}"
    wb._dhw_list_range = f"{sheet_name_lists}!$A${dhw_start_row}:$A${dhw_end_row}"
    
    # Create named ranges for the list systems types
    create_named_range(wb, "List_Heating", f"{sheet_name_lists}!$A${heating_start_row}:$A${heating_end_row}")
    create_named_range(wb, "List_Cooling", f"{sheet_name_lists}!$A${cooling_start_row}:$A${cooling_end_row}")
    create_named_range(wb, "List_DHW", f"{sheet_name_lists}!$A${dhw_start_row}:$A${dhw_end_row}")
    
    # add the emissions factors for fuel in lists
    row = 30
    ws.cell(row, 1).value = 'Fuel Emissions Factors'
    ws.cell(row, 2).value = 'gCO2e/kWh'
    row += 1
    fuels = [
        ('Natural Gas', 200),
        ('Oil', 270),
        ('Electricity', 200),
        ('Wood Pellets', 30),
        ('Biogas', 20),
        ('Coal', 350),
        ('PV Electricity', 0),
    ]
    fuel_start_row = row
    for fuel, factor in fuels:
        ws.cell(row, 1).value = fuel
        ws.cell(row, 2).value = factor
        row += 1
    fuel_end_row = row - 1
    wb._fuel_emissions_factors_range = f"{sheet_name_lists}!$A${fuel_start_row}:$B${fuel_end_row}"
    create_named_range(wb, "Fuel_Emissions_Factors", f"{sheet_name_lists}!$A${fuel_start_row}:$B${fuel_end_row}")

def create_inputs_sheet(wb):
    """Create the Inputs sheet with all parameters."""
    ws = wb.create_sheet('Inputs', 0)
    cm = CellManager('Inputs')
    
    # Styles
    header_font = Font(bold=True, size=12, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    section_font = Font(bold=True, size=11, color='FFFFFF')
    section_fill = PatternFill(start_color='70AD47', end_color='70AD47', fill_type='solid')
    label_font = Font(size=10)
    border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    row = 1
    
    # Title
    ws.merge_cells(f'A{row}:B{row}')
    ws[f'A{row}'] = 'Building Energy Calculator - Input Parameters'
    ws[f'A{row}'].font = Font(bold=True, size=14)
    ws[f'A{row}'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
    row += 2
    
    # Section A: Building Envelope
    section_start = row
    ws[f'A{row}'] = 'A. Building Envelope'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_a = [
        ('floor_area', 'Floor area', 'm²', DEFAULTS['floor_area']),
        ('opaque_area', 'Opaque area', 'm²', DEFAULTS['opaque_area']),
        ('window_area', 'Window area', 'm²', DEFAULTS['window_area']),
        ('u_value_opaque', 'U-value opaque', 'W/m²K', DEFAULTS['u_value_opaque']),
        ('u_value_window', 'U-value windows', 'W/m²K', DEFAULTS['u_value_window']),
    ]
    
    for key, label, unit, default in inputs_a:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
        cm.set(key, row, 2)  # Column B = 2
        ws[f'C{row}'] = unit
        ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
        row += 1
    
    row += 1
    
    # Section B: Ventilation
    ws[f'A{row}'] = 'B. Ventilation'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_b = [
        ('outdoor_air_flow', 'Outdoor air flow', 'm³/h/m²', DEFAULTS['outdoor_air_flow']),
        ('infiltration', 'Infiltration', 'm³/h/m²', DEFAULTS['infiltration']),
        ('heat_recovery', 'Heat recovery efficiency', '0-1', DEFAULTS['heat_recovery']),
    ]
    
    for key, label, unit, default in inputs_b:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
        cm.set(key, row, 2)
        ws[f'C{row}'] = unit
        ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
        row += 1
    
    row += 1
    
    # Section C: Solar
    ws[f'A{row}'] = 'C. Solar Properties'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_c = [
        ('g_value', 'G-value (SHGC)', '0-1', DEFAULTS['g_value']),
        ('shading_factor', 'Shading factor', '0-1', DEFAULTS['shading_factor']),
    ]
    
    for key, label, unit, default in inputs_c:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
        cm.set(key, row, 2)
        ws[f'C{row}'] = unit
        ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
        row += 1
    
    row += 1
    
    # Section D: Climate & Setpoints
    ws[f'A{row}'] = 'D. Climate & Setpoints'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_d = [
        ('heating_setpoint', 'Heating setpoint', '°C', DEFAULTS['heating_setpoint']),
        ('cooling_setpoint', 'Cooling setpoint', '°C', DEFAULTS['cooling_setpoint']),
        ('time_constant', 'Time constant', 'hours', DEFAULTS['time_constant']),
    ]
    
    for key, label, unit, default in inputs_d:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
        cm.set(key, row, 2)
        ws[f'C{row}'] = unit
        ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
        row += 1
    
    row += 1
    
    # Section E: Internal Gains
    ws[f'A{row}'] = 'E. Internal Gains'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_e = [
        ('people_heat_gain', 'People heat gain', 'W', DEFAULTS['people_heat_gain']),
        ('people_hours', 'People hours', 'h/month', DEFAULTS['people_hours']),
        ('lighting_power', 'Lighting power', 'W', DEFAULTS['lighting_power']),
        ('lighting_hours', 'Lighting hours', 'h/month', DEFAULTS['lighting_hours']),
        ('equipment_power', 'Equipment power', 'W', DEFAULTS['equipment_power']),
        ('equipment_hours', 'Equipment hours', 'h/month', DEFAULTS['equipment_hours']),
    ]
    
    for key, label, unit, default in inputs_e:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
        cm.set(key, row, 2)
        ws[f'C{row}'] = unit
        ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
        row += 1
    
    row += 1
    
    # Section F: DHW
    ws[f'A{row}'] = 'F. Domestic Hot Water'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_f = [
        ('daily_water_usage', 'Daily water usage', 'L/day', DEFAULTS['daily_water_usage']),
        ('dhw_setpoint', 'DHW setpoint', '°C', DEFAULTS['dhw_setpoint']),
        ('storage_tank_volume', 'Storage tank volume', 'L', DEFAULTS['storage_tank_volume']),
        ('tank_standby_loss', 'Tank standby loss', 'kWh/day', DEFAULTS['tank_standby_loss']),
        ('distribution_efficiency', 'Distribution efficiency', '0-1', DEFAULTS['distribution_efficiency']),
    ]
    
    for key, label, unit, default in inputs_f:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
        cm.set(key, row, 2)
        ws[f'C{row}'] = unit
        ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
        row += 1
    
    row += 1
    
    # Section G: HVAC Systems
    ws[f'A{row}'] = 'G. HVAC Systems'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    # Heating system
    ws[f'A{row}'] = 'Heating system type'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['heating_system_type']
    cm.set('heating_system_type', row, 2)
    ws[f'C{row}'] = 'dropdown'
    ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
    dv = DataValidation(type="list", formula1=f'"{",".join(SYSTEM_TYPES["heating"])}"', showDropDown=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Heating efficiency/COP'
    ws[f'A{row}'].font = label_font
    efficiency_formula = f'=IF(ISBLANK(Input_heating_system_type), {DEFAULTS["heating_efficiency"]}, VLOOKUP(Input_heating_system_type, _Lists!$A$2:$B$7, 2, FALSE))'
    ws[f'B{row}'].value = efficiency_formula
    cm.set('heating_efficiency', row, 2)
    row += 1
    
    # Cooling system
    ws[f'A{row}'] = 'Cooling system type'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['cooling_system_type']
    cm.set('cooling_system_type', row, 2)
    dv = DataValidation(type="list", formula1=f'"{",".join(SYSTEM_TYPES["cooling"])}"', showDropDown=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Cooling efficiency/COP'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['cooling_efficiency']
    cm.set('cooling_efficiency', row, 2)
    row += 1
    
    # DHW system
    ws[f'A{row}'] = 'DHW system type'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['dhw_system_type']
    cm.set('dhw_system_type', row, 2)
    dv = DataValidation(type="list", formula1=f'"{",".join(SYSTEM_TYPES["dhw"])}"', showDropDown=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'DHW efficiency/COP'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['dhw_efficiency']
    cm.set('dhw_efficiency', row, 2)
    row += 2
    
    # Section H: Monthly Climate Data
    climate_start_row = row
    ws[f'A{row}'] = 'H. Monthly Climate Data'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:H{row}')
    row += 1
    
    # Headers
    headers = ['Month', 'Temp (°C)', 'Solar (kWh/m²)', 'Form Factor', 'Cold Water (°C)', 'Days', 'Hours', 'Carbon Factor (gCO2e/kWh)']
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border
    
    row += 1
    
    # Monthly data - store first row for named ranges
    climate_data_start_row = row
    for i, month in enumerate(MONTHS):
        ws.cell(row, 1).value = month
        ws.cell(row, 2).value = MONTHLY_CLIMATE[i]['temp']
        ws.cell(row, 3).value = MONTHLY_CLIMATE[i]['solar']
        ws.cell(row, 4).value = MONTHLY_CLIMATE[i]['form_factor']
        ws.cell(row, 5).value = MONTHLY_CLIMATE[i]['cold_water']
        ws.cell(row, 6).value = DAYS_IN_MONTH[i]
        ws.cell(row, 7).value = HOURS_IN_MONTH[i]
        ws.cell(row, 8).value = MONTHLY_CARBON_FACTOR[i]
        
        for col in range(1, 9):
            cell = ws.cell(row, col)
            cell.border = border
            if col > 1:
                cell.alignment = Alignment(horizontal='right', vertical='center')
        
        row += 1
    
    # Set column widths
    ws.column_dimensions['A'].width = 25
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['H'].width = 25
    
    # Create named ranges for key inputs
    for key in cm.locations:
        row, col = cm.locations[key]
        col_letter = get_column_letter(col)
        create_named_range(wb, f"Input_{key}", f"Inputs!${col_letter}${row}")
    
    # Create named ranges for monthly climate data
    create_named_range(wb, "Monthly_Temps", f"Inputs!$B${climate_data_start_row}:$B${climate_data_start_row + 11}")
    create_named_range(wb, "Monthly_Solar", f"Inputs!$C${climate_data_start_row}:$C${climate_data_start_row + 11}")
    create_named_range(wb, "Monthly_FormFactor", f"Inputs!$D${climate_data_start_row}:$D${climate_data_start_row + 11}")
    create_named_range(wb, "Monthly_ColdWater", f"Inputs!$E${climate_data_start_row}:$E${climate_data_start_row + 11}")
    create_named_range(wb, "Monthly_Days", f"Inputs!$F${climate_data_start_row}:$F${climate_data_start_row + 11}")
    create_named_range(wb, "Monthly_Hours", f"Inputs!$G${climate_data_start_row}:$G${climate_data_start_row + 11}")
    create_named_range(wb, "Monthly_CarbonFactor", f"Inputs!$H${climate_data_start_row}:$H${climate_data_start_row + 11}")
    
    return cm, climate_data_start_row


def create_calculations_sheet(wb, inputs_cm, climate_start_row):
    """Create the Calculations sheet with all monthly calculations."""
    ws = wb.create_sheet('Calculations', 1)
    calc_cm = CellManager('Calculations')
    
    # Styles
    header_font = Font(bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    # Headers
    headers = [
        'Month', 'Days', 'Hours', 'T_outdoor', 'Solar', 'Form Factor', 'T_cold_water', 
        'H_T', 'H_V', 'Q_T', 'Q_V', 'Q_s', 'Q_i', 'gamma', 'eta_g', 'Q_H_delivered',
        'Q_C_delivered', 'Q_DHW_delivered', 'E_lighting', 'E_equipment',
        'Heating_purchased', 'Cooling_purchased', 'DHW_purchased',
        'Natural_gas', 'Oil', 'Electricity', 'Wood_pellets', 'Biogas', 'Coal', 'PV_electricity',
        'Total_delivered', 'Total_purchased',
        'Monthly_Carbon_Factor_gCO2e/kWh', 
        'Electricity_emissions_gCO2e', 'Natural_gas_emissions_gCO2e', 'Oil_emissions_gCO2e', 
        'Wood_pellets_emissions_gCO2e', 'Biogas_emissions_gCO2e', 'Coal_emissions_gCO2e', 
        'PV_electricity_emissions_gCO2e', 'Total_emissions_gCO2e'
    ]
    
    row = 1
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border
    
    # Column mapping for easier reference
    cols = {h: i + 1 for i, h in enumerate(headers)}
    
    # Build formulas for each month using INDEX to reference monthly arrays
    row = 2
    for month_idx in range(12):
        month_row = row + month_idx
        
        # Month name
        ws.cell(month_row, cols['Month']).value = MONTHS[month_idx]
        
        # Days, Hours - use INDEX to get from monthly arrays
        ws.cell(month_row, cols['Days']).value = f'=INDEX(Monthly_Days, {month_idx + 1})'
        ws.cell(month_row, cols['Hours']).value = f'=INDEX(Monthly_Hours, {month_idx + 1})'
        
        # Climate data
        ws.cell(month_row, cols['T_outdoor']).value = f'=INDEX(Monthly_Temps, {month_idx + 1})'
        ws.cell(month_row, cols['Solar']).value = f'=INDEX(Monthly_Solar, {month_idx + 1})'
        ws.cell(month_row, cols['Form Factor']).value = f'=INDEX(Monthly_FormFactor, {month_idx + 1})'
        ws.cell(month_row, cols['T_cold_water']).value = f'=INDEX(Monthly_ColdWater, {month_idx + 1})'
        ws.cell(month_row, cols['Monthly_Carbon_Factor_gCO2e/kWh']).value = f'=INDEX(Monthly_CarbonFactor, {month_idx + 1})'
        
        # H_T (Transmission coefficient) - constant, use named range
        col_ht = get_column_letter(cols['H_T'])
        ws.cell(month_row, cols['H_T']).value = f'=Input_opaque_area*Input_u_value_opaque+Input_window_area*Input_u_value_window'
        
        # H_V (Ventilation coefficient) - constant
        col_hv = get_column_letter(cols['H_V'])
        ws.cell(month_row, cols['H_V']).value = f'=1.2*1005/3600*Input_floor_area*(Input_outdoor_air_flow*(1-Input_heat_recovery)+Input_infiltration)'
        
        # Q_T (Transmission loss)
        col_qt = get_column_letter(cols['Q_T'])
        col_temp = get_column_letter(cols['T_outdoor'])
        col_hours = get_column_letter(cols['Hours'])
        ws.cell(month_row, cols['Q_T']).value = f'=IF(Input_heating_setpoint-{col_temp}{month_row}>0, {col_ht}{month_row}*(Input_heating_setpoint-{col_temp}{month_row})*{col_hours}{month_row}/1000, 0)'
        
        # Q_V (Ventilation loss)
        col_qv = get_column_letter(cols['Q_V'])
        ws.cell(month_row, cols['Q_V']).value = f'=IF(Input_heating_setpoint-{col_temp}{month_row}>0, {col_hv}{month_row}*(Input_heating_setpoint-{col_temp}{month_row})*{col_hours}{month_row}/1000, 0)'
        
        # Q_s (Solar gain)
        col_qs = get_column_letter(cols['Q_s'])
        col_solar = get_column_letter(cols['Solar'])
        col_form = get_column_letter(cols['Form Factor'])
        ws.cell(month_row, cols['Q_s']).value = f'=Input_window_area*Input_g_value*Input_shading_factor*{col_form}{month_row}*{col_solar}{month_row}'
        
        # Q_i (Internal gain)
        col_qi = get_column_letter(cols['Q_i'])
        ws.cell(month_row, cols['Q_i']).value = f'=(Input_people_heat_gain*Input_people_hours+Input_lighting_power*Input_lighting_hours+Input_equipment_power*Input_equipment_hours)/1000'
        
        # gamma (gain/loss ratio)
        col_gamma = get_column_letter(cols['gamma'])
        ws.cell(month_row, cols['gamma']).value = f'=IF(({col_qt}{month_row}+{col_qv}{month_row})>0, ({col_qi}{month_row}+{col_qs}{month_row})/({col_qt}{month_row}+{col_qv}{month_row}), 0)'
        
        # eta_g (utilization factor)
        col_eta = get_column_letter(cols['eta_g'])
        ws.cell(month_row, cols['eta_g']).value = f'=IF({col_gamma}{month_row}<=0, 0, IF({col_gamma}{month_row}<1, 1, (1-{col_gamma}{month_row}^(1+Input_time_constant/15))/(1-{col_gamma}{month_row}^(2+Input_time_constant/15))))'
        
        # Q_H_delivered (Heating demand)
        col_qh = get_column_letter(cols['Q_H_delivered'])
        ws.cell(month_row, cols['Q_H_delivered']).value = f'=MAX(0, {col_qt}{month_row}+{col_qv}{month_row}-{col_eta}{month_row}*({col_qs}{month_row}+{col_qi}{month_row}))'
        
        # Q_C_delivered (Cooling demand)
        col_qc = get_column_letter(cols['Q_C_delivered'])
        ws.cell(month_row, cols['Q_C_delivered']).value = f'=IF({col_temp}{month_row}>Input_cooling_setpoint, {col_ht}{month_row}*({col_temp}{month_row}-Input_cooling_setpoint)*{col_hours}{month_row}/1000+{col_hv}{month_row}*({col_temp}{month_row}-Input_cooling_setpoint)*{col_hours}{month_row}/1000+{col_qs}{month_row}+{col_qi}{month_row}, 0)'
        
        # Q_DHW_delivered
        col_qdhw = get_column_letter(cols['Q_DHW_delivered'])
        col_days = get_column_letter(cols['Days'])
        col_cold = get_column_letter(cols['T_cold_water'])
        q_heating = f'Input_daily_water_usage*{col_days}{month_row}*1.163*(Input_dhw_setpoint-{col_cold}{month_row})/1000'
        q_storage = f'Input_tank_standby_loss*{col_days}{month_row}'
        q_dist = f'{q_heating}*(1-Input_distribution_efficiency)/Input_distribution_efficiency'
        ws.cell(month_row, cols['Q_DHW_delivered']).value = f'={q_heating}+{q_storage}+{q_dist}'
        
        # E_lighting
        col_light = get_column_letter(cols['E_lighting'])
        ws.cell(month_row, cols['E_lighting']).value = f'=Input_lighting_power*Input_lighting_hours/1000'
        
        # E_equipment
        col_equip = get_column_letter(cols['E_equipment'])
        ws.cell(month_row, cols['E_equipment']).value = f'=Input_equipment_power*Input_equipment_hours/1000'
        
        # Purchased energy
        col_heat_pur = get_column_letter(cols['Heating_purchased'])
        col_cool_pur = get_column_letter(cols['Cooling_purchased'])
        col_dhw_pur = get_column_letter(cols['DHW_purchased'])
        ws.cell(month_row, cols['Heating_purchased']).value = f'={col_qh}{month_row}/Input_heating_efficiency'
        ws.cell(month_row, cols['Cooling_purchased']).value = f'={col_qc}{month_row}/Input_cooling_efficiency'
        ws.cell(month_row, cols['DHW_purchased']).value = f'={col_qdhw}{month_row}/Input_dhw_efficiency'
        
        # Fuel allocation - use named ranges for system types
        col_ng = get_column_letter(cols['Natural_gas'])
        col_oil = get_column_letter(cols['Oil'])
        col_elec = get_column_letter(cols['Electricity'])
        col_wp = get_column_letter(cols['Wood_pellets'])
        col_bg = get_column_letter(cols['Biogas'])
        col_coal = get_column_letter(cols['Coal'])
        
        # Natural gas
        ws.cell(month_row, cols['Natural_gas']).value = f'=IF(Input_heating_system_type="gas_boiler", {col_heat_pur}{month_row}, 0)+IF(Input_dhw_system_type="gas_water_heater", {col_dhw_pur}{month_row}, 0)'
        
        # Oil
        ws.cell(month_row, cols['Oil']).value = f'=IF(Input_heating_system_type="oil_boiler", {col_heat_pur}{month_row}, 0)'
        
        # Electricity
        ws.cell(month_row, cols['Electricity']).value = f'=IF(OR(Input_heating_system_type="electric_resistance", Input_heating_system_type="heat_pump"), {col_heat_pur}{month_row}, 0)+IF(OR(Input_cooling_system_type="air_conditioner", Input_cooling_system_type="chiller", Input_cooling_system_type="heat_pump_cooling"), {col_cool_pur}{month_row}, 0)+IF(OR(Input_dhw_system_type="electric_water_heater", Input_dhw_system_type="heat_pump_water_heater"), {col_dhw_pur}{month_row}, 0)+{col_light}{month_row}+{col_equip}{month_row}'
        
        # Wood pellets
        ws.cell(month_row, cols['Wood_pellets']).value = f'=IF(Input_heating_system_type="wood_pellet_boiler", {col_heat_pur}{month_row}, 0)'
        
        # Biogas
        ws.cell(month_row, cols['Biogas']).value = f'=IF(Input_heating_system_type="biogas_boiler", {col_heat_pur}{month_row}, 0)'
        
        # Coal (placeholder)
        ws.cell(month_row, cols['Coal']).value = '=0'
        
        # PV electricity (placeholder)
        ws.cell(month_row, cols['PV_electricity']).value = '=0'
        
        # Totals
        col_tot_del = get_column_letter(cols['Total_delivered'])
        col_tot_pur = get_column_letter(cols['Total_purchased'])
        ws.cell(month_row, cols['Total_delivered']).value = f'={col_qh}{month_row}+{col_qc}{month_row}+{col_qdhw}{month_row}+{col_light}{month_row}+{col_equip}{month_row}'
        ws.cell(month_row, cols['Total_purchased']).value = f'={col_ng}{month_row}+{col_oil}{month_row}+{col_elec}{month_row}+{col_wp}{month_row}+{col_bg}{month_row}'
        
        # Emissions
        # TODO need an equation that calculates total emissions using the monthly carbon factor for electricity consumed and the annual factors in _Lists for other fuels if they are used.
        
        # electricity emissions
        
        # gas emissions from the factor in _lists multiplied by Natural_gas consumed
        col_ng_emissions = get_column_letter(cols['Natural_gas_emissions_gCO2e'])
        ws.cell(month_row, cols['Natural_gas_emissions_gCO2e']).value = f'={col_ng}{month_row} * VLOOKUP("Natural gas", _Lists!$A$30:$B$36, 2, FALSE)'
        
        # oil emissions
        col_oil_emissions = get_column_letter(cols['Oil_emissions_gCO2e'])
        ws.cell(month_row, cols['Oil_emissions_gCO2e']).value = f'={col_oil}{month_row} * VLOOKUP("Oil", _Lists!$A$30:$B$36, 2, FALSE)'
        # wood pellets emissions
        col_wp_emissions = get_column_letter(cols['Wood_pellets_emissions_gCO2e'])
        ws.cell(month_row, cols['Wood_pellets_emissions_gCO2e']).value = f'={col_wp}{month_row} * VLOOKUP("Wood Pellets", _Lists!$A$30:$B$36, 2, FALSE)'
        
        # biogas emissions
        col_bg_emissions = get_column_letter(cols['Biogas_emissions_gCO2e'])
        ws.cell(month_row, cols['Biogas_emissions_gCO2e']).value = f'={col_bg}{month_row} * VLOOKUP("Biogas", _Lists!$A$30:$B$36, 2, FALSE)'
        
        # coal emissions
        col_coal_emissions = get_column_letter(cols['Coal_emissions_gCO2e'])
        ws.cell(month_row, cols['Coal_emissions_gCO2e']).value = f'={col_coal}{month_row} * VLOOKUP("Coal", _Lists!$A$30:$B$36, 2, FALSE)'
        
        # # pv electricity emissions
        # col_pv_electricity_emissions = get_column_letter(cols['PV_electricity_emissions_gCO2e'])
        ws.cell(month_row, cols['PV_electricity_emissions_gCO2e']).value = 0
        
        # grid electricity emissions using the Carbon Factor column in the caclulations table
        col_emissions_factor = get_column_letter(cols['Monthly_Carbon_Factor_gCO2e/kWh'])
        col_grid_electricity_emissions = get_column_letter(cols['Electricity_emissions_gCO2e'])
        ws.cell(month_row, cols['Electricity_emissions_gCO2e']).value = f'={col_elec}{month_row} * {col_emissions_factor}{month_row}'
        
        # total emissions from summing the individual emissions
        col_total_emissions = get_column_letter(cols['Total_emissions_gCO2e'])
        ws.cell(month_row, cols['Total_emissions_gCO2e']).value = f'={col_ng_emissions}{month_row}+{col_oil_emissions}{month_row}+{col_wp_emissions}{month_row}+{col_bg_emissions}{month_row}+{col_coal_emissions}{month_row}+{col_grid_electricity_emissions}{month_row}'
        
        # Apply borders
        for col in range(1, len(headers) + 1):
            ws.cell(month_row, col).border = border
    
    # Set column widths
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 12
    
    # Freeze panes
    ws.freeze_panes = 'A2'
    
    # No named ranges created here - using direct cell references in Results sheet to avoid Excel shifting issues
    
    return calc_cm, cols


def create_results_sheet(wb, calc_cols):
    """Create the Results Summary sheet."""
    ws = wb.create_sheet('Results', 2)
    
    # Styles
    title_font = Font(bold=True, size=14)
    header_font = Font(bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    section_font = Font(bold=True, size=12)
    border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    row = 1
    
    # Title
    ws.merge_cells(f'A{row}:D{row}')
    ws[f'A{row}'] = 'Building Energy Summary - Annual Results'
    ws[f'A{row}'].font = title_font
    ws[f'A{row}'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
    row += 2
    
    # Annual Totals
    ws[f'A{row}'] = 'Annual Totals'
    ws[f'A{row}'].font = section_font
    row += 1
    
    ws[f'A{row}'] = 'Total Delivered Energy:'
    ws[f'B{row}'] = f'=SUM(Calculations!${get_column_letter(calc_cols["Total_delivered"])}$2:${get_column_letter(calc_cols["Total_delivered"])}$13)'
    ws[f'C{row}'] = 'kWh/year'
    total_delivered_row = row
    row += 1
    
    ws[f'A{row}'] = 'Total Purchased Energy:'
    ws[f'B{row}'] = f'=SUM(Calculations!${get_column_letter(calc_cols["Total_purchased"])}$2:${get_column_letter(calc_cols["Total_purchased"])}$13)'
    ws[f'C{row}'] = 'kWh/year'
    total_purchased_row = row
    row += 1
    
    ws[f'A{row}'] = 'Specific Energy Use:'
    ws[f'B{row}'] = f'=B{total_purchased_row}/Input_floor_area'
    ws[f'C{row}'] = 'kWh/m²/year'
    row += 1
    
    ws[f'A{row}'] = 'Floor Area:'
    ws[f'B{row}'] = '=Input_floor_area'
    ws[f'C{row}'] = 'm²'
    row += 1
    
    # total emissions
    ws[f'A{row}'] = 'Total Emissions:'
    ws[f'B{row}'] = f'=SUM(Calculations!${get_column_letter(calc_cols["Total_emissions_gCO2e"])}$2:${get_column_letter(calc_cols["Total_emissions_gCO2e"])}$13) / 1000'
    ws[f'C{row}'] = 'kgCO2e/year'
    total_emissions_row = row
    row += 1
    
    
    # End-Use Breakdown
    end_use_start_row = row
    ws[f'A{row}'] = 'Energy Breakdown by End Use'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['End Use', 'Delivered (kWh)', 'Purchased (kWh)', '% of Total']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    end_uses = [
        ('Heating', 'Q_H_delivered', 'Heating_purchased'),
        ('Cooling', 'Q_C_delivered', 'Cooling_purchased'),
        ('DHW', 'Q_DHW_delivered', 'DHW_purchased'),
        ('Lighting', 'E_lighting', 'E_lighting'),
        ('Equipment', 'E_equipment', 'E_equipment'),
    ]
    
    for end_use, del_col_key, pur_col_key in end_uses:
        ws.cell(row, 1).value = end_use
        del_col = get_column_letter(calc_cols[del_col_key])
        pur_col = get_column_letter(calc_cols[pur_col_key])
        ws.cell(row, 2).value = f'=SUM(Calculations!${del_col}$2:${del_col}$13)'
        ws.cell(row, 3).value = f'=SUM(Calculations!${pur_col}$2:${pur_col}$13)'
        ws.cell(row, 4).value = f'=C{row}/B{total_purchased_row}*100'
        
        for col in range(1, 5):
            ws.cell(row, col).border = border
            if col > 1:
                ws.cell(row, col).alignment = Alignment(horizontal='right')
        
        row += 1
    
    row += 1
    
    # Fuel Breakdown
    fuel_start_row = row
    ws[f'A{row}'] = 'Energy Breakdown by Fuel Type'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Fuel Type', 'Total (kWh)', '% of Total']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    fuels = [
        ('Natural Gas', f"Calculations!${get_column_letter(calc_cols['Natural_gas'])}2:${get_column_letter(calc_cols['Natural_gas'])}13"),
        ('Oil', f"Calculations!${get_column_letter(calc_cols['Oil'])}2:${get_column_letter(calc_cols['Oil'])}13"),
        ('Electricity', f"Calculations!${get_column_letter(calc_cols['Electricity'])}2:${get_column_letter(calc_cols['Electricity'])}13"),
        ('Wood Pellets', f"Calculations!${get_column_letter(calc_cols['Wood_pellets'])}2:${get_column_letter(calc_cols['Wood_pellets'])}13"),
        ('Biogas', f"Calculations!${get_column_letter(calc_cols['Biogas'])}2:${get_column_letter(calc_cols['Biogas'])}13"),
        ('Coal', f"Calculations!${get_column_letter(calc_cols['Coal'])}2:${get_column_letter(calc_cols['Coal'])}13"),
        ('PV Electricity', f"Calculations!${get_column_letter(calc_cols['PV_electricity'])}2:${get_column_letter(calc_cols['PV_electricity'])}13"),
    ]
    
    for fuel, ref_range in fuels:
        ws.cell(row, 1).value = fuel
        ws.cell(row, 2).value = f'=SUM({ref_range})'
        ws.cell(row, 3).value = f'=B{row}/B{total_purchased_row}*100'
        
        for col_idx in range(1, 4):
            ws.cell(row, col_idx).border = border
            if col_idx > 1:
                ws.cell(row, col_idx).alignment = Alignment(horizontal='right')
        
        row += 1
    
    row += 1
    
    # Monthly Summary Table
    ws[f'A{row}'] = 'Monthly Energy Summary'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Month', 'Heating', 'Cooling', 'DHW', 'Lighting', 'Equipment', 'Total']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    monthly_start_row = row
    for month_idx in range(12):
        calc_row = 2 + month_idx
        ws.cell(row, 1).value = MONTHS[month_idx]
        ws.cell(row, 2).value = f'=Calculations!{get_column_letter(calc_cols["Q_H_delivered"])}{calc_row}'
        ws.cell(row, 3).value = f'=Calculations!{get_column_letter(calc_cols["Q_C_delivered"])}{calc_row}'
        ws.cell(row, 4).value = f'=Calculations!{get_column_letter(calc_cols["Q_DHW_delivered"])}{calc_row}'
        ws.cell(row, 5).value = f'=Calculations!{get_column_letter(calc_cols["E_lighting"])}{calc_row}'
        ws.cell(row, 6).value = f'=Calculations!{get_column_letter(calc_cols["E_equipment"])}{calc_row}'
        ws.cell(row, 7).value = f'=SUM(B{row}:F{row})'
        
        for col in range(1, 8):
            ws.cell(row, col).border = border
            if col > 1:
                ws.cell(row, col).alignment = Alignment(horizontal='right')
        
        row += 1
    row += 1
    
    # Emissions Breakdown by Fuel Type
    emissions_start_row = row
    ws[f'A{row}'] = 'Emissions Breakdown by Fuel Type'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Fuel Type', 'Total (kgCO2e)', '% of Total']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    # fuels = [
    #     ('Natural Gas', f"Calculations!${get_column_letter(calc_cols['Natural_gas'])}2:${get_column_letter(calc_cols['Natural_gas'])}13 * VLOOKUP('Natural_gas', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    #     ('Oil', f"Calculations!${get_column_letter(calc_cols['Oil'])}2:${get_column_letter(calc_cols['Oil'])}13 * VLOOKUP('Oil', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    #     ('Electricity', f"Calculations!${get_column_letter(calc_cols['Electricity'])}2:${get_column_letter(calc_cols['Electricity'])}13 * VLOOKUP('Electricity', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    #     ('Wood Pellets', f"Calculations!${get_column_letter(calc_cols['Wood_pellets'])}2:${get_column_letter(calc_cols['Wood_pellets'])}13 * VLOOKUP('Wood_pellets', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    #     ('Biogas', f"Calculations!${get_column_letter(calc_cols['Biogas'])}2:${get_column_letter(calc_cols['Biogas'])}13 * VLOOKUP('Biogas', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    #     ('Coal', f"Calculations!${get_column_letter(calc_cols['Coal'])}2:${get_column_letter(calc_cols['Coal'])}13 * VLOOKUP('Coal', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    #     ('PV Electricity', f"Calculations!${get_column_letter(calc_cols['PV_electricity'])}2:${get_column_letter(calc_cols['PV_electricity'])}13 * VLOOKUP('PV_electricity', _Lists!$A$2:$B$7, 2, FALSE)/1000"),
    # ]
    fuels = [
        ('Natural Gas', f"Calculations!${get_column_letter(calc_cols['Natural_gas_emissions_gCO2e'])}2:${get_column_letter(calc_cols['Natural_gas_emissions_gCO2e'])}13"),
        ('Oil', f"Calculations!${get_column_letter(calc_cols['Oil_emissions_gCO2e'])}2:${get_column_letter(calc_cols['Oil_emissions_gCO2e'])}13"),
        ('Electricity', f"Calculations!${get_column_letter(calc_cols['Electricity_emissions_gCO2e'])}2:${get_column_letter(calc_cols['Electricity_emissions_gCO2e'])}13"),
        ('Wood Pellets', f"Calculations!${get_column_letter(calc_cols['Wood_pellets_emissions_gCO2e'])}2:${get_column_letter(calc_cols['Wood_pellets_emissions_gCO2e'])}13"),
        ('Biogas', f"Calculations!${get_column_letter(calc_cols['Biogas_emissions_gCO2e'])}2:${get_column_letter(calc_cols['Biogas_emissions_gCO2e'])}13"),
        ('Coal', f"Calculations!${get_column_letter(calc_cols['Coal_emissions_gCO2e'])}2:${get_column_letter(calc_cols['Coal_emissions_gCO2e'])}13"),
        ('PV Electricity', 0),
    ]
    
    for fuel, ref_range in fuels:
        ws.cell(row, 1).value = fuel
        ws.cell(row, 2).value = f'=SUM({ref_range}) / 1000'
        ws.cell(row, 3).value = f'=B{row}/B{total_emissions_row}*100'
        
        for col_idx in range(1, 4):
            ws.cell(row, col_idx).border = border
            if col_idx > 1:
                ws.cell(row, col_idx).alignment = Alignment(horizontal='right')
        
        row += 1
        
    row += 1
    
    # Set column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 15
    
    return monthly_start_row


def create_readme_sheet(wb):
    """Create a README sheet with instructions and input descriptions."""
    ws = wb.create_sheet('README', 0)  # Put README first
    
    # Styles
    title_font = Font(bold=True, size=16, color='FFFFFF')
    title_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    heading_font = Font(bold=True, size=12, color='FFFFFF')
    heading_fill = PatternFill(start_color='70AD47', end_color='70AD47', fill_type='solid')
    subheading_font = Font(bold=True, size=11)
    body_font = Font(size=10)
    border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    row = 1
    
    # Title
    ws.merge_cells(f'A{row}:D{row}')
    ws[f'A{row}'] = 'Building Energy Calculator - User Guide'
    ws[f'A{row}'].font = title_font
    ws[f'A{row}'].fill = title_fill
    ws[f'A{row}'].alignment = Alignment(horizontal='center', vertical='center')
    row += 2
    
    # Overview
    ws[f'A{row}'] = 'Overview'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    overview_text = [
        'This workbook calculates building energy use for space heating, space cooling, domestic hot water (DHW),',
        'lighting, and equipment using the ISO 13790 quasi-steady-state heat balance method.',
        '',
        'The calculator uses monthly timesteps (12 months) and accounts for:',
        '• Building envelope heat transfer (transmission and ventilation losses)',
        '• Solar and internal heat gains',
        '• System efficiency (converts delivered energy to purchased energy)',
        '• Fuel type allocation (natural gas, oil, electricity, wood pellets, biogas, coal)',
        '• Carbon emissions calculation based on fuel-specific and monthly electricity emission factors',
        '',
        'Results are presented as annual totals, monthly breakdowns, carbon emissions, and visual charts.'
    ]
    
    for line in overview_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # How to Use
    ws[f'A{row}'] = 'How to Use'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    instructions = [
        'Step 1: Enter Building Parameters',
        '   Go to the "Inputs" sheet and fill in all building parameters:',
        '   • Section A: Building envelope (floor area, wall/window areas, U-values)',
        '   • Section B: Ventilation (air flow rates, infiltration, heat recovery)',
        '   • Section C: Solar properties (G-value, shading factor)',
        '   • Section D: Climate setpoints (heating/cooling temperatures, time constant)',
        '   • Section E: Internal gains (people, lighting, equipment)',
        '   • Section F: DHW parameters (water usage, setpoint, losses)',
        '   • Section G: HVAC systems (select system types from dropdowns)',
        '   • Section H: Monthly climate data (temperature, solar radiation, form factors, carbon factors)',
        '',
        'Step 2: Review Results',
        '   • Go to the "Results" sheet to see annual totals and breakdowns',
        '   • Check carbon emissions totals and breakdown by fuel type',
        '   • Check the "Charts" sheet for visualizations',
        '   • Review the "Calculations" sheet for detailed monthly breakdowns',
        '',
        'Step 3: Modify Scenarios',
        '   • Change system types to see fuel allocation changes',
        '   • Adjust building parameters to see impact on energy use',
        '   • Modify monthly climate data and carbon factors for different locations',
        '',
        'Note: The workbook comes pre-filled with default values for a typical residential building.'
    ]
    
    for line in instructions:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # Input Descriptions
    ws[f'A{row}'] = 'Input Descriptions'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    # Section A
    ws[f'A{row}'] = 'Section A: Building Envelope'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_a = [
        ('Floor area', 'Total heated floor area in square meters (m²)'),
        ('Opaque area', 'Total area of opaque building envelope (walls, roof) in m²'),
        ('Window area', 'Total glazed area in m²'),
        ('U-value opaque', 'Average thermal transmittance of opaque surfaces in W/m²K (lower = better insulation)'),
        ('U-value windows', 'Average thermal transmittance of windows in W/m²K'),
    ]
    
    for param, desc in inputs_a:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section B
    ws[f'A{row}'] = 'Section B: Ventilation'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_b = [
        ('Outdoor air flow', 'Mechanical ventilation rate in m³/h per m² of floor area'),
        ('Infiltration', 'Uncontrolled air leakage rate in m³/h per m²'),
        ('Heat recovery efficiency', 'Efficiency of heat recovery system (0-1, where 1 = 100% recovery)'),
    ]
    
    for param, desc in inputs_b:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section C
    ws[f'A{row}'] = 'Section C: Solar Properties'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_c = [
        ('G-value (SHGC)', 'Solar Heat Gain Coefficient (0-1), fraction of solar radiation transmitted through glazing'),
        ('Shading factor', 'External shading reduction factor (0-1, where 1 = no shading)'),
    ]
    
    for param, desc in inputs_c:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section D
    ws[f'A{row}'] = 'Section D: Climate & Setpoints'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_d = [
        ('Heating setpoint', 'Indoor temperature maintained during heating season (°C)'),
        ('Cooling setpoint', 'Indoor temperature maintained during cooling season (°C)'),
        ('Time constant', 'Building thermal mass time constant in hours (typically 50-250 hours)'),
    ]
    
    for param, desc in inputs_d:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section E
    ws[f'A{row}'] = 'Section E: Internal Gains'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_e = [
        ('People heat gain', 'Heat output per person in Watts (W)'),
        ('People hours', 'Total person-hours per month'),
        ('Lighting power', 'Total lighting power in Watts'),
        ('Lighting hours', 'Total hours lighting is on per month'),
        ('Equipment power', 'Total equipment/plug load power in Watts'),
        ('Equipment hours', 'Total hours equipment is on per month'),
    ]
    
    for param, desc in inputs_e:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section F
    ws[f'A{row}'] = 'Section F: Domestic Hot Water (DHW)'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_f = [
        ('Daily water usage', 'Hot water consumption in liters per day (L/day)'),
        ('DHW setpoint', 'Hot water delivery temperature (°C, typically 60°C)'),
        ('Storage tank volume', 'Volume of hot water storage tank in liters (informational)'),
        ('Tank standby loss', 'Daily energy loss from storage tank in kWh/day'),
        ('Distribution efficiency', 'Efficiency of pipe distribution system (0-1, typically 0.7-0.95)'),
    ]
    
    for param, desc in inputs_f:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section G
    ws[f'A{row}'] = 'Section G: HVAC Systems'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_g = [
        ('System type dropdowns', 'Select system type from dropdown menu. Efficiency/COP updates automatically via VLOOKUP.'),
        ('Efficiency/COP', 'System efficiency (0-1 for thermal systems) or COP (Coefficient of Performance, typically 2-5 for heat pumps). Can be manually overridden.'),
    ]
    
    for param, desc in inputs_g:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Section H
    ws[f'A{row}'] = 'Section H: Monthly Climate Data'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_h = [
        ('Temp (°C)', 'Average outdoor air temperature for the month'),
        ('Solar (kWh/m²)', 'Total solar radiation incident on horizontal surface for the month'),
        ('Form Factor', 'See detailed explanation below'),
        ('Cold Water (°C)', 'Average cold water supply temperature for the month'),
        ('Days', 'Number of days in the month (automatically set)'),
        ('Hours', 'Number of hours in the month (automatically set)'),
        ('Carbon Factor (gCO2e/kWh)', 'Monthly electricity grid carbon emission factor. Used for calculating electricity-related carbon emissions. Typical values: 200-600 gCO2e/kWh depending on grid mix and season.'),
    ]
    
    for param, desc in inputs_h:
        ws[f'A{row}'] = f'  {param}:'
        ws[f'A{row}'].font = Font(bold=True, size=10)
        ws[f'B{row}'] = desc
        ws[f'B{row}'].font = body_font
        ws.merge_cells(f'B{row}:D{row}')
        row += 1
    
    row += 1
    
    # Detailed Form Factor explanation
    ws[f'A{row}'] = '  Form Factor - Detailed Explanation:'
    ws[f'A{row}'].font = Font(bold=True, size=10, color='C00000')
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    form_factor_text = [
        'The form factor accounts for how window orientation and tilt affect solar gain throughout the year.',
        'It converts horizontal solar radiation (what you enter) to radiation on your actual window surfaces.',
        '',
        'What it represents:',
        '• Form factor = (Solar radiation on window) / (Solar radiation on horizontal surface)',
        '• Values range from 0 to 1 (sometimes slightly above 1 for optimal orientations)',
        '• Varies by month due to changing sun angles',
        '',
        'Key Factors:',
        '1. Window Orientation (azimuth):',
        '   • South-facing (Northern Hemisphere): Highest gains, especially in winter',
        '   • North-facing: Lowest gains, relatively constant year-round',
        '   • East/West-facing: Moderate gains, peak in morning/evening',
        '',
        '2. Window Tilt (inclination):',
        '   • Vertical windows (90°): Standard for walls',
        '   • Horizontal (0°): Skylights/roof windows',
        '   • Tilted (30-60°): Common for roof windows, optimal for solar collection',
        '',
        '3. Latitude and Season:',
        '   • Winter: Low sun angle favors south-facing vertical windows',
        '   • Summer: High sun angle reduces gains on vertical windows',
        '   • Spring/Fall: Intermediate values',
        '',
        'Typical Form Factor Values (Northern Hemisphere, Vertical Windows):',
        '',
        'South-Facing Windows:',
        '  • Winter months (Dec-Feb): 0.75-0.90 (high gains)',
        '  • Spring/Fall (Mar-May, Sep-Nov): 0.60-0.75 (moderate)',
        '  • Summer months (Jun-Aug): 0.50-0.65 (lower due to high sun angle)',
        '',
        'East/West-Facing Windows:',
        '  • All months: 0.50-0.70 (relatively constant)',
        '',
        'North-Facing Windows:',
        '  • All months: 0.30-0.50 (low, relatively constant)',
        '',
        'Horizontal Windows (Skylights):',
        '  • Summer months: 0.80-1.00 (high gains)',
        '  • Winter months: 0.40-0.60 (lower gains)',
        '',
        'How to Determine Values:',
        '',
        'Option 1: Use Default Values (Simplified)',
        '  • If windows are primarily south-facing: Use default values (0.60-0.84)',
        '  • If windows face multiple directions: Use average or weighted average',
        '',
        'Option 2: Calculate from Window Geometry',
        '  • Use solar angle calculations based on:',
        '    - Building latitude',
        '    - Window orientation (azimuth angle)',
        '    - Window tilt (inclination angle)',
        '  • Software tools (e.g., PVGIS, EnergyPlus) can calculate these',
        '',
        'Option 3: Use Typical Values by Orientation',
        '  • South-facing vertical: Start with 0.75 (winter), 0.65 (summer)',
        '  • East/West vertical: Use 0.60 year-round',
        '  • North vertical: Use 0.40 year-round',
        '  • Adjust based on your specific building',
        '',
        'Important Notes:',
        '• Form factors vary by month - enter different values for each month',
        '• If windows face multiple directions, calculate weighted average:',
        '  Form Factor = Σ(Window Area × Form Factor) / Total Window Area',
        '• Default values assume south-facing vertical windows in Central Europe',
        '• For buildings with mixed orientations, use area-weighted average',
        '',
        'Example Calculation:',
        '  Building has:',
        '    • 20 m² south-facing windows (form factor = 0.75 in winter)',
        '    • 10 m² north-facing windows (form factor = 0.40 in winter)',
        '  Weighted average form factor = (20×0.75 + 10×0.40) / 30 = 0.63',
        '',
        'When in Doubt:',
        '  • Use default values (0.60-0.84) for typical residential buildings',
        '  • Adjust ±0.10-0.15 based on your window orientation',
        '  • South-facing: Use higher values (0.70-0.85)',
        '  • North-facing: Use lower values (0.40-0.55)'
    ]
    
    for line in form_factor_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # Understanding Results
    ws[f'A{row}'] = 'Understanding Results'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    results_text = [
        'Delivered Energy vs Purchased Energy:',
        '• Delivered energy = Energy delivered to the space (what the building needs)',
        '• Purchased energy = Energy you pay for (delivered ÷ system efficiency)',
        '',
        'Example: If heating demand is 3,824 kWh and boiler efficiency is 90%:',
        '  Purchased energy = 3,824 ÷ 0.90 = 4,249 kWh of natural gas',
        '',
        'Fuel Allocation:',
        '• Energy is allocated to fuel types based on system type selection',
        '• Natural gas: Gas boilers and gas water heaters',
        '• Electricity: Heat pumps, electric resistance, AC, lighting, equipment',
        '• Oil: Oil boilers',
        '• Wood pellets: Wood pellet boilers',
        '• Biogas: Biogas boilers',
        '',
        'Carbon Emissions:',
        '• Total carbon emissions are calculated monthly and summed annually',
        '• Electricity emissions: Uses monthly carbon factors from Section H (varies by month)',
        '• Other fuels: Use single emission factors stored in hidden _Lists sheet',
        '  - Natural gas: 200 gCO2e/kWh',
        '  - Oil: 270 gCO2e/kWh',
        '  - Wood pellets: 30 gCO2e/kWh',
        '  - Biogas: 20 gCO2e/kWh',
        '  - Coal: 350 gCO2e/kWh',
        '• Results show total emissions in kgCO2e/year and breakdown by fuel type',
        '',
        'Specific Energy Use:',
        '• Total purchased energy ÷ floor area = kWh/m²/year',
        '• Typical residential: 50-150 kWh/m²/year',
        '• High-performance: 20-50 kWh/m²/year'
    ]
    
    for line in results_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # Tips & Troubleshooting
    ws[f'A{row}'] = 'Tips & Troubleshooting'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    tips_text = [
        '• All formulas update automatically when inputs change',
        '• System efficiency/COP updates automatically when you select a system type',
        '• You can manually override efficiency values if needed',
        '• Monthly climate data should reflect your building location',
        '• Form factors account for window orientation (south-facing = higher values)',
        '• Carbon factors can be adjusted monthly to reflect seasonal grid mix variations',
        '',
        'Common Issues:',
        '• #REF! errors: Check that all inputs are filled in correctly',
        '• Unrealistic results: Verify U-values and system efficiencies are reasonable',
        '• Negative values: Should not occur - check for input errors',
        '',
        'For detailed formula documentation, see the Calculations sheet formulas.'
    ]
    
    for line in tips_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    # Set column widths
    ws.column_dimensions['A'].width = 25
    ws.column_dimensions['B'].width = 60
    ws.column_dimensions['C'].width = 10
    ws.column_dimensions['D'].width = 10
    
    # Wrap text in cells
    for row_num in range(1, row):
        for col in ['A', 'B', 'C', 'D']:
            cell = ws[f'{col}{row_num}']
            cell.alignment = Alignment(wrap_text=True, vertical='top')


def create_charts_sheet(wb, monthly_start_row):
    """Create the Charts sheet with visualizations."""
    ws = wb.create_sheet('Charts', 3)
    
    # Title
    ws['A1'] = 'Energy Analysis Charts'
    ws['A1'].font = Font(bold=True, size=14)
    
    # Chart 1: Pie Chart - Energy by End Use
    pie1 = PieChart()
    pie1.title = "Energy Breakdown by End Use"
    pie1.height = 10
    pie1.width = 15
    
    # Data from Results sheet (End Use breakdown) - Purchased energy column
    data = Reference(wb['Results'], min_col=3, min_row=11, max_row=15)
    cats = Reference(wb['Results'], min_col=1, min_row=11, max_row=15)
    
    pie1.add_data(data, titles_from_data=False)
    pie1.set_categories(cats)
    pie1.dataLabels = DataLabelList()
    pie1.dataLabels.showVal = True
    
    ws.add_chart(pie1, "A3")
    
    # Chart 2: Pie Chart - Energy by Fuel Type
    pie2 = PieChart()
    pie2.title = "Energy Breakdown by Fuel Type"
    pie2.height = 10
    pie2.width = 15
    
    # Data from Results sheet (Fuel breakdown)
    data2 = Reference(wb['Results'], min_col=2, min_row=19, max_row=25)
    cats2 = Reference(wb['Results'], min_col=1, min_row=19, max_row=25)
    
    pie2.add_data(data2, titles_from_data=False)
    pie2.set_categories(cats2)
    pie2.dataLabels = DataLabelList()
    pie2.dataLabels.showVal = True
    
    ws.add_chart(pie2, "Q3")
    
    # Chart 3: Stacked Bar Chart - Monthly Energy Use
    bar1 = BarChart()
    bar1.type = "col"
    bar1.style = 10
    bar1.title = "Monthly Energy Use by End Use"
    bar1.y_axis.title = 'Energy (kWh)'
    bar1.x_axis.title = 'Month'
    bar1.height = 10
    bar1.width = 20
    
    # Data from Results sheet (Monthly summary) - includes header row
    data3 = Reference(wb['Results'], min_col=2, min_row=monthly_start_row - 1, max_col=6, max_row=monthly_start_row + 11)
    cats3 = Reference(wb['Results'], min_col=1, min_row=monthly_start_row, max_row=monthly_start_row + 11)
    
    bar1.add_data(data3, titles_from_data=True)
    bar1.set_categories(cats3)
    bar1.grouping = "stacked"
    
    ws.add_chart(bar1, "A20")
    
    # Chart 4: Line Chart - Monthly Heating and Cooling
    line1 = LineChart()
    line1.title = "Monthly Heating and Cooling Demand"
    line1.y_axis.title = 'Energy (kWh)'
    line1.x_axis.title = 'Month'
    line1.height = 10
    line1.width = 20
    
    # Data from Results sheet - includes header row
    data4 = Reference(wb['Results'], min_col=2, min_row=monthly_start_row - 1, max_col=3, max_row=monthly_start_row + 11)
    cats4 = Reference(wb['Results'], min_col=1, min_row=monthly_start_row, max_row=monthly_start_row + 11)
    
    line1.add_data(data4, titles_from_data=True)
    line1.set_categories(cats4)
    
    ws.add_chart(line1, "Q20")


def create_workbook():
    """Create the Excel workbook with all sheets."""
    wb = Workbook()
    
    # Remove default sheet
    if 'Sheet' in wb.sheetnames:
        wb.remove(wb['Sheet'])
    
    # Create README sheet first
    create_readme_sheet(wb)
    
    # Create hidden lists sheet (for dropdowns and fuel emissions factors)
    create_lists_sheet(wb)
    
    # Create sheets in order
    inputs_cm, climate_start_row = create_inputs_sheet(wb)
    calc_cm, calc_cols = create_calculations_sheet(wb, inputs_cm, climate_start_row)
    monthly_start_row = create_results_sheet(wb, calc_cols)
    create_charts_sheet(wb, monthly_start_row)
    
    return wb


if __name__ == '__main__':
    print("Creating Excel workbook (v2 - robust implementation)...")
    wb = create_workbook()
    
    output_file = 'Building_Energy_Calculator.xlsx'
    wb.save(output_file)
    print(f"Workbook created successfully: {output_file}")
    print(f"\nWorkbook contains {len(wb.sheetnames)} sheets:")
    for sheet in wb.sheetnames:
        print(f"  - {sheet}")
    print("\nKey improvements:")
    print("  - Named ranges for all inputs (Input_*)")
    print("  - Named ranges for monthly climate data")
    print("  - Named ranges for calculation results")
    print("  - INDEX() functions for monthly array access")
    print("  - Systematic cell management with CellManager class")
