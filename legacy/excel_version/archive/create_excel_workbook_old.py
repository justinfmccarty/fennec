"""
Excel Workbook Generator for Building Energy Calculator
Creates a professional Excel workbook with all calculations, formatting, and charts
"""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import PieChart, BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
from datetime import datetime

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

# Monthly climate defaults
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

# System types and fuel mapping
SYSTEM_TYPES = {
    'heating': ['gas_boiler', 'oil_boiler', 'electric_resistance', 'heat_pump', 'wood_pellet_boiler', 'biogas_boiler'],
    'cooling': ['air_conditioner', 'chiller', 'heat_pump_cooling'],
    'dhw': ['gas_water_heater', 'electric_water_heater', 'heat_pump_water_heater']
}

FUEL_MAP = {
    'gas_boiler': 'natural_gas',
    'oil_boiler': 'oil',
    'electric_resistance': 'electricity',
    'heat_pump': 'electricity',
    'air_conditioner': 'electricity',
    'chiller': 'electricity',
    'heat_pump_cooling': 'electricity',
    'gas_water_heater': 'natural_gas',
    'electric_water_heater': 'electricity',
    'heat_pump_water_heater': 'electricity',
    'wood_pellet_boiler': 'wood_pellets',
    'biogas_boiler': 'biogas',
}


def create_workbook():
    """Create the Excel workbook with all sheets."""
    wb = Workbook()
    
    # Remove default sheet
    if 'Sheet' in wb.sheetnames:
        wb.remove(wb['Sheet'])
    
    # Create sheets
    inputs_sheet = wb.create_sheet('Inputs', 0)
    calc_sheet = wb.create_sheet('Calculations', 1)
    results_sheet = wb.create_sheet('Results', 2)
    charts_sheet = wb.create_sheet('Charts', 3)
    
    # Build each sheet
    create_inputs_sheet(inputs_sheet)
    create_calculations_sheet(calc_sheet, inputs_sheet)
    create_results_sheet(results_sheet, calc_sheet, inputs_sheet)
    create_charts_sheet(charts_sheet, results_sheet, calc_sheet)
    
    return wb


