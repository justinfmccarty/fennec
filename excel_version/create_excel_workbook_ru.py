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
MONTHS = ['Янв', 'Фев', 'Мар', 'Апр', 'Май', 'Июн', 'Июл', 'Авг', 'Сен', 'Окт', 'Ноя', 'Дек']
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
    """Create a hidden sheet with dropdown list options and efficiency lookup table."""
    ws = wb.create_sheet('_Списки', 0)  # Underscore makes it less visible
    ws.sheet_state = 'hidden'  # Hide the sheet
    
    # Heating system types (start at row 1)
    heating_start_row = 1
    for i, sys_type in enumerate(SYSTEM_TYPES['heating'], start=0):
        ws.cell(heating_start_row + i, 1).value = sys_type
        ws.cell(heating_start_row + i, 2).value = SYSTEM_EFFICIENCIES[sys_type]
    heating_end_row = heating_start_row + len(SYSTEM_TYPES['heating']) - 1
    
    # Cooling system types (start after heating)
    cooling_start_row = heating_end_row + 3
    for i, sys_type in enumerate(SYSTEM_TYPES['cooling'], start=0):
        ws.cell(cooling_start_row + i, 1).value = sys_type
        ws.cell(cooling_start_row + i, 2).value = SYSTEM_EFFICIENCIES[sys_type]
    cooling_end_row = cooling_start_row + len(SYSTEM_TYPES['cooling']) - 1
    
    # DHW system types (start after cooling)
    dhw_start_row = cooling_end_row + 3
    for i, sys_type in enumerate(SYSTEM_TYPES['dhw'], start=0):
        ws.cell(dhw_start_row + i, 1).value = sys_type
        ws.cell(dhw_start_row + i, 2).value = SYSTEM_EFFICIENCIES[sys_type]
    dhw_end_row = dhw_start_row + len(SYSTEM_TYPES['dhw']) - 1
    
    # Store ranges for data validation
    sheet_name_lists = '_Списки'
    wb._heating_list_range = f"{sheet_name_lists}!$A${heating_start_row}:$A${heating_end_row}"
    wb._cooling_list_range = f"{sheet_name_lists}!$A${cooling_start_row}:$A${cooling_end_row}"
    wb._dhw_list_range = f"{sheet_name_lists}!$A${dhw_start_row}:$A${dhw_end_row}"
    
    # Store lookup table ranges for efficiency lookup
    sheet_name_lists = '_Списки'
    wb._heating_lookup_range = f"{sheet_name_lists}!$A${heating_start_row}:$B${heating_end_row}"
    wb._cooling_lookup_range = f"{sheet_name_lists}!$A${cooling_start_row}:$B${cooling_end_row}"
    wb._dhw_lookup_range = f"{sheet_name_lists}!$A${dhw_start_row}:$B${dhw_end_row}"
    
    # add the emissions factors for fuel in lists
    row = 30
    ws.cell(row, 1).value = 'Коэффициенты выбросов топлива'
    ws.cell(row, 2).value = 'гCO2экв/кВт·ч'
    row += 1
    fuels = [
        ('Природный газ', 200),
        ('Нефть', 270),
        ('Электричество', 200),
        ('Пеллеты', 30),
        ('Биогаз', 20),
        ('Уголь', 350),
        ('ФЭ Электричество', 0),
    ]
    fuel_start_row = row
    for fuel, factor in fuels:
        ws.cell(row, 1).value = fuel
        ws.cell(row, 2).value = factor
        row += 1
    fuel_end_row = row - 1
    wb._fuel_emissions_factors_range = f"{sheet_name_lists}!$A${fuel_start_row}:$B${fuel_end_row}"
    create_named_range(wb, "Коэффициенты_Выбросов_Топлива", f"{sheet_name_lists}!$A${fuel_start_row}:$B${fuel_end_row}")