def create_inputs_sheet(ws):
    """Create the Inputs sheet with all parameter sections."""
    
    # Styles
    header_font = Font(bold=True, size=12, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    section_font = Font(bold=True, size=11, color='FFFFFF')
    section_fill = PatternFill(start_color='70AD47', end_color='70AD47', fill_type='solid')
    label_font = Font(size=10)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    row = 1
    
    # Title
    ws.merge_cells(f'A{row}:B{row}')
    ws[f'A{row}'] = 'Building Energy Calculator - Input Parameters'
    ws[f'A{row}'].font = Font(bold=True, size=14)
    ws[f'A{row}'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
    row += 2
    
    # Section A: Building Envelope
    ws[f'A{row}'] = 'A. Building Envelope'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:B{row}')
    row += 1
    
    inputs = [
        ('Floor area', 'floor_area', 'm²', DEFAULTS['floor_area']),
        ('Opaque area', 'opaque_area', 'm²', DEFAULTS['opaque_area']),
        ('Window area', 'window_area', 'm²', DEFAULTS['window_area']),
        ('U-value opaque', 'u_value_opaque', 'W/m²K', DEFAULTS['u_value_opaque']),
        ('U-value windows', 'u_value_window', 'W/m²K', DEFAULTS['u_value_window']),
    ]
    
    for label, name, unit, default in inputs:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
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
    
    inputs = [
        ('Outdoor air flow', 'outdoor_air_flow', 'm³/h/m²', DEFAULTS['outdoor_air_flow']),
        ('Infiltration', 'infiltration', 'm³/h/m²', DEFAULTS['infiltration']),
        ('Heat recovery efficiency', 'heat_recovery', '0-1', DEFAULTS['heat_recovery']),
    ]
    
    for label, name, unit, default in inputs:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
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
    
    inputs = [
        ('G-value (SHGC)', 'g_value', '0-1', DEFAULTS['g_value']),
        ('Shading factor', 'shading_factor', '0-1', DEFAULTS['shading_factor']),
    ]
    
    for label, name, unit, default in inputs:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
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
    
    inputs = [
        ('Heating setpoint', 'heating_setpoint', '°C', DEFAULTS['heating_setpoint']),
        ('Cooling setpoint', 'cooling_setpoint', '°C', DEFAULTS['cooling_setpoint']),
        ('Time constant', 'time_constant', 'hours', DEFAULTS['time_constant']),
    ]
    
    for label, name, unit, default in inputs:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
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
    
    inputs = [
        ('People heat gain', 'people_heat_gain', 'W', DEFAULTS['people_heat_gain']),
        ('People hours', 'people_hours', 'h/month', DEFAULTS['people_hours']),
        ('Lighting power', 'lighting_power', 'W', DEFAULTS['lighting_power']),
        ('Lighting hours', 'lighting_hours', 'h/month', DEFAULTS['lighting_hours']),
        ('Equipment power', 'equipment_power', 'W', DEFAULTS['equipment_power']),
        ('Equipment hours', 'equipment_hours', 'h/month', DEFAULTS['equipment_hours']),
    ]
    
    for label, name, unit, default in inputs:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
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
    
    inputs = [
        ('Daily water usage', 'daily_water_usage', 'L/day', DEFAULTS['daily_water_usage']),
        ('DHW setpoint', 'dhw_setpoint', '°C', DEFAULTS['dhw_setpoint']),
        ('Storage tank volume', 'storage_tank_volume', 'L', DEFAULTS['storage_tank_volume']),
        ('Tank standby loss', 'tank_standby_loss', 'kWh/day', DEFAULTS['tank_standby_loss']),
        ('Distribution efficiency', 'distribution_efficiency', '0-1', DEFAULTS['distribution_efficiency']),
    ]
    
    for label, name, unit, default in inputs:
        ws[f'A{row}'] = label
        ws[f'A{row}'].font = label_font
        ws[f'B{row}'] = default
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
    ws[f'C{row}'] = 'dropdown'
    ws[f'C{row}'].font = Font(italic=True, size=9, color='666666')
    
    # Add data validation for heating system
    dv = DataValidation(type="list", formula1=f'"{",".join(SYSTEM_TYPES["heating"])}"', showDropDown=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Heating efficiency/COP'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['heating_efficiency']
    row += 1
    
    # Cooling system
    ws[f'A{row}'] = 'Cooling system type'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['cooling_system_type']
    
    # Add data validation for cooling system
    dv = DataValidation(type="list", formula1=f'"{",".join(SYSTEM_TYPES["cooling"])}"', showDropDown=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'Cooling efficiency/COP'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['cooling_efficiency']
    row += 1
    
    # DHW system
    ws[f'A{row}'] = 'DHW system type'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['dhw_system_type']
    
    # Add data validation for DHW system
    dv = DataValidation(type="list", formula1=f'"{",".join(SYSTEM_TYPES["dhw"])}"', showDropDown=True)
    ws.add_data_validation(dv)
    dv.add(ws[f'B{row}'])
    row += 1
    
    ws[f'A{row}'] = 'DHW efficiency/COP'
    ws[f'A{row}'].font = label_font
    ws[f'B{row}'] = DEFAULTS['dhw_efficiency']
    row += 2
    
    # Section H: Monthly Climate Data
    ws[f'A{row}'] = 'H. Monthly Climate Data'
    ws[f'A{row}'].font = section_font
    ws[f'A{row}'].fill = section_fill
    ws.merge_cells(f'A{row}:F{row}')
    row += 1
    
    # Headers
    headers = ['Month', 'Temp (°C)', 'Solar (kWh/m²)', 'Form Factor', 'Cold Water (°C)', 'Days', 'Hours']
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border
    
    row += 1
    
    # Monthly data
    for i, month in enumerate(MONTHS):
        ws.cell(row, 1).value = month
        ws.cell(row, 2).value = MONTHLY_CLIMATE[i]['temp']
        ws.cell(row, 3).value = MONTHLY_CLIMATE[i]['solar']
        ws.cell(row, 4).value = MONTHLY_CLIMATE[i]['form_factor']
        ws.cell(row, 5).value = MONTHLY_CLIMATE[i]['cold_water']
        ws.cell(row, 6).value = DAYS_IN_MONTH[i]
        ws.cell(row, 7).value = HOURS_IN_MONTH[i]
        
        for col in range(1, 8):
            cell = ws.cell(row, col)
            cell.border = border
            if col > 1:
                cell.alignment = Alignment(horizontal='right', vertical='center')
        
        row += 1
    
    # Set column widths
    ws.column_dimensions['A'].width = 25
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 12
    
    # Name key ranges for easier formula references
    # Note: We'll use direct cell references in formulas for clarity


def create_calculations_sheet(ws, inputs_ws):
    """Create the Calculations sheet with all monthly calculations."""
    
    # Styles
    header_font = Font(bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # Headers
    headers = [
        'Month', 'Days', 'Hours', 'T_outdoor', 'Solar', 'Form Factor', 'T_cold_water',
        'H_T', 'H_V', 'Q_T', 'Q_V', 'Q_s', 'Q_i', 'gamma', 'eta_g', 'Q_H_delivered',
        'Q_C_delivered', 'Q_DHW_delivered', 'E_lighting', 'E_equipment',
        'Heating_purchased', 'Cooling_purchased', 'DHW_purchased',
        'Natural_gas', 'Oil', 'Electricity', 'Wood_pellets', 'Biogas', 'Coal', 'PV_electricity',
        'Total_delivered', 'Total_purchased'
    ]
    
    row = 1
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col)
        cell.value = header
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border
    
    row = 2
    
    # Reference cells from Inputs sheet
    # Building envelope
    floor_area = 'Inputs!$B$3'
    opaque_area = 'Inputs!$B$4'
    window_area = 'Inputs!$B$5'
    u_opaque = 'Inputs!$B$6'
    u_window = 'Inputs!$B$7'
    
    # Ventilation
    outdoor_air = 'Inputs!$B$11'
    infiltration = 'Inputs!$B$12'
    heat_recovery = 'Inputs!$B$13'
    
    # Solar
    g_value = 'Inputs!$B$17'
    shading = 'Inputs!$B$18'
    
    # Setpoints
    heating_setpoint = 'Inputs!$B$22'
    cooling_setpoint = 'Inputs!$B$23'
    time_constant = 'Inputs!$B$24'
    
    # Internal gains
    people_gain = 'Inputs!$B$28'
    people_hours = 'Inputs!$B$29'
    lighting_power = 'Inputs!$B$30'
    lighting_hours = 'Inputs!$B$31'
    equipment_power = 'Inputs!$B$32'
    equipment_hours = 'Inputs!$B$33'
    
    # DHW
    daily_water = 'Inputs!$B$37'
    dhw_setpoint = 'Inputs!$B$38'
    tank_loss = 'Inputs!$B$40'
    dist_eff = 'Inputs!$B$41'
    
    # Systems
    heating_sys = 'Inputs!$B$45'
    heating_eff = 'Inputs!$B$46'
    cooling_sys = 'Inputs!$B$48'
    cooling_eff = 'Inputs!$B$49'
    dhw_sys = 'Inputs!$B$51'
    dhw_eff = 'Inputs!$B$52'
    
    # Monthly calculations for each month
    for month_idx in range(12):
        month_row = 2 + month_idx  # Row in Calculations sheet
        climate_row = 56 + month_idx  # Row in Inputs sheet (Section H data starts at row 56)
        
        # Month name
        ws.cell(month_row, 1).value = MONTHS[month_idx]
        
        # Days, Hours (from Inputs)
        ws.cell(month_row, 2).value = f'=Inputs!G{climate_row}'
        ws.cell(month_row, 3).value = f'=Inputs!H{climate_row}'
        
        # Climate data
        ws.cell(month_row, 4).value = f'=Inputs!B{climate_row}'  # T_outdoor
        ws.cell(month_row, 5).value = f'=Inputs!C{climate_row}'  # Solar
        ws.cell(month_row, 6).value = f'=Inputs!D{climate_row}'  # Form factor
        ws.cell(month_row, 7).value = f'=Inputs!E{climate_row}'  # T_cold_water
        
        # H_T (Transmission coefficient) - constant for all months
        ws.cell(month_row, 8).value = f'={opaque_area}*{u_opaque}+{window_area}*{u_window}'
        
        # H_V (Ventilation coefficient) - constant for all months
        ws.cell(month_row, 9).value = f'=1.2*1005/3600*{floor_area}*({outdoor_air}*(1-{heat_recovery})+{infiltration})'
        
        # Q_T (Transmission loss) - D{month_row} is T_outdoor
        ws.cell(month_row, 10).value = f'=IF({heating_setpoint}-D{month_row}>0, H{month_row}*({heating_setpoint}-D{month_row})*C{month_row}/1000, 0)'
        
        # Q_V (Ventilation loss) - D{month_row} is T_outdoor
        ws.cell(month_row, 11).value = f'=IF({heating_setpoint}-D{month_row}>0, I{month_row}*({heating_setpoint}-D{month_row})*C{month_row}/1000, 0)'
        
        # Q_s (Solar gain) - E{month_row} is Solar, F{month_row} is Form Factor
        ws.cell(month_row, 12).value = f'={window_area}*{g_value}*{shading}*F{month_row}*E{month_row}'
        
        # Q_i (Internal gain)
        ws.cell(month_row, 13).value = f'=({people_gain}*{people_hours}+{lighting_power}*{lighting_hours}+{equipment_power}*{equipment_hours})/1000'
        
        # gamma (gain/loss ratio) - J=Q_T (col 10), K=Q_V (col 11), L=Q_s (col 12), M=Q_i (col 13)
        ws.cell(month_row, 14).value = f'=IF((J{month_row}+K{month_row})>0, (L{month_row}+M{month_row})/(J{month_row}+K{month_row}), 0)'
        
        # eta_g (utilization factor) - complex formula, N{month_row} is gamma (col 14)
        ws.cell(month_row, 15).value = f'=IF(N{month_row}<=0, 0, IF(N{month_row}<1, 1, (1-N{month_row}^(1+{time_constant}/15))/(1-N{month_row}^(2+{time_constant}/15))))'
        
        # Q_H_delivered (Heating demand) - J=Q_T, K=Q_V, L=Q_s, M=Q_i, O=eta_g (col 15)
        ws.cell(month_row, 16).value = f'=MAX(0, J{month_row}+K{month_row}-O{month_row}*(L{month_row}+M{month_row}))'
        
        # Q_C_delivered (Cooling demand) - D{month_row} is T_outdoor, L=Q_s, M=Q_i
        ws.cell(month_row, 17).value = f'=IF(D{month_row}>{cooling_setpoint}, H{month_row}*(D{month_row}-{cooling_setpoint})*C{month_row}/1000+I{month_row}*(D{month_row}-{cooling_setpoint})*C{month_row}/1000+L{month_row}+M{month_row}, 0)'
        
        # Q_DHW_delivered - G{month_row} is T_cold_water, B{month_row} is Days
        q_heating_formula = f'={daily_water}*B{month_row}*1.163*({dhw_setpoint}-G{month_row})/1000'
        q_storage_formula = f'={tank_loss}*B{month_row}'
        q_distribution_formula = f'={daily_water}*B{month_row}*1.163*({dhw_setpoint}-G{month_row})/1000*(1-{dist_eff})/{dist_eff}'
        ws.cell(month_row, 18).value = f'={q_heating_formula}+{q_storage_formula}+{q_distribution_formula}'
        
        # E_lighting
        ws.cell(month_row, 19).value = f'={lighting_power}*{lighting_hours}/1000'
        
        # E_equipment
        ws.cell(month_row, 20).value = f'={equipment_power}*{equipment_hours}/1000'
        
        # Purchased energy
        ws.cell(month_row, 21).value = f'=P{month_row}/{heating_eff}'  # Heating purchased
        ws.cell(month_row, 22).value = f'=Q{month_row}/{cooling_eff}'  # Cooling purchased
        ws.cell(month_row, 23).value = f'=R{month_row}/{dhw_eff}'  # DHW purchased
        
        # Fuel allocation
        # Natural gas
        ws.cell(month_row, 24).value = f'=IF({heating_sys}="gas_boiler", U{month_row}, 0)+IF({dhw_sys}="gas_water_heater", W{month_row}, 0)'
        
        # Oil
        ws.cell(month_row, 25).value = f'=IF({heating_sys}="oil_boiler", U{month_row}, 0)'
        
        # Electricity
        ws.cell(month_row, 26).value = f'=IF({heating_sys}="electric_resistance", U{month_row}, 0)+IF({heating_sys}="heat_pump", U{month_row}, 0)+IF({cooling_sys}="air_conditioner", V{month_row}, 0)+IF({cooling_sys}="chiller", V{month_row}, 0)+IF({cooling_sys}="heat_pump_cooling", V{month_row}, 0)+IF({dhw_sys}="electric_water_heater", W{month_row}, 0)+IF({dhw_sys}="heat_pump_water_heater", W{month_row}, 0)+S{month_row}+T{month_row}'
        
        # Wood pellets
        ws.cell(month_row, 27).value = f'=IF({heating_sys}="wood_pellet_boiler", U{month_row}, 0)'
        
        # Biogas
        ws.cell(month_row, 28).value = f'=IF({heating_sys}="biogas_boiler", U{month_row}, 0)'
        
        # Coal (placeholder)
        ws.cell(month_row, 29).value = '=0'
        
        # PV electricity (placeholder)
        ws.cell(month_row, 30).value = '=0'
        
        # Totals
        ws.cell(month_row, 31).value = f'=P{month_row}+Q{month_row}+R{month_row}+S{month_row}+T{month_row}'
        ws.cell(month_row, 32).value = f'=X{month_row}+Y{month_row}+Z{month_row}+AA{month_row}+AB{month_row}+AC{month_row}+AD{month_row}'
        
        # Apply borders
        for col in range(1, len(headers) + 1):
            ws.cell(month_row, col).border = border
    
    # Set column widths
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 12
    
    # Freeze panes
    ws.freeze_panes = 'A2'


def create_results_sheet(ws, calc_ws, inputs_ws):
    """Create the Results Summary sheet."""
    
    # Styles
    title_font = Font(bold=True, size=14)
    header_font = Font(bold=True, size=11, color='FFFFFF')
    header_fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')
    section_font = Font(bold=True, size=12)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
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
    ws[f'B{row}'] = f'=SUM(Calculations!AE2:AE13)'  # AE = Total_delivered (col 31)
    ws[f'C{row}'] = 'kWh/year'
    row += 1
    
    ws[f'A{row}'] = 'Total Purchased Energy:'
    ws[f'B{row}'] = f'=SUM(Calculations!AF2:AF13)'  # AF = Total_purchased (col 32)
    ws[f'C{row}'] = 'kWh/year'
    row += 1
    
    floor_area_ref = 'Inputs!$B$3'
    specific_energy_row = row
    ws[f'A{row}'] = 'Specific Energy Use:'
    ws[f'B{row}'] = f'=B{row-1}/{floor_area_ref}'
    ws[f'C{row}'] = 'kWh/m²/year'
    row += 1
    
    ws[f'A{row}'] = 'Floor Area:'
    ws[f'B{row}'] = f'={floor_area_ref}'
    ws[f'C{row}'] = 'm²'
    row += 2
    
    # Store reference to total purchased energy (row 5)
    total_purchased_row = 5
    
    # End-Use Breakdown
    end_use_header_row = row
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
        ('Heating', 'P', 'U'),
        ('Cooling', 'Q', 'V'),
        ('DHW', 'R', 'W'),
        ('Lighting', 'S', 'S'),
        ('Equipment', 'T', 'T'),
    ]
    
    end_use_start_row = row
    
    for end_use, del_col, pur_col in end_uses:
        ws.cell(row, 1).value = end_use
        ws.cell(row, 2).value = f'=SUM(Calculations!{del_col}2:{del_col}13)'
        ws.cell(row, 3).value = f'=SUM(Calculations!{pur_col}2:{pur_col}13)'
        ws.cell(row, 4).value = f'=C{row}/B{total_purchased_row}*100'
        
        for col in range(1, 5):
            ws.cell(row, col).border = border
            if col > 1:
                ws.cell(row, col).alignment = Alignment(horizontal='right')
        
        row += 1
    
    row += 1
    
    # Fuel Breakdown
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
        ('Natural Gas', 'X'),
        ('Oil', 'Y'),
        ('Electricity', 'Z'),
        ('Wood Pellets', 'AA'),
        ('Biogas', 'AB'),
        ('Coal', 'AC'),
        ('PV Electricity', 'AD'),
    ]
    
    fuel_start_row = row
    for fuel, col in fuels:
        ws.cell(row, 1).value = fuel
        ws.cell(row, 2).value = f'=SUM(Calculations!{col}2:{col}13)'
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
    
    for month_idx in range(12):
        calc_row = 2 + month_idx
        ws.cell(row, 1).value = MONTHS[month_idx]
        ws.cell(row, 2).value = f'=Calculations!P{calc_row}'
        ws.cell(row, 3).value = f'=Calculations!Q{calc_row}'
        ws.cell(row, 4).value = f'=Calculations!R{calc_row}'
        ws.cell(row, 5).value = f'=Calculations!S{calc_row}'
        ws.cell(row, 6).value = f'=Calculations!T{calc_row}'
        ws.cell(row, 7).value = f'=SUM(B{row}:F{row})'
        
        for col in range(1, 8):
            ws.cell(row, col).border = border
            if col > 1:
                ws.cell(row, col).alignment = Alignment(horizontal='right')
        
        row += 1
    
    # Set column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 15


def create_charts_sheet(ws, results_ws, calc_ws):
    """Create the Charts sheet with visualizations."""
    
    # Title
    ws['A1'] = 'Energy Analysis Charts'
    ws['A1'].font = Font(bold=True, size=14)
    
    # Chart 1: Pie Chart - Energy by End Use
    # End-use breakdown: rows 11-15 (5 end uses)
    pie1 = PieChart()
    pie1.title = "Energy Breakdown by End Use"
    pie1.height = 10
    pie1.width = 15
    
    # Data from Results sheet (End Use breakdown) - Purchased energy column
    data = Reference(results_ws, min_col=3, min_row=11, max_row=15)
    cats = Reference(results_ws, min_col=1, min_row=11, max_row=15)
    
    pie1.add_data(data, titles_from_data=False)
    pie1.set_categories(cats)
    pie1.dataLabels = DataLabelList()
    pie1.dataLabels.showVal = True
    
    ws.add_chart(pie1, "A3")
    
    # Chart 2: Pie Chart - Energy by Fuel Type
    # Fuel breakdown: rows 19-25 (7 fuels)
    pie2 = PieChart()
    pie2.title = "Energy Breakdown by Fuel Type"
    pie2.height = 10
    pie2.width = 15
    
    # Data from Results sheet (Fuel breakdown)
    data2 = Reference(results_ws, min_col=2, min_row=19, max_row=25)
    cats2 = Reference(results_ws, min_col=1, min_row=19, max_row=25)
    
    pie2.add_data(data2, titles_from_data=False)
    pie2.set_categories(cats2)
    pie2.dataLabels = DataLabelList()
    pie2.dataLabels.showVal = True
    
    ws.add_chart(pie2, "Q3")
    
    # Chart 3: Stacked Bar Chart - Monthly Energy Use
    # Monthly summary: headers at row 29, data at rows 30-41
    bar1 = BarChart()
    bar1.type = "col"
    bar1.style = 10
    bar1.title = "Monthly Energy Use by End Use"
    bar1.y_axis.title = 'Energy (kWh)'
    bar1.x_axis.title = 'Month'
    bar1.height = 10
    bar1.width = 20
    
    # Data from Results sheet (Monthly summary) - includes header row
    data3 = Reference(results_ws, min_col=2, min_row=29, max_col=6, max_row=41)
    cats3 = Reference(results_ws, min_col=1, min_row=30, max_row=41)
    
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
    data4 = Reference(results_ws, min_col=2, min_row=29, max_col=3, max_row=41)
    cats4 = Reference(results_ws, min_col=1, min_row=30, max_row=41)
    
    line1.add_data(data4, titles_from_data=True)
    line1.set_categories(cats4)
    
    ws.add_chart(line1, "Q20")


if __name__ == '__main__':
    print("Creating Excel workbook...")
    wb = create_workbook()
    
    output_file = 'Building_Energy_Calculator.xlsx'
    wb.save(output_file)
    print(f"Workbook created successfully: {output_file}")
    print(f"\nWorkbook contains {len(wb.sheetnames)} sheets:")
    for sheet in wb.sheetnames:
        print(f"  - {sheet}")