def create_inputs_sheet(wb):
    """Create the Inputs sheet with all parameters."""
    ws = wb.create_sheet('Входные_данные', 1)
    cm = CellManager('Входные_данные')
    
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
    ws[f'A{row}'] = 'Калькулятор энергопотребления зданий - Входные параметры'
    ws[f'A{row}'].font = Font(bold=True, size=14)
    ws[f'A{row}'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
    row += 2
    
    # Section A: Building Envelope
    section_start = row
    ws[f'A{row}'] = 'A. Ограждающие конструкции'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_a = [
        ('floor_area', 'Площадь пола', 'm²', DEFAULTS['floor_area']),
        ('opaque_area', 'Площадь непрозрачных ограждений', 'm²', DEFAULTS['opaque_area']),
        ('window_area', 'Площадь окон', 'm²', DEFAULTS['window_area']),
        ('u_value_opaque', 'Коэффициент теплопередачи непрозрачных конструкций', 'W/m²K', DEFAULTS['u_value_opaque']),
        ('u_value_window', 'Коэффициент теплопередачи окон', 'W/m²K', DEFAULTS['u_value_window']),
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
    ws[f'A{row}'] = 'B. Вентиляция'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_b = [
        ('outdoor_air_flow', 'Приток наружного воздуха', 'm³/h/m²', DEFAULTS['outdoor_air_flow']),
        ('infiltration', 'Инфильтрация', 'm³/h/m²', DEFAULTS['infiltration']),
        ('heat_recovery', 'Эффективность рекуперации', '0-1', DEFAULTS['heat_recovery']),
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
    ws[f'A{row}'] = 'C. Солнечные свойства'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_c = [
        ('g_value', 'G-значение (коэффициент пропускания солнечной энергии)', '0-1', DEFAULTS['g_value']),
        ('shading_factor', 'Коэффициент затенения', '0-1', DEFAULTS['shading_factor']),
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
    ws[f'A{row}'] = 'D. Климат и уставки'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_d = [
        ('heating_setpoint', 'Температура отопления', '°C', DEFAULTS['heating_setpoint']),
        ('cooling_setpoint', 'Температура охлаждения', '°C', DEFAULTS['cooling_setpoint']),
        ('time_constant', 'Постоянная времени', 'hours', DEFAULTS['time_constant']),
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
    ws[f'A{row}'] = 'E. Внутренние теплопоступления'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_e = [
        ('people_heat_gain', 'Тепловыделения от людей', 'W', DEFAULTS['people_heat_gain']),
        ('people_hours', 'Часы присутствия людей', 'h/month', DEFAULTS['people_hours']),
        ('lighting_power', 'Мощность освещения', 'W', DEFAULTS['lighting_power']),
        ('lighting_hours', 'Часы работы освещения', 'h/month', DEFAULTS['lighting_hours']),
        ('equipment_power', 'Мощность оборудования', 'W', DEFAULTS['equipment_power']),
        ('equipment_hours', 'Часы работы оборудования', 'h/month', DEFAULTS['equipment_hours']),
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
    ws[f'A{row}'] = 'F. Горячее водоснабжение (ГВС)'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs_f = [
        ('daily_water_usage', 'Суточное потребление воды', 'L/day', DEFAULTS['daily_water_usage']),
        ('dhw_setpoint', 'Температура ГВС', '°C', DEFAULTS['dhw_setpoint']),
        ('storage_tank_volume', 'Объем накопительного бака', 'L', DEFAULTS['storage_tank_volume']),
        ('tank_standby_loss', 'Потери накопительного бака', 'kWh/day', DEFAULTS['tank_standby_loss']),
        ('distribution_efficiency', 'Эффективность распределения', '0-1', DEFAULTS['distribution_efficiency']),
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
    ws[f'A{row}'] = 'G. Системы ОВК'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    # Heating system
    ws[f'A{row}'] = 'Тип системы отопления'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['heating_system_type']
    cm.set('heating_system_type', row, 2)
    ws[f'C{row}'] = 'выпадающий список'
    ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
    # Use comma-separated list directly - Excel handles this better
    heating_list = ",".join(SYSTEM_TYPES['heating'])
    dv = DataValidation(type="list", formula1=f'"{heating_list}"', showDropDown=True, showErrorMessage=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Эффективность/COP отопления'
    ws[f'A{row}'].font = label_font
    # Use VLOOKUP to automatically set efficiency based on system type
    # Formula: VLOOKUP(system_type, lookup_table, 2, FALSE)
    # If system type is empty, use default value
    efficiency_formula = f'=IF(ISBLANK(Входные_данные_heating_system_type), {DEFAULTS["heating_efficiency"]}, VLOOKUP(Входные_данные_heating_system_type, {wb._heating_lookup_range}, 2, FALSE))'
    ws[f'B{row}'].value = efficiency_formula
    cm.set('heating_efficiency', row, 2)
    row += 1
    
    # Cooling system
    ws[f'A{row}'] = 'Тип системы охлаждения'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['cooling_system_type']
    cm.set('cooling_system_type', row, 2)
    cooling_list = ",".join(SYSTEM_TYPES['cooling'])
    dv = DataValidation(type="list", formula1=f'"{cooling_list}"', showDropDown=True, showErrorMessage=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Эффективность/COP охлаждения'
    ws[f'A{row}'].font = label_font
    efficiency_formula = f'=IF(ISBLANK(Входные_данные_cooling_system_type), {DEFAULTS["cooling_efficiency"]}, VLOOKUP(Входные_данные_cooling_system_type, {wb._cooling_lookup_range}, 2, FALSE))'
    ws[f'B{row}'].value = efficiency_formula
    cm.set('cooling_efficiency', row, 2)
    row += 1
    
    # DHW system
    ws[f'A{row}'] = 'Тип системы ГВС'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['dhw_system_type']
    cm.set('dhw_system_type', row, 2)
    dhw_list = ",".join(SYSTEM_TYPES['dhw'])
    dv = DataValidation(type="list", formula1=f'"{dhw_list}"', showDropDown=True, showErrorMessage=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Эффективность/COP ГВС'
    ws[f'A{row}'].font = label_font
    efficiency_formula = f'=IF(ISBLANK(Входные_данные_dhw_system_type), {DEFAULTS["dhw_efficiency"]}, VLOOKUP(Входные_данные_dhw_system_type, {wb._dhw_lookup_range}, 2, FALSE))'
    ws[f'B{row}'].value = efficiency_formula
    cm.set('dhw_efficiency', row, 2)
    row += 2
    
    # Section H: Monthly Climate Data
    climate_start_row = row
    ws[f'A{row}'] = 'H. Месячные климатические данные'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:H{row}')
    row += 1
    
    # Headers
    headers = ['Месяц', 'Температура (°C)', 'Солнечная радиация (кВт·ч/м²)', 'Форм-фактор', 'Температура холодной воды (°C)', 'Дней', 'Часов', 'Коэффициент углерода (гCO2экв/кВт·ч)']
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
    sheet_name_ru = 'Входные_данные'
    for key in cm.locations:
        row, col = cm.locations[key]
        col_letter = get_column_letter(col)
        create_named_range(wb, f"Входные_данные_{key}", f"{sheet_name_ru}!${col_letter}${row}")
    
    # Create named ranges for monthly climate data
    create_named_range(wb, "Месячные_Temps", f"{sheet_name_ru}!$B${climate_data_start_row}:$B${climate_data_start_row + 11}")
    create_named_range(wb, "Месячные_Solar", f"{sheet_name_ru}!$C${climate_data_start_row}:$C${climate_data_start_row + 11}")
    create_named_range(wb, "Месячные_FormFactor", f"{sheet_name_ru}!$D${climate_data_start_row}:$D${climate_data_start_row + 11}")
    create_named_range(wb, "Месячные_ColdWater", f"{sheet_name_ru}!$E${climate_data_start_row}:$E${climate_data_start_row + 11}")
    create_named_range(wb, "Месячные_Days", f"{sheet_name_ru}!$F${climate_data_start_row}:$F${climate_data_start_row + 11}")
    create_named_range(wb, "Месячные_Hours", f"{sheet_name_ru}!$G${climate_data_start_row}:$G${climate_data_start_row + 11}")
    create_named_range(wb, "Месячные_КоэффициентУглерода", f"{sheet_name_ru}!$H${climate_data_start_row}:$H${climate_data_start_row + 11}")
    
    return cm, climate_data_start_row


def create_calculations_sheet(wb, inputs_cm, climate_start_row):
    """Create the Calculations sheet with all monthly calculations."""
    ws = wb.create_sheet('Расчеты', 1)
    calc_cm = CellManager('Расчеты')
    
    # Styles
    header_font = Font(bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    border = Border(
        left=Side(style='thin'), right=Side(style='thin'),
        top=Side(style='thin'), bottom=Side(style='thin')
    )
    
    # Headers
    headers = [
        'Месяц', 'Дней', 'Часов', 'T_наружная', 'Solar', 'ФормФактор', 'T_холодная_вода',
        'Месячный_Коэффициент_Углерода_гCO2экв/кВт·ч',
        'H_T', 'H_V', 'Q_T', 'Q_V', 'Q_s', 'Q_i', 'gamma', 'eta_g', 'Q_H_потребность',
        'Q_C_потребность', 'Q_ГВС_потребность', 'E_освещение', 'E_оборудование',
        'Отопление_покупное', 'Охлаждение_покупное', 'ГВС_покупное',
        'Природный_газ', 'Нефть', 'Электричество', 'Пеллеты', 'Биогаз', 'Уголь', 'ФЭ_электричество',
        'Всего_потребность', 'Всего_покупное',
        'Выбросы_Электричество_гCO2экв', 'Выбросы_Природный_газ_гCO2экв', 'Выбросы_Нефть_гCO2экв',
        'Выбросы_Пеллеты_гCO2экв', 'Выбросы_Биогаз_гCO2экв', 'Выбросы_Уголь_гCO2экв',
        'Выбросы_ФЭ_электричество_гCO2экв', 'Всего_выбросы_гCO2экв'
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
        ws.cell(month_row, cols['Месяц']).value = MONTHS[month_idx]
        
        # Days, Hours - use INDEX to get from monthly arrays
        ws.cell(month_row, cols['Дней']).value = f'=INDEX(Месячные_Days, {month_idx + 1})'
        ws.cell(month_row, cols['Часов']).value = f'=INDEX(Месячные_Hours, {month_idx + 1})'
        
        # Climate data
        ws.cell(month_row, cols['T_наружная']).value = f'=INDEX(Месячные_Temps, {month_idx + 1})'
        ws.cell(month_row, cols['Solar']).value = f'=INDEX(Месячные_Solar, {month_idx + 1})'
        ws.cell(month_row, cols['ФормФактор']).value = f'=INDEX(Месячные_FormFactor, {month_idx + 1})'
        ws.cell(month_row, cols['T_холодная_вода']).value = f'=INDEX(Месячные_ColdWater, {month_idx + 1})'
        ws.cell(month_row, cols['Месячный_Коэффициент_Углерода_гCO2экв/кВт·ч']).value = f'=INDEX(Месячные_КоэффициентУглерода, {month_idx + 1})'
        
        # H_T (Transmission coefficient) - constant, use named range
        col_ht = get_column_letter(cols['H_T'])
        ws.cell(month_row, cols['H_T']).value = f'=Входные_данные_opaque_area*Входные_данные_u_value_opaque+Входные_данные_window_area*Входные_данные_u_value_window'
        
        # H_V (Ventilation coefficient) - constant
        col_hv = get_column_letter(cols['H_V'])
        ws.cell(month_row, cols['H_V']).value = f'=1.2*1005/3600*Входные_данные_floor_area*(Входные_данные_outdoor_air_flow*(1-Входные_данные_heat_recovery)+Входные_данные_infiltration)'
        
        # Q_T (Transmission loss)
        col_qt = get_column_letter(cols['Q_T'])
        col_temp = get_column_letter(cols['T_наружная'])
        col_hours = get_column_letter(cols['Часов'])
        ws.cell(month_row, cols['Q_T']).value = f'=IF(Входные_данные_heating_setpoint-{col_temp}{month_row}>0, {col_ht}{month_row}*(Входные_данные_heating_setpoint-{col_temp}{month_row})*{col_hours}{month_row}/1000, 0)'
        
        # Q_V (Ventilation loss)
        col_qv = get_column_letter(cols['Q_V'])
        ws.cell(month_row, cols['Q_V']).value = f'=IF(Входные_данные_heating_setpoint-{col_temp}{month_row}>0, {col_hv}{month_row}*(Входные_данные_heating_setpoint-{col_temp}{month_row})*{col_hours}{month_row}/1000, 0)'
        
        # Q_s (Solar gain)
        col_qs = get_column_letter(cols['Q_s'])
        col_solar = get_column_letter(cols['Solar'])
        col_form = get_column_letter(cols['ФормФактор'])
        ws.cell(month_row, cols['Q_s']).value = f'=Входные_данные_window_area*Входные_данные_g_value*Входные_данные_shading_factor*{col_form}{month_row}*{col_solar}{month_row}'
        
        # Q_i (Internal gain)
        col_qi = get_column_letter(cols['Q_i'])
        ws.cell(month_row, cols['Q_i']).value = f'=(Входные_данные_people_heat_gain*Входные_данные_people_hours+Входные_данные_lighting_power*Входные_данные_lighting_hours+Входные_данные_equipment_power*Входные_данные_equipment_hours)/1000'
        
        # gamma (gain/loss ratio)
        col_gamma = get_column_letter(cols['gamma'])
        ws.cell(month_row, cols['gamma']).value = f'=IF(({col_qt}{month_row}+{col_qv}{month_row})>0, ({col_qi}{month_row}+{col_qs}{month_row})/({col_qt}{month_row}+{col_qv}{month_row}), 0)'
        
        # eta_g (utilization factor)
        col_eta = get_column_letter(cols['eta_g'])
        ws.cell(month_row, cols['eta_g']).value = f'=IF({col_gamma}{month_row}<=0, 0, IF({col_gamma}{month_row}<1, 1, (1-{col_gamma}{month_row}^(1+Входные_данные_time_constant/15))/(1-{col_gamma}{month_row}^(2+Входные_данные_time_constant/15))))'
        
        # Q_H_delivered (Heating demand)
        col_qh = get_column_letter(cols['Q_H_потребность'])
        ws.cell(month_row, cols['Q_H_потребность']).value = f'=MAX(0, {col_qt}{month_row}+{col_qv}{month_row}-{col_eta}{month_row}*({col_qs}{month_row}+{col_qi}{month_row}))'
        
        # Q_C_delivered (Cooling demand)
        col_qc = get_column_letter(cols['Q_C_потребность'])
        ws.cell(month_row, cols['Q_C_потребность']).value = f'=IF({col_temp}{month_row}>Входные_данные_cooling_setpoint, {col_ht}{month_row}*({col_temp}{month_row}-Входные_данные_cooling_setpoint)*{col_hours}{month_row}/1000+{col_hv}{month_row}*({col_temp}{month_row}-Входные_данные_cooling_setpoint)*{col_hours}{month_row}/1000+{col_qs}{month_row}+{col_qi}{month_row}, 0)'
        
        # Q_DHW_delivered
        col_qdhw = get_column_letter(cols['Q_ГВС_потребность'])
        col_days = get_column_letter(cols['Дней'])
        col_cold = get_column_letter(cols['T_холодная_вода'])
        q_heating = f'Входные_данные_daily_water_usage*{col_days}{month_row}*1.163*(Входные_данные_dhw_setpoint-{col_cold}{month_row})/1000'
        q_storage = f'Входные_данные_tank_standby_loss*{col_days}{month_row}'
        q_dist = f'{q_heating}*(1-Входные_данные_distribution_efficiency)/Входные_данные_distribution_efficiency'
        ws.cell(month_row, cols['Q_ГВС_потребность']).value = f'={q_heating}+{q_storage}+{q_dist}'
        
        # E_lighting
        col_light = get_column_letter(cols['E_освещение'])
        ws.cell(month_row, cols['E_освещение']).value = f'=Входные_данные_lighting_power*Входные_данные_lighting_hours/1000'
        
        # E_equipment
        col_equip = get_column_letter(cols['E_оборудование'])
        ws.cell(month_row, cols['E_оборудование']).value = f'=Входные_данные_equipment_power*Входные_данные_equipment_hours/1000'
        
        # Purchased energy
        col_heat_pur = get_column_letter(cols['Отопление_покупное'])
        col_cool_pur = get_column_letter(cols['Охлаждение_покупное'])
        col_dhw_pur = get_column_letter(cols['ГВС_покупное'])
        ws.cell(month_row, cols['Отопление_покупное']).value = f'={col_qh}{month_row}/Входные_данные_heating_efficiency'
        ws.cell(month_row, cols['Охлаждение_покупное']).value = f'={col_qc}{month_row}/Входные_данные_cooling_efficiency'
        ws.cell(month_row, cols['ГВС_покупное']).value = f'={col_qdhw}{month_row}/Входные_данные_dhw_efficiency'
        
        # Fuel allocation - use named ranges for system types
        col_ng = get_column_letter(cols['Природный_газ'])
        col_oil = get_column_letter(cols['Нефть'])
        col_elec = get_column_letter(cols['Электричество'])
        col_wp = get_column_letter(cols['Пеллеты'])
        col_bg = get_column_letter(cols['Биогаз'])
        
        # Natural gas
        ws.cell(month_row, cols['Природный_газ']).value = f'=IF(Входные_данные_heating_system_type="gas_boiler", {col_heat_pur}{month_row}, 0)+IF(Входные_данные_dhw_system_type="gas_water_heater", {col_dhw_pur}{month_row}, 0)'
        
        # Oil
        ws.cell(month_row, cols['Нефть']).value = f'=IF(Входные_данные_heating_system_type="oil_boiler", {col_heat_pur}{month_row}, 0)'
        
        # Electricity
        ws.cell(month_row, cols['Электричество']).value = f'=IF(OR(Входные_данные_heating_system_type="electric_resistance", Входные_данные_heating_system_type="heat_pump"), {col_heat_pur}{month_row}, 0)+IF(OR(Входные_данные_cooling_system_type="air_conditioner", Входные_данные_cooling_system_type="chiller", Входные_данные_cooling_system_type="heat_pump_cooling"), {col_cool_pur}{month_row}, 0)+IF(OR(Входные_данные_dhw_system_type="electric_water_heater", Входные_данные_dhw_system_type="heat_pump_water_heater"), {col_dhw_pur}{month_row}, 0)+{col_light}{month_row}+{col_equip}{month_row}'
        
        # Wood pellets
        ws.cell(month_row, cols['Пеллеты']).value = f'=IF(Входные_данные_heating_system_type="wood_pellet_boiler", {col_heat_pur}{month_row}, 0)'
        
        # Biogas
        ws.cell(month_row, cols['Биогаз']).value = f'=IF(Входные_данные_heating_system_type="biogas_boiler", {col_heat_pur}{month_row}, 0)'
        
        # Coal (placeholder)
        ws.cell(month_row, cols['Уголь']).value = '=0'
        
        # PV electricity (placeholder)
        ws.cell(month_row, cols['ФЭ_электричество']).value = '=0'
        
        # Totals
        col_tot_del = get_column_letter(cols['Всего_потребность'])
        col_tot_pur = get_column_letter(cols['Всего_покупное'])
        ws.cell(month_row, cols['Всего_потребность']).value = f'={col_qh}{month_row}+{col_qc}{month_row}+{col_qdhw}{month_row}+{col_light}{month_row}+{col_equip}{month_row}'
        ws.cell(month_row, cols['Всего_покупное']).value = f'={col_ng}{month_row}+{col_oil}{month_row}+{col_elec}{month_row}+{col_wp}{month_row}+{col_bg}{month_row}'
        
        # Carbon emissions (kgCO2e) = sum of (fuel_energy × fuel_factor) for each fuel type
        # Natural gas, Oil, Wood pellets, Biogas, Coal use single factors from _Списки
        # Electricity uses monthly factors from Входные_данные
        col_coal = get_column_letter(cols['Уголь'])
        
        # Natural gas emissions
        col_ng_emissions = get_column_letter(cols['Выбросы_Природный_газ_гCO2экв'])
        ws.cell(month_row, cols['Выбросы_Природный_газ_гCO2экв']).value = f'={col_ng}{month_row} * VLOOKUP("Природный газ", {wb._fuel_emissions_factors_range}, 2, FALSE)'
        
        # Oil emissions
        col_oil_emissions = get_column_letter(cols['Выбросы_Нефть_гCO2экв'])
        ws.cell(month_row, cols['Выбросы_Нефть_гCO2экв']).value = f'={col_oil}{month_row} * VLOOKUP("Нефть", {wb._fuel_emissions_factors_range}, 2, FALSE)'
        
        # Wood pellets emissions
        col_wp_emissions = get_column_letter(cols['Выбросы_Пеллеты_гCO2экв'])
        ws.cell(month_row, cols['Выбросы_Пеллеты_гCO2экв']).value = f'={col_wp}{month_row} * VLOOKUP("Пеллеты", {wb._fuel_emissions_factors_range}, 2, FALSE)'
        
        # Biogas emissions
        col_bg_emissions = get_column_letter(cols['Выбросы_Биогаз_гCO2экв'])
        ws.cell(month_row, cols['Выбросы_Биогаз_гCO2экв']).value = f'={col_bg}{month_row} * VLOOKUP("Биогаз", {wb._fuel_emissions_factors_range}, 2, FALSE)'
        
        # Coal emissions
        col_coal_emissions = get_column_letter(cols['Выбросы_Уголь_гCO2экв'])
        ws.cell(month_row, cols['Выбросы_Уголь_гCO2экв']).value = f'={col_coal}{month_row} * VLOOKUP("Уголь", {wb._fuel_emissions_factors_range}, 2, FALSE)'
        
        # PV electricity emissions
        ws.cell(month_row, cols['Выбросы_ФЭ_электричество_гCO2экв']).value = 0
        
        # grid electricity emissions (monthly factor)
        col_emissions_factor = get_column_letter(cols['Месячный_Коэффициент_Углерода_гCO2экв/кВт·ч'])
        col_grid_electricity_emissions = get_column_letter(cols['Выбросы_Электричество_гCO2экв'])
        ws.cell(month_row, cols['Выбросы_Электричество_гCO2экв']).value = f'={col_elec}{month_row} * {col_emissions_factor}{month_row}'
        
        # total emissions from summing the individual emissions
        col_total_emissions = get_column_letter(cols['Всего_выбросы_гCO2экв'])
        ws.cell(month_row, cols['Всего_выбросы_гCO2экв']).value = f'={col_ng_emissions}{month_row}+{col_oil_emissions}{month_row}+{col_wp_emissions}{month_row}+{col_bg_emissions}{month_row}+{col_coal_emissions}{month_row}+{col_grid_electricity_emissions}{month_row}'
        
        # Apply borders
        for col in range(1, len(headers) + 1):
            ws.cell(month_row, col).border = border
    
    # Set column widths
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 12
    
    # Freeze panes
    ws.freeze_panes = 'A2'
    
    # Store direct cell references for use in Results sheet (no named ranges to avoid Excel shifting issues)
    # Data starts at row 2 (header is row 1), ends at row 13 (12 months)
    data_start_row = 2
    data_end_row = 13
    calc_cm.calc_refs = {
        'Q_H_потребность': f"Расчеты!${get_column_letter(cols['Q_H_потребность'])}{data_start_row}:${get_column_letter(cols['Q_H_потребность'])}{data_end_row}",
        'Q_C_потребность': f"Расчеты!${get_column_letter(cols['Q_C_потребность'])}{data_start_row}:${get_column_letter(cols['Q_C_потребность'])}{data_end_row}",
        'Q_ГВС_потребность': f"Расчеты!${get_column_letter(cols['Q_ГВС_потребность'])}{data_start_row}:${get_column_letter(cols['Q_ГВС_потребность'])}{data_end_row}",
        'E_освещение': f"Расчеты!${get_column_letter(cols['E_освещение'])}{data_start_row}:${get_column_letter(cols['E_освещение'])}{data_end_row}",
        'E_оборудование': f"Расчеты!${get_column_letter(cols['E_оборудование'])}{data_start_row}:${get_column_letter(cols['E_оборудование'])}{data_end_row}",
        'Отопление_покупное': f"Расчеты!${get_column_letter(cols['Отопление_покупное'])}{data_start_row}:${get_column_letter(cols['Отопление_покупное'])}{data_end_row}",
        'Охлаждение_покупное': f"Расчеты!${get_column_letter(cols['Охлаждение_покупное'])}{data_start_row}:${get_column_letter(cols['Охлаждение_покупное'])}{data_end_row}",
        'ГВС_покупное': f"Расчеты!${get_column_letter(cols['ГВС_покупное'])}{data_start_row}:${get_column_letter(cols['ГВС_покупное'])}{data_end_row}",
        'Всего_потребность': f"Расчеты!${get_column_letter(cols['Всего_потребность'])}{data_start_row}:${get_column_letter(cols['Всего_потребность'])}{data_end_row}",
        'Всего_покупное': f"Расчеты!${get_column_letter(cols['Всего_покупное'])}{data_start_row}:${get_column_letter(cols['Всего_покупное'])}{data_end_row}",
        'Всего_выбросы_гCO2экв': f"Расчеты!${get_column_letter(cols['Всего_выбросы_гCO2экв'])}{data_start_row}:${get_column_letter(cols['Всего_выбросы_гCO2экв'])}{data_end_row}",
    }
    
    return calc_cm, cols


def create_results_sheet(wb, calc_cols):
    """Create the Results Summary sheet."""
    ws = wb.create_sheet('Результаты', 2)
    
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
    ws[f'A{row}'] = 'Сводка энергопотребления здания - Годовые результаты'
    ws[f'A{row}'].font = title_font
    ws[f'A{row}'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
    row += 2
    
    # Annual Totals
    ws[f'A{row}'] = 'Годовые итоги'
    ws[f'A{row}'].font = section_font
    row += 1
    
    ws[f'A{row}'] = 'Общая потребность в энергии:'
    ws[f'B{row}'] = f'=SUM(Расчеты!${get_column_letter(calc_cols["Всего_потребность"])}$2:${get_column_letter(calc_cols["Всего_потребность"])}$13)'
    ws[f'C{row}'] = 'кВт·ч/год'
    total_delivered_row = row
    row += 1
    
    ws[f'A{row}'] = 'Общая покупная энергия:'
    ws[f'B{row}'] = f'=SUM(Расчеты!${get_column_letter(calc_cols["Всего_покупное"])}$2:${get_column_letter(calc_cols["Всего_покупное"])}$13)'
    ws[f'C{row}'] = 'кВт·ч/год'
    total_purchased_row = row
    row += 1
    
    ws[f'A{row}'] = 'Удельное энергопотребление:'
    ws[f'B{row}'] = f'=B{total_purchased_row}/Входные_данные_floor_area'
    ws[f'C{row}'] = 'кВт·ч/м²/год'
    row += 1
    
    ws[f'A{row}'] = 'Площадь пола:'
    ws[f'B{row}'] = '=Входные_данные_floor_area'
    ws[f'C{row}'] = 'м²'
    row += 1
    
    # total emissions
    ws[f'A{row}'] = 'Общие выбросы:'
    ws[f'B{row}'] = f'=SUM(Расчеты!${get_column_letter(calc_cols["Всего_выбросы_гCO2экв"])}$2:${get_column_letter(calc_cols["Всего_выбросы_гCO2экв"])}$13) / 1000'
    ws[f'C{row}'] = 'кгCO2экв/год'
    total_emissions_row = row
    row += 1
    
    row += 1
    
    # End-Use Breakdown
    end_use_start_row = row
    ws[f'A{row}'] = 'Распределение энергии по видам потребления'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Вид потребления', 'Потребность (кВт·ч)', 'Покупная (кВт·ч)', '% от общего']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    end_uses = [
        ('Отопление', 'Q_H_потребность', 'Отопление_покупное'),
        ('Охлаждение', 'Q_C_потребность', 'Охлаждение_покупное'),
        ('ГВС', 'Q_ГВС_потребность', 'ГВС_покупное'),
        ('Освещение', 'E_освещение', 'E_освещение'),
        ('Оборудование', 'E_оборудование', 'E_оборудование'),
    ]
    
    for end_use, del_col_key, pur_col_key in end_uses:
        ws.cell(row, 1).value = end_use
        del_col = get_column_letter(calc_cols[del_col_key])
        pur_col = get_column_letter(calc_cols[pur_col_key])
        ws.cell(row, 2).value = f'=SUM(Расчеты!${del_col}$2:${del_col}$13)'
        ws.cell(row, 3).value = f'=SUM(Расчеты!${pur_col}$2:${pur_col}$13)'
        ws.cell(row, 4).value = f'=C{row}/B{total_purchased_row}*100'
        
        for col in range(1, 5):
            ws.cell(row, col).border = border
            if col > 1:
                ws.cell(row, col).alignment = Alignment(horizontal='right')
        
        row += 1
    
    row += 1
    
    # Fuel Breakdown
    fuel_start_row = row
    ws[f'A{row}'] = 'Распределение энергии по видам топлива'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Вид топлива', 'Всего (кВт·ч)', '% от общего']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    sheet_name_calc = 'Расчеты'
    fuels = [
        ('Природный газ', f"{sheet_name_calc}!${get_column_letter(calc_cols['Природный_газ'])}2:${get_column_letter(calc_cols['Природный_газ'])}13"),
        ('Нефть', f"{sheet_name_calc}!${get_column_letter(calc_cols['Нефть'])}2:${get_column_letter(calc_cols['Нефть'])}13"),
        ('Электричество', f"{sheet_name_calc}!${get_column_letter(calc_cols['Электричество'])}2:${get_column_letter(calc_cols['Электричество'])}13"),
        ('Пеллеты', f"{sheet_name_calc}!${get_column_letter(calc_cols['Пеллеты'])}2:${get_column_letter(calc_cols['Пеллеты'])}13"),
        ('Биогаз', f"{sheet_name_calc}!${get_column_letter(calc_cols['Биогаз'])}2:${get_column_letter(calc_cols['Биогаз'])}13"),
        ('Уголь', f"{sheet_name_calc}!${get_column_letter(calc_cols['Уголь'])}2:${get_column_letter(calc_cols['Уголь'])}13"),
        ('ФЭ электричество', f"{sheet_name_calc}!${get_column_letter(calc_cols['ФЭ_электричество'])}2:${get_column_letter(calc_cols['ФЭ_электричество'])}13"),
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
    ws[f'A{row}'] = 'Месячная сводка энергопотребления'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Месяц', 'Отопление', 'Охлаждение', 'ГВС', 'Освещение', 'Оборудование', 'Всего']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    monthly_start_row = row
    sheet_name_calc = 'Расчеты'
    for month_idx in range(12):
        calc_row = 2 + month_idx
        ws.cell(row, 1).value = MONTHS[month_idx]
        ws.cell(row, 2).value = f'={sheet_name_calc}!{get_column_letter(calc_cols["Q_H_потребность"])}{calc_row}'
        ws.cell(row, 3).value = f'={sheet_name_calc}!{get_column_letter(calc_cols["Q_C_потребность"])}{calc_row}'
        ws.cell(row, 4).value = f'={sheet_name_calc}!{get_column_letter(calc_cols["Q_ГВС_потребность"])}{calc_row}'
        ws.cell(row, 5).value = f'={sheet_name_calc}!{get_column_letter(calc_cols["E_освещение"])}{calc_row}'
        ws.cell(row, 6).value = f'={sheet_name_calc}!{get_column_letter(calc_cols["E_оборудование"])}{calc_row}'
        ws.cell(row, 7).value = f'=SUM(B{row}:F{row})'
        
        for col in range(1, 8):
            ws.cell(row, col).border = border
            if col > 1:
                ws.cell(row, col).alignment = Alignment(horizontal='right')
        
        row += 1
    
    row += 1
    
    # Emissions Breakdown by Fuel Type
    emissions_start_row = row
    ws[f'A{row}'] = 'Распределение выбросов по видам топлива'
    ws[f'A{row}'].font = section_font
    row += 1
    
    headers = ['Вид топлива', 'Всего (кгCO2экв)', '% от общего']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    row += 1
    
    fuels_emissions = [
        ('Природный газ', f"Расчеты!${get_column_letter(calc_cols['Выбросы_Природный_газ_гCO2экв'])}2:${get_column_letter(calc_cols['Выбросы_Природный_газ_гCO2экв'])}13"),
        ('Нефть', f"Расчеты!${get_column_letter(calc_cols['Выбросы_Нефть_гCO2экв'])}2:${get_column_letter(calc_cols['Выбросы_Нефть_гCO2экв'])}13"),
        ('Электричество', f"Расчеты!${get_column_letter(calc_cols['Выбросы_Электричество_гCO2экв'])}2:${get_column_letter(calc_cols['Выбросы_Электричество_гCO2экв'])}13"),
        ('Пеллеты', f"Расчеты!${get_column_letter(calc_cols['Выбросы_Пеллеты_гCO2экв'])}2:${get_column_letter(calc_cols['Выбросы_Пеллеты_гCO2экв'])}13"),
        ('Биогаз', f"Расчеты!${get_column_letter(calc_cols['Выбросы_Биогаз_гCO2экв'])}2:${get_column_letter(calc_cols['Выбросы_Биогаз_гCO2экв'])}13"),
        ('Уголь', f"Расчеты!${get_column_letter(calc_cols['Выбросы_Уголь_гCO2экв'])}2:${get_column_letter(calc_cols['Выбросы_Уголь_гCO2экв'])}13"),
        ('ФЭ Электричество', 0),
    ]
    
    for fuel, ref_range in fuels_emissions:
        ws.cell(row, 1).value = fuel
        if ref_range == 0:
            ws.cell(row, 2).value = 0
        else:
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


def create_charts_sheet(wb, monthly_start_row):
    """Create the Charts sheet with visualizations."""
    ws = wb.create_sheet('Графики', 3)
    
    # Title
    ws['A1'] = 'Графики анализа энергопотребления'
    ws['A1'].font = Font(bold=True, size=14)
    
    # Chart 1: Pie Chart - Energy by End Use
    pie1 = PieChart()
    pie1.title = "Распределение энергии по видам потребления"
    pie1.height = 10
    pie1.width = 15
    
    # Data from Results sheet (End Use breakdown) - Purchased energy column
    data = Reference(wb['Результаты'], min_col=3, min_row=11, max_row=15)
    cats = Reference(wb['Результаты'], min_col=1, min_row=11, max_row=15)
    
    pie1.add_data(data, titles_from_data=False)
    pie1.set_categories(cats)
    pie1.dataLabels = DataLabelList()
    pie1.dataLabels.showVal = True
    
    ws.add_chart(pie1, "A3")
    
    # Chart 2: Pie Chart - Energy by Fuel Type
    pie2 = PieChart()
    pie2.title = "Распределение энергии по видам топлива"
    pie2.height = 10
    pie2.width = 15
    
    # Data from Results sheet (Fuel breakdown)
    data2 = Reference(wb['Результаты'], min_col=2, min_row=19, max_row=25)
    cats2 = Reference(wb['Результаты'], min_col=1, min_row=19, max_row=25)
    
    pie2.add_data(data2, titles_from_data=False)
    pie2.set_categories(cats2)
    pie2.dataLabels = DataLabelList()
    pie2.dataLabels.showVal = True
    
    ws.add_chart(pie2, "Q3")
    
    # Chart 3: Stacked Bar Chart - Monthly Energy Use
    bar1 = BarChart()
    bar1.type = "col"
    bar1.style = 10
    bar1.title = "Месячное энергопотребление по видам"
    bar1.y_axis.title = 'Energy (kWh)'
    bar1.x_axis.title = 'Месяц'
    bar1.height = 10
    bar1.width = 20
    
    # Data from Results sheet (Monthly summary) - includes header row
    data3 = Reference(wb['Результаты'], min_col=2, min_row=monthly_start_row - 1, max_col=6, max_row=monthly_start_row + 11)
    cats3 = Reference(wb['Результаты'], min_col=1, min_row=monthly_start_row, max_row=monthly_start_row + 11)
    
    bar1.add_data(data3, titles_from_data=True)
    bar1.set_categories(cats3)
    bar1.grouping = "stacked"
    
    ws.add_chart(bar1, "A20")
    
    # Chart 4: Line Chart - Monthly Heating and Cooling
    line1 = LineChart()
    line1.title = "Месячная потребность в отоплении и охлаждении"
    line1.y_axis.title = 'Energy (kWh)'
    line1.x_axis.title = 'Месяц'
    line1.height = 10
    line1.width = 20
    
    # Data from Results sheet - includes header row
    data4 = Reference(wb['Результаты'], min_col=2, min_row=monthly_start_row - 1, max_col=3, max_row=monthly_start_row + 11)
    cats4 = Reference(wb['Результаты'], min_col=1, min_row=monthly_start_row, max_row=monthly_start_row + 11)
    
    line1.add_data(data4, titles_from_data=True)
    line1.set_categories(cats4)
    
    ws.add_chart(line1, "Q20")


def create_readme_sheet(wb):
    """Create a README sheet with instructions and input descriptions."""
    ws = wb.create_sheet('РУКОВОДСТВО', 0)  # Put README first
    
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
    ws[f'A{row}'] = 'Калькулятор энергопотребления зданий - Руководство пользователя'
    ws[f'A{row}'].font = title_font
    ws[f'A{row}'].fill = title_fill
    ws[f'A{row}'].alignment = Alignment(horizontal='center', vertical='center')
    row += 2
    
    # Overview
    ws[f'A{row}'] = 'Обзор'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    overview_text = [
        'Эта книга рассчитывает энергопотребление здания для отопления, охлаждения, горячего водоснабжения (ГВС),',
        'освещения и оборудования, используя метод ISO 13790 квазистационарного теплового баланса.',
        '',
        'Калькулятор использует месячные интервалы (12 месяцев) и учитывает:',
        '• Теплопередачу через ограждающие конструкции (трансмиссионные и вентиляционные потери)',
        '• Солнечные и внутренние теплопоступления',
        '• Эффективность систем (преобразует потребность в энергию в покупную энергию)',
        '• Распределение по видам топлива (природный газ, нефть, электричество, пеллеты, биогаз, уголь)',
        '• Расчет выбросов углерода на основе факторов выбросов для каждого вида топлива и месячных факторов для электроэнергии',
        '',
        'Результаты представлены в виде годовых итогов, месячных разбивок, выбросов углерода и визуальных графиков.'
    ]
    
    for line in overview_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # How to Use
    ws[f'A{row}'] = 'Как использовать'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    instructions = [
        'Шаг 1: Введите параметры здания',
        '   Перейдите на лист "Входные_данные" и заполните все параметры здания:',
        '   • Раздел A: Ограждающие конструкции (площадь пола, площади стен/окон, коэффициенты теплопередачи)',
        '   • Раздел B: Вентиляция (расходы воздуха, инфильтрация, рекуперация)',
        '   • Раздел C: Солнечные свойства (G-значение, коэффициент затенения)',
        '   • Раздел D: Климатические уставки (температуры отопления/охлаждения, постоянная времени)',
        '   • Раздел E: Внутренние теплопоступления (люди, освещение, оборудование)',
        '   • Раздел F: Параметры ГВС (потребление воды, уставка, потери)',
        '   • Раздел G: Системы ОВК (выберите типы систем из выпадающих списков)',
        '   • Раздел H: Месячные климатические данные (температура, солнечная радиация, форм-факторы, коэффициенты углерода)',
        '',
        'Шаг 2: Просмотрите результаты',
        '   • Перейдите на лист "Результаты" для просмотра годовых итогов и разбивок',
        '   • Проверьте общие выбросы углерода и разбивку по видам топлива',
        '   • Проверьте лист "Графики" для визуализаций',
        '   • Просмотрите лист "Расчеты" для детальных месячных разбивок',
        '',
        'Шаг 3: Измените сценарии',
        '   • Измените типы систем, чтобы увидеть изменения в распределении топлива',
        '   • Настройте параметры здания, чтобы увидеть влияние на энергопотребление',
        '   • Измените месячные климатические данные и коэффициенты углерода для разных местоположений',
        '   • Настройте параметры здания, чтобы увидеть влияние на энергопотребление',
        '   • Измените месячные климатические данные для разных местоположений',
        '',
        'Примечание: Книга поставляется с предзаполненными значениями по умолчанию для типичного жилого здания.'
    ]
    
    for line in instructions:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # Input Descriptions
    ws[f'A{row}'] = 'Описание входных параметров'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    # Section A
    ws[f'A{row}'] = 'Раздел A: Ограждающие конструкции'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_a = [
        ('Площадь пола', 'Общая отапливаемая площадь пола в квадратных метрах (м²)'),
        ('Площадь непрозрачных ограждений', 'Общая площадь непрозрачных ограждающих конструкций (стены, крыша) в м²'),
        ('Площадь окон', 'Общая площадь остекления в м²'),
        ('Коэффициент теплопередачи непрозрачных конструкций', 'Средний коэффициент теплопередачи непрозрачных поверхностей в Вт/м²К (меньше = лучше изоляция)'),
        ('Коэффициент теплопередачи окон', 'Средний коэффициент теплопередачи окон в Вт/м²К'),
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
    ws[f'A{row}'] = 'Раздел B: Вентиляция'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_b = [
        ('Приток наружного воздуха', 'Расход механической вентиляции в м³/ч на м² площади пола'),
        ('Инфильтрация', 'Расход неконтролируемой утечки воздуха в м³/ч на м²'),
        ('Эффективность рекуперации', 'Эффективность системы рекуперации тепла (0-1, где 1 = 100% рекуперация)'),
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
    ws[f'A{row}'] = 'Раздел C: Солнечные свойства'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_c = [
        ('G-значение (коэффициент пропускания солнечной энергии)', 'Коэффициент пропускания солнечной энергии (0-1), доля солнечной радиации, проходящей через остекление'),
        ('Коэффициент затенения', 'Коэффициент снижения внешнего затенения (0-1, где 1 = нет затенения)'),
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
    ws[f'A{row}'] = 'Раздел D: Климат и уставки'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_d = [
        ('Температура отопления', 'Температура воздуха в помещении в отопительный сезон (°C)'),
        ('Температура охлаждения', 'Температура воздуха в помещении в сезон охлаждения (°C)'),
        ('Постоянная времени', 'Постоянная времени тепловой массы здания в часах (обычно 50-250 часов)'),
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
    ws[f'A{row}'] = 'Раздел E: Внутренние теплопоступления'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_e = [
        ('Тепловыделения от людей', 'Тепловыделения на одного человека в Ваттах (Вт)'),
        ('Часы присутствия людей', 'Общее количество человеко-часов в месяц'),
        ('Мощность освещения', 'Общая мощность освещения в Ваттах'),
        ('Часы работы освещения', 'Общее количество часов работы освещения в месяц'),
        ('Мощность оборудования', 'Общая мощность оборудования/розеточных нагрузок в Ваттах'),
        ('Часы работы оборудования', 'Общее количество часов работы оборудования в месяц'),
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
    ws[f'A{row}'] = 'Раздел F: Горячее водоснабжение (ГВС)'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_f = [
        ('Суточное потребление воды', 'Потребление горячей воды в литрах в день (л/день)'),
        ('Температура ГВС', 'Температура подачи горячей воды (°C, обычно 60°C)'),
        ('Объем накопительного бака', 'Объем накопительного бака горячей воды в литрах (информационный)'),
        ('Потери накопительного бака', 'Суточные потери энергии от накопительного бака в кВт·ч/день'),
        ('Эффективность распределения', 'Эффективность системы распределения трубопроводов (0-1, обычно 0.7-0.95)'),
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
    ws[f'A{row}'] = 'Раздел G: Системы ОВК'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_g = [
        ('Выпадающие списки типов систем', 'Выберите тип системы из выпадающего меню. Эффективность/COP обновляется автоматически.'),
        ('Эффективность/COP', 'Эффективность системы (0-1 для тепловых систем) или COP (коэффициент производительности, обычно 2-5 для тепловых насосов). Можно изменить вручную.'),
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
    ws[f'A{row}'] = 'Раздел H: Месячные климатические данные'
    ws[f'A{row}'].font = subheading_font
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    inputs_h = [
        ('Температура (°C)', 'Средняя температура наружного воздуха за месяц'),
        ('Солнечная радиация (кВт·ч/м²)', 'Общая солнечная радиация на горизонтальную поверхность за месяц'),
        ('Форм-фактор', 'См. подробное объяснение ниже'),
        ('Температура холодной воды (°C)', 'Средняя температура холодной воды за месяц'),
        ('Дней', 'Количество дней в месяце (устанавливается автоматически)'),
        ('Часов', 'Количество часов в месяце (устанавливается автоматически)'),
        ('Коэффициент углерода (гCO2экв/кВт·ч)', 'Месячный коэффициент выбросов углерода от электросети. Используется для расчета выбросов углерода, связанных с электроэнергией. Типичные значения: 200-600 гCO2экв/кВт·ч в зависимости от состава сети и сезона.'),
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
    ws[f'A{row}'] = '  Форм-фактор - Подробное объяснение:'
    ws[f'A{row}'].font = Font(bold=True, size=10, color='C00000')
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    form_factor_text = [
        'Форм-фактор учитывает, как ориентация и наклон окон влияют на солнечные теплопоступления в течение года.',
        'Он преобразует горизонтальную солнечную радиацию (что вы вводите) в радиацию на фактических поверхностях окон.',
        '',
        'Что он представляет:',
        '• Форм-фактор = (Солнечная радиация на окне) / (Солнечная радиация на горизонтальной поверхности)',
        '• Значения от 0 до 1 (иногда немного выше 1 для оптимальных ориентаций)',
        '• Изменяется по месяцам из-за изменения углов солнца',
        '',
        'Ключевые факторы:',
        '1. Ориентация окон (азимут):',
        '   • Южные окна (Северное полушарие): Наибольшие теплопоступления, особенно зимой',
        '   • Северные окна: Наименьшие теплопоступления, относительно постоянные круглый год',
        '   • Восточные/Западные окна: Умеренные теплопоступления, пик утром/вечером',
        '',
        '2. Наклон окон (инклинация):',
        '   • Вертикальные окна (90°): Стандарт для стен',
        '   • Горизонтальные (0°): Зенитные фонари/окна в крыше',
        '   • Наклонные (30-60°): Обычно для окон в крыше, оптимальны для сбора солнечной энергии',
        '',
        '3. Широта и сезон:',
        '   • Зима: Низкий угол солнца благоприятствует южным вертикальным окнам',
        '   • Лето: Высокий угол солнца снижает теплопоступления на вертикальных окнах',
        '   • Весна/Осень: Промежуточные значения',
        '',
        'Типичные значения форм-фактора (Северное полушарие, вертикальные окна):',
        '',
        'Южные окна:',
        '  • Зимние месяцы (Дек-Фев): 0.75-0.90 (высокие теплопоступления)',
        '  • Весна/Осень (Мар-Май, Сен-Ноя): 0.60-0.75 (умеренные)',
        '  • Летние месяцы (Июн-Авг): 0.50-0.65 (ниже из-за высокого угла солнца)',
        '',
        'Восточные/Западные окна:',
        '  • Все месяцы: 0.50-0.70 (относительно постоянные)',
        '',
        'Северные окна:',
        '  • Все месяцы: 0.30-0.50 (низкие, относительно постоянные)',
        '',
        'Горизонтальные окна (Зенитные фонари):',
        '  • Летние месяцы: 0.80-1.00 (высокие теплопоступления)',
        '  • Зимние месяцы: 0.40-0.60 (ниже теплопоступления)',
        '',
        'Как определить значения:',
        '',
        'Вариант 1: Использовать значения по умолчанию (упрощенно)',
        '  • Если окна в основном южные: Используйте значения по умолчанию (0.60-0.84)',
        '  • Если окна обращены в разные стороны: Используйте среднее или взвешенное среднее',
        '',
        'Вариант 2: Рассчитать из геометрии окон',
        '  • Используйте расчеты углов солнца на основе:',
        '    - Широты здания',
        '    - Ориентации окон (азимутальный угол)',
        '    - Наклона окон (угол инклинации)',
        '  • Инструменты (например, PVGIS, EnergyPlus) могут рассчитать это',
        '',
        'Вариант 3: Использовать типичные значения по ориентации',
        '  • Южные вертикальные: Начните с 0.75 (зима), 0.65 (лето)',
        '  • Восточные/Западные вертикальные: Используйте 0.60 круглый год',
        '  • Северные вертикальные: Используйте 0.40 круглый год',
        '  • Настройте в зависимости от вашего конкретного здания',
        '',
        'Важные примечания:',
        '• Форм-факторы различаются по месяцам - введите разные значения для каждого месяца',
        '• Если окна обращены в разные стороны, рассчитайте взвешенное среднее:',
        '  Форм-фактор = Σ(Площадь окна × Форм-фактор) / Общая площадь окон',
        '• Значения по умолчанию предполагают южные вертикальные окна в Центральной Европе',
        '• Для зданий со смешанными ориентациями используйте взвешенное по площади среднее',
        '',
        'Пример расчета:',
        '  Здание имеет:',
        '    • 20 м² южных окон (форм-фактор = 0.75 зимой)',
        '    • 10 м² северных окон (форм-фактор = 0.40 зимой)',
        '  Взвешенный средний форм-фактор = (20×0.75 + 10×0.40) / 30 = 0.63',
        '',
        'Если сомневаетесь:',
        '  • Используйте значения по умолчанию (0.60-0.84) для типичных жилых зданий',
        '  • Настройте ±0.10-0.15 в зависимости от ориентации окон',
        '  • Южные: Используйте более высокие значения (0.70-0.85)',
        '  • Северные: Используйте более низкие значения (0.40-0.55)'
    ]
    
    for line in form_factor_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # Understanding Results
    ws[f'A{row}'] = 'Понимание результатов'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    results_text = [
        'Потребность в энергии vs Покупная энергия:',
        '• Потребность в энергии = Энергия, доставленная в помещение (что нужно зданию)',
        '• Покупная энергия = Энергия, за которую вы платите (потребность ÷ эффективность системы)',
        '',
        'Пример: Если потребность в отоплении составляет 3,824 кВт·ч, а эффективность котла 90%:',
        '  Покупная энергия = 3,824 ÷ 0.90 = 4,249 кВт·ч природного газа',
        '',
        'Распределение по видам топлива:',
        '• Энергия распределяется по видам топлива на основе выбранного типа системы',
        '• Природный газ: Газовые котлы и газовые водонагреватели',
        '• Электричество: Тепловые насосы, электрическое отопление, кондиционеры, освещение, оборудование',
        '• Нефть: Масляные котлы',
        '• Пеллеты: Котлы на пеллетах',
        '• Биогаз: Биогазовые котлы',
        '',
        'Выбросы углерода:',
        '• Общие выбросы углерода рассчитываются ежемесячно и суммируются за год',
        '• Выбросы от электроэнергии: Использует месячные коэффициенты углерода из раздела H (варьируется по месяцам)',
        '• Другие виды топлива: Используют единые коэффициенты выбросов, хранящиеся в скрытом листе _Списки',
        '  - Природный газ: 200 гCO2экв/кВт·ч',
        '  - Нефть: 270 гCO2экв/кВт·ч',
        '  - Пеллеты: 30 гCO2экв/кВт·ч',
        '  - Биогаз: 20 гCO2экв/кВт·ч',
        '  - Уголь: 350 гCO2экв/кВт·ч',
        '• Результаты показывают общие выбросы в кгCO2экв/год и разбивку по видам топлива',
        '',
        'Удельное энергопотребление:',
        '• Общая покупная энергия ÷ площадь пола = кВт·ч/м²/год',
        '• Типичное жилое здание: 50-150 кВт·ч/м²/год',
        '• Высокопроизводительное: 20-50 кВт·ч/м²/год'
    ]
    
    for line in results_text:
        ws[f'A{row}'] = line
        ws[f'A{row}'].font = body_font
        ws.merge_cells(f'A{row}:D{row}')
        row += 1
    
    row += 1
    
    # Tips & Troubleshooting
    ws[f'A{row}'] = 'Советы и устранение неполадок'
    ws[f'A{row}'].font = heading_font
    ws[f'A{row}'].fill = heading_fill
    ws.merge_cells(f'A{row}:D{row}')
    row += 1
    
    tips_text = [
        '• Все формулы обновляются автоматически при изменении входных данных',
        '• Эффективность/COP системы обновляется автоматически при выборе типа системы',
        '• При необходимости можно вручную изменить значения эффективности',
        '• Месячные климатические данные должны отражать местоположение вашего здания',
        '• Форм-факторы учитывают ориентацию окон (южные = более высокие значения)',
        '• Коэффициенты углерода можно корректировать ежемесячно для отражения сезонных изменений состава сети',
        '',
        'Распространенные проблемы:',
        '• Ошибки #REF!: Проверьте, что все входные данные заполнены правильно',
        '• Нереалистичные результаты: Убедитесь, что коэффициенты теплопередачи и эффективность систем разумны',
        '• Отрицательные значения: Не должны возникать - проверьте входные данные на ошибки',
        '',
        'Для подробной документации по формулам см. формулы на листе Расчеты.'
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


def create_workbook():
    """Create the Excel workbook with all листов."""
    wb = Workbook()
    
    # Remove default sheet
    if 'Sheet' in wb.sheetnames:
        wb.remove(wb['Sheet'])
    
    # Create README sheet first
    create_readme_sheet(wb)
    
    # Create hidden lists sheet (for dropdowns)
    create_lists_sheet(wb)
    
    # Create листов in order
    inputs_cm, climate_start_row = create_inputs_sheet(wb)
    calc_cm, calc_cols = create_calculations_sheet(wb, inputs_cm, climate_start_row)
    monthly_start_row = create_results_sheet(wb, calc_cols)
    create_charts_sheet(wb, monthly_start_row)
    
    return wb


if __name__ == '__main__':
    print("Создание Excel-книги (v2 - robust implementation)...")
    wb = create_workbook()
    
    output_file = 'Building_Energy_Calculator_RU.xlsx'
    wb.save(output_file)
    print(f"Книга успешно создана: {output_file}")
    print(f"\nКнига содержит {len(wb.sheetnames)} листов:")
    for sheet in wb.sheetnames:
        print(f"  - {sheet}")
    print("\nKey improvements:")
    print("  - Named ranges for all inputs (Входные_данные_*)")
    print("  - Named ranges for monthly climate data")
    print("  - Named ranges for calculation results")
    print("  - INDEX() functions for monthly array access")
    print("  - Systematic cell management with CellManager class")
