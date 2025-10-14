"""
Flask Application for Building Heating Demand Calculation
"""

from flask import Flask, render_template, request, session, redirect
from flask_session import Session
from heating_calc import calculate_heating_demand
from heating_calc_hourly import calculate_hourly_heating_demand
from cooling_calc import calculate_cooling_demand
from cooling_calc_hourly import calculate_hourly_cooling_demand
from dhw_calc import calculate_dhw_demand
from dhw_calc_hourly import calculate_hourly_dhw_demand
from energy_summary import calculate_energy_summary
from energy_summary_hourly import calculate_energy_summary_hourly
from epw_parser import parse_epw_file, expand_monthly_to_hourly
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)  # For session management
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['SESSION_TYPE'] = 'filesystem'  # Use filesystem for large session data
app.config['SESSION_PERMANENT'] = True  # Make session permanent
app.config['PERMANENT_SESSION_LIFETIME'] = 3600  # 1 hour
app.config['SESSION_FILE_DIR'] = './flask_session'  # Directory for session files

# Initialize server-side session
Session(app)

# Fuel type mapping for each system type
FUEL_TYPE_MAP = {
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
    'wood_pellet_boiler': 'wood_pellets',  # Future
    'biogas_boiler': 'biogas',  # Future
}

# Default values based on typical building parameters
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
    'people_hours': 2920,
    'lighting_power': 50.0,
    'lighting_hours': 2920,
    'equipment_power': 150.0,
    'equipment_hours': 8760,
    # DHW parameters
    'daily_water_usage': 50.0,  # L/day
    'dhw_setpoint': 60.0,
    'storage_tank_volume': 200.0,  # L
    'tank_standby_loss': 1.5,  # kWh/day
    'distribution_efficiency': 0.85,
    # System efficiencies
    'heating_system_type': 'gas_boiler',
    'heating_efficiency': 0.90,
    'cooling_system_type': 'air_conditioner',
    'cooling_efficiency': 3.0,  # COP or EER/3.412
    'dhw_system_type': 'gas_water_heater',
    'dhw_efficiency': 0.85,
    # Cold water temps (monthly, °C)
    'cold_water_temps': [8, 8, 9, 11, 13, 15, 16, 16, 14, 12, 10, 8],
    # Default monthly solar radiation (kWh/m²) - example for central Europe
    'solar_radiation': [20, 40, 80, 120, 150, 160, 155, 130, 95, 50, 25, 15],
    # Default form factors for south-facing pitched roof
    'form_factors': [0.84, 0.78, 0.69, 0.60, 0.63, 0.62, 0.63, 0.67, 0.66, 0.75, 0.75, 0.75],
    # Default monthly temperatures (°C) - example for central Europe
    'temperatures': [-1, 0, 4, 8, 13, 16, 18, 17, 14, 9, 4, 1]
}


@app.route('/')
def index():
    """Redirect to hourly estimator by default."""
    return redirect('/hourly')


@app.route('/hourly')
def hourly_estimator():
    """Render the hourly (EPW-based) estimator page."""
    # Check if EPW is loaded
    epw_loaded = 'epw_data' in session and session['epw_data'] is not None
    
    defaults = DEFAULTS.copy()
    if epw_loaded:
        epw_data = session['epw_data']
        defaults['temperatures'] = epw_data['monthly_avg_temperatures']
        defaults['solar_radiation'] = epw_data['monthly_total_ghi']
        defaults['epw_loaded'] = True
        defaults['epw_location'] = epw_data['location']
        defaults['epw_filename'] = session.get('epw_filename', 'unknown.epw')
    
    return render_template('hourly_estimator.html', defaults=defaults, active_page='hourly')


@app.route('/monthly')
def monthly_estimator():
    """Render the monthly (manual input) estimator page."""
    return render_template('monthly_estimator.html', defaults=DEFAULTS, active_page='monthly')


@app.route('/method')
def method():
    """Render the Method documentation page."""
    return render_template('method.html', active_page='method')


@app.route('/results')
def view_results():
    """Display the most recent calculation results."""
    if 'last_results' not in session or 'last_inputs' not in session:
        return render_template('error.html', 
                             error="No calculation results available. Please run a calculation first.",
                             active_page='results')
    
    return render_template('results_comprehensive.html', 
                         results=session['last_results'],
                         inputs=session['last_inputs'],
                         active_page='results')


@app.route('/plots')
def plots():
    """Render the Plots page (placeholder)."""
    return render_template('plots.html', active_page='plots')


@app.route('/upload_epw', methods=['POST'])
def upload_epw():
    """Handle EPW file upload and extract climate data."""
    try:
        if 'epw_file' not in request.files:
            return render_template('error.html', error="No file uploaded")
        
        file = request.files['epw_file']
        if file.filename == '':
            return render_template('error.html', error="No file selected")
        
        if not file.filename.endswith('.epw'):
            return render_template('error.html', error="Please upload a valid EPW file")
        
        # Parse EPW file
        epw_data = parse_epw_file(file)
        
        # Store in session (mark as modified to ensure it saves)
        session['epw_data'] = epw_data
        session['epw_filename'] = file.filename
        session.modified = True
        
        # Debug: Print to console
        print(f"EPW uploaded: {file.filename}")
        print(f"EPW data stored in session: {epw_data.get('location', 'Unknown')}")
        print(f"Session keys: {list(session.keys())}")
        
        # Return to form with EPW data populated
        defaults = DEFAULTS.copy()
        defaults['temperatures'] = epw_data['monthly_avg_temperatures']
        defaults['solar_radiation'] = epw_data['monthly_total_ghi']
        defaults['epw_loaded'] = True
        defaults['epw_location'] = epw_data['location']
        defaults['epw_filename'] = file.filename
        
        return render_template('hourly_estimator.html', defaults=defaults, active_page='hourly')
        
    except Exception as e:
        return render_template('error.html', error=f"Error parsing EPW file: {str(e)}", active_page='estimator')


@app.route('/calculate_hourly', methods=['POST'])
def calculate_hourly():
    """Process the hourly (EPW-based) calculation."""
    # Debug: Check session
    print(f"Session keys in calculate_hourly: {list(session.keys())}")
    print(f"EPW data in session: {'epw_data' in session}")
    
    # This route REQUIRES EPW data
    if 'epw_data' not in session or session['epw_data'] is None:
        print("ERROR: No EPW data found in session!")
        return render_template('error.html', 
                             error="EPW file required for hourly calculation. Please upload an EPW file first.",
                             active_page='hourly')
    try:
        # Extract building envelope parameters
        floor_area = float(request.form.get('floor_area', DEFAULTS['floor_area']))
        opaque_area = float(request.form.get('opaque_area', DEFAULTS['opaque_area']))
        window_area = float(request.form.get('window_area', DEFAULTS['window_area']))
        u_value_opaque = float(request.form.get('u_value_opaque', DEFAULTS['u_value_opaque']))
        u_value_window = float(request.form.get('u_value_window', DEFAULTS['u_value_window']))
        
        # Extract ventilation parameters
        outdoor_air_flow = float(request.form.get('outdoor_air_flow', DEFAULTS['outdoor_air_flow']))
        infiltration = float(request.form.get('infiltration', DEFAULTS['infiltration']))
        heat_recovery = float(request.form.get('heat_recovery', DEFAULTS['heat_recovery']))
        
        # Extract solar parameters
        g_value = float(request.form.get('g_value', DEFAULTS['g_value']))
        shading_factor = float(request.form.get('shading_factor', DEFAULTS['shading_factor']))
        
        # Extract climate parameters
        heating_setpoint = float(request.form.get('heating_setpoint', DEFAULTS['heating_setpoint']))
        cooling_setpoint = float(request.form.get('cooling_setpoint', DEFAULTS['cooling_setpoint']))
        time_constant = float(request.form.get('time_constant', DEFAULTS['time_constant']))
        
        # Extract internal gains
        people_heat_gain = float(request.form.get('people_heat_gain', DEFAULTS['people_heat_gain']))
        people_hours = float(request.form.get('people_hours', DEFAULTS['people_hours']))
        lighting_power = float(request.form.get('lighting_power', DEFAULTS['lighting_power']))
        lighting_hours = float(request.form.get('lighting_hours', DEFAULTS['lighting_hours']))
        equipment_power = float(request.form.get('equipment_power', DEFAULTS['equipment_power']))
        equipment_hours = float(request.form.get('equipment_hours', DEFAULTS['equipment_hours']))
        
        # Extract DHW parameters
        daily_water_usage = float(request.form.get('daily_water_usage', DEFAULTS['daily_water_usage']))
        dhw_setpoint = float(request.form.get('dhw_setpoint', DEFAULTS['dhw_setpoint']))
        storage_tank_volume = float(request.form.get('storage_tank_volume', DEFAULTS['storage_tank_volume']))
        tank_standby_loss = float(request.form.get('tank_standby_loss', DEFAULTS['tank_standby_loss']))
        distribution_efficiency = float(request.form.get('distribution_efficiency', DEFAULTS['distribution_efficiency']))
        
        # Extract system efficiency parameters
        heating_system_type = request.form.get('heating_system_type', DEFAULTS['heating_system_type'])
        heating_efficiency = float(request.form.get('heating_efficiency', DEFAULTS['heating_efficiency']))
        cooling_system_type = request.form.get('cooling_system_type', DEFAULTS['cooling_system_type'])
        cooling_efficiency = float(request.form.get('cooling_efficiency', DEFAULTS['cooling_efficiency']))
        dhw_system_type = request.form.get('dhw_system_type', DEFAULTS['dhw_system_type'])
        dhw_efficiency = float(request.form.get('dhw_efficiency', DEFAULTS['dhw_efficiency']))
        
        # Extract monthly data
        solar_radiation = []
        form_factors = []
        temperatures = []
        cold_water_temps = []
        
        for i in range(12):
            solar_radiation.append(float(request.form.get(f'solar_{i}', DEFAULTS['solar_radiation'][i])))
            form_factors.append(float(request.form.get(f'form_factor_{i}', DEFAULTS['form_factors'][i])))
            temperatures.append(float(request.form.get(f'temperature_{i}', DEFAULTS['temperatures'][i])))
            cold_water_temps.append(float(request.form.get(f'cold_water_{i}', DEFAULTS['cold_water_temps'][i])))
        
        # ===== HOURLY MODE (EPW REQUIRED) =====
        epw_data = session['epw_data']
        
        # Expand form factors to hourly
        hourly_form_factors = expand_monthly_to_hourly(form_factors)
        
        # Expand cold water temperatures to hourly
        hourly_cold_water_temps = expand_monthly_to_hourly(cold_water_temps)
        
        # Convert people/lighting/equipment hours from monthly to daily average
        people_hours_daily = people_hours / 30.4  # Average month has 30.4 days
        lighting_hours_daily = lighting_hours / 30.4
        equipment_hours_daily = equipment_hours / 30.4
        
        # Calculate heating demand (hourly)
        heating_results = calculate_hourly_heating_demand(
                floor_area=floor_area,
                opaque_area=opaque_area,
                window_area=window_area,
                u_value_opaque=u_value_opaque,
                u_value_window=u_value_window,
                outdoor_air_flow=outdoor_air_flow,
                infiltration=infiltration,
                heat_recovery=heat_recovery,
                g_value=g_value,
                shading_factor=shading_factor,
                hourly_ghi=epw_data['hourly_ghi'],
                hourly_form_factors=hourly_form_factors,
                hourly_temperatures=epw_data['hourly_temperatures'],
                indoor_temperature=heating_setpoint,
                people_heat_gain=people_heat_gain,
                people_hours_per_day=people_hours_daily,
                lighting_heat_gain=lighting_power,
                lighting_hours_per_day=lighting_hours_daily,
                appliance_heat_gain=equipment_power,
                appliance_hours_per_day=equipment_hours_daily,
                time_constant=time_constant
        )
        
        # Calculate cooling demand (hourly)
        cooling_results = calculate_hourly_cooling_demand(
                floor_area=floor_area,
                opaque_area=opaque_area,
                window_area=window_area,
                u_value_opaque=u_value_opaque,
                u_value_window=u_value_window,
                outdoor_air_flow=outdoor_air_flow,
                infiltration=infiltration,
                heat_recovery=heat_recovery,
                g_value=g_value,
                shading_factor=shading_factor,
                hourly_ghi=epw_data['hourly_ghi'],
                hourly_form_factors=hourly_form_factors,
                hourly_temperatures=epw_data['hourly_temperatures'],
                cooling_setpoint=cooling_setpoint,
                people_heat_gain=people_heat_gain,
                people_hours_per_day=people_hours_daily,
                lighting_heat_gain=lighting_power,
                lighting_hours_per_day=lighting_hours_daily,
                appliance_heat_gain=equipment_power,
                appliance_hours_per_day=equipment_hours_daily,
                time_constant=time_constant
        )
        
        # Calculate DHW demand (hourly)
        dhw_results = calculate_hourly_dhw_demand(
                daily_water_usage=daily_water_usage,
                dhw_setpoint=dhw_setpoint,
                hourly_cold_water_temps=hourly_cold_water_temps,
                storage_tank_volume=storage_tank_volume,
                tank_standby_loss_rate=tank_standby_loss,
                distribution_efficiency=distribution_efficiency
        )
            
        # Determine fuel types for each system
        heating_fuel = FUEL_TYPE_MAP.get(heating_system_type, 'electricity')
        cooling_fuel = FUEL_TYPE_MAP.get(cooling_system_type, 'electricity')
        dhw_fuel = FUEL_TYPE_MAP.get(dhw_system_type, 'natural_gas')
        
        # Calculate comprehensive energy summary (hourly version) with system efficiencies
        energy_summary = calculate_energy_summary_hourly(
            heating_results=heating_results,
            cooling_results=cooling_results,
            dhw_results=dhw_results,
            lighting_power=lighting_power,
            lighting_hours_per_day=lighting_hours_daily,
            equipment_power=equipment_power,
            equipment_hours_per_day=equipment_hours_daily,
            floor_area=floor_area,
            heating_efficiency=heating_efficiency,
            cooling_efficiency=cooling_efficiency,
            dhw_efficiency=dhw_efficiency,
            heating_fuel=heating_fuel,
            cooling_fuel=cooling_fuel,
            dhw_fuel=dhw_fuel
        )
        
        # Combine all results
        results = {
            'heating': heating_results,
            'cooling': cooling_results,
            'dhw': dhw_results,
            'summary': energy_summary,
            'hourly_mode': True,
            'epw_location': epw_data.get('location', 'N/A')
        }
        
        # Prepare input data for display (need to be BEFORE session store)
        inputs = {
            'floor_area': floor_area,
            'opaque_area': opaque_area,
            'window_area': window_area,
            'u_value_opaque': u_value_opaque,
            'u_value_window': u_value_window,
            'outdoor_air_flow': outdoor_air_flow,
            'infiltration': infiltration,
            'heat_recovery': heat_recovery,
            'g_value': g_value,
            'shading_factor': shading_factor,
            'heating_setpoint': heating_setpoint,
            'cooling_setpoint': cooling_setpoint,
            'time_constant': time_constant,
            'daily_water_usage': daily_water_usage,
            'dhw_setpoint': dhw_setpoint,
            'heating_system_type': heating_system_type,
            'heating_efficiency': heating_efficiency,
            'cooling_system_type': cooling_system_type,
            'cooling_efficiency': cooling_efficiency,
            'dhw_system_type': dhw_system_type,
            'dhw_efficiency': dhw_efficiency,
        }
        
        # Store in session for persistence
        session['last_results'] = results
        session['last_inputs'] = inputs
        
        # Render back to hourly estimator with results
        defaults = DEFAULTS.copy()
        if 'epw_data' in session:
            epw_data = session['epw_data']
            defaults['temperatures'] = epw_data['monthly_avg_temperatures']
            defaults['solar_radiation'] = epw_data['monthly_total_ghi']
            defaults['epw_loaded'] = True
            defaults['epw_location'] = epw_data['location']
            defaults['epw_filename'] = session.get('epw_filename', 'unknown.epw')
        
        return render_template('hourly_estimator.html', 
                             defaults=defaults, 
                             results=results, 
                             inputs=inputs,
                             active_page='hourly')
        
    except Exception as e:
        return render_template('error.html', error=str(e), active_page='hourly')


@app.route('/calculate_monthly', methods=['POST'])
def calculate_monthly():
    """Process the monthly (manual input) calculation."""
    try:
        # Extract building envelope parameters
        floor_area = float(request.form.get('floor_area', DEFAULTS['floor_area']))
        opaque_area = float(request.form.get('opaque_area', DEFAULTS['opaque_area']))
        window_area = float(request.form.get('window_area', DEFAULTS['window_area']))
        u_value_opaque = float(request.form.get('u_value_opaque', DEFAULTS['u_value_opaque']))
        u_value_window = float(request.form.get('u_value_window', DEFAULTS['u_value_window']))
        
        # Extract ventilation parameters
        outdoor_air_flow = float(request.form.get('outdoor_air_flow', DEFAULTS['outdoor_air_flow']))
        infiltration = float(request.form.get('infiltration', DEFAULTS['infiltration']))
        heat_recovery = float(request.form.get('heat_recovery', DEFAULTS['heat_recovery']))
        
        # Extract solar parameters
        g_value = float(request.form.get('g_value', DEFAULTS['g_value']))
        shading_factor = float(request.form.get('shading_factor', DEFAULTS['shading_factor']))
        
        # Extract climate parameters
        heating_setpoint = float(request.form.get('heating_setpoint', DEFAULTS['heating_setpoint']))
        cooling_setpoint = float(request.form.get('cooling_setpoint', DEFAULTS['cooling_setpoint']))
        time_constant = float(request.form.get('time_constant', DEFAULTS['time_constant']))
        
        # Extract internal gains
        people_heat_gain = float(request.form.get('people_heat_gain', DEFAULTS['people_heat_gain']))
        people_hours = float(request.form.get('people_hours', DEFAULTS['people_hours']))
        lighting_power = float(request.form.get('lighting_power', DEFAULTS['lighting_power']))
        lighting_hours = float(request.form.get('lighting_hours', DEFAULTS['lighting_hours']))
        equipment_power = float(request.form.get('equipment_power', DEFAULTS['equipment_power']))
        equipment_hours = float(request.form.get('equipment_hours', DEFAULTS['equipment_hours']))
        
        # Extract DHW parameters
        daily_water_usage = float(request.form.get('daily_water_usage', DEFAULTS['daily_water_usage']))
        dhw_setpoint = float(request.form.get('dhw_setpoint', DEFAULTS['dhw_setpoint']))
        storage_tank_volume = float(request.form.get('storage_tank_volume', DEFAULTS['storage_tank_volume']))
        tank_standby_loss = float(request.form.get('tank_standby_loss', DEFAULTS['tank_standby_loss']))
        distribution_efficiency = float(request.form.get('distribution_efficiency', DEFAULTS['distribution_efficiency']))
        
        # Extract monthly data
        solar_radiation = []
        form_factors = []
        temperatures = []
        cold_water_temps = []
        
        for i in range(12):
            solar_radiation.append(float(request.form.get(f'solar_{i}', DEFAULTS['solar_radiation'][i])))
            form_factors.append(float(request.form.get(f'form_factor_{i}', DEFAULTS['form_factors'][i])))
            temperatures.append(float(request.form.get(f'temperature_{i}', DEFAULTS['temperatures'][i])))
            cold_water_temps.append(float(request.form.get(f'cold_water_{i}', DEFAULTS['cold_water_temps'][i])))
        
        # ===== MONTHLY MODE (Manual Input) ====
        # Calculate heating demand
        heating_results = calculate_heating_demand(
            floor_area=floor_area,
            opaque_area=opaque_area,
            window_area=window_area,
            u_value_opaque=u_value_opaque,
            u_value_window=u_value_window,
            outdoor_air_flow=outdoor_air_flow,
            infiltration=infiltration,
            heat_recovery=heat_recovery,
            g_value=g_value,
            shading_factor=shading_factor,
            monthly_solar_radiation=solar_radiation,
            form_factors=form_factors,
            monthly_temperatures=temperatures,
            indoor_temperature=heating_setpoint,
            people_heat_gain=people_heat_gain,
            people_hours=people_hours,
            lighting_heat_gain=lighting_power,
            lighting_hours=lighting_hours,
            appliance_heat_gain=equipment_power,
            appliance_hours=equipment_hours,
            time_constant=time_constant
        )
        
        # Calculate cooling demand
        cooling_results = calculate_cooling_demand(
            floor_area=floor_area,
            opaque_area=opaque_area,
            window_area=window_area,
            u_value_opaque=u_value_opaque,
            u_value_window=u_value_window,
            outdoor_air_flow=outdoor_air_flow,
            infiltration=infiltration,
            heat_recovery=heat_recovery,
            g_value=g_value,
            shading_factor=shading_factor,
            monthly_solar_radiation=solar_radiation,
            form_factors=form_factors,
            monthly_temperatures=temperatures,
            cooling_setpoint=cooling_setpoint,
            people_heat_gain=people_heat_gain,
            people_hours=people_hours,
            lighting_heat_gain=lighting_power,
            lighting_hours=lighting_hours,
            appliance_heat_gain=equipment_power,
            appliance_hours=equipment_hours,
            time_constant=time_constant
        )
        
        # Calculate DHW demand
        dhw_results = calculate_dhw_demand(
            daily_water_usage=daily_water_usage,
            dhw_setpoint=dhw_setpoint,
            monthly_cold_water_temps=cold_water_temps,
            storage_tank_volume=storage_tank_volume,
            tank_standby_loss_rate=tank_standby_loss,
            distribution_efficiency=distribution_efficiency
        )
        
        # Calculate comprehensive energy summary
        energy_summary = calculate_energy_summary(
            heating_results=heating_results,
            cooling_results=cooling_results,
            dhw_results=dhw_results,
            lighting_power=lighting_power,
            lighting_hours_monthly=lighting_hours,
            equipment_power=equipment_power,
            equipment_hours_monthly=equipment_hours,
            floor_area=floor_area
        )
        
        # Combine all results
        results = {
            'heating': heating_results,
            'cooling': cooling_results,
            'dhw': dhw_results,
            'summary': energy_summary,
            'hourly_mode': False,
            'epw_location': None
        }
        
        # Prepare input data for display
        inputs = {
            'floor_area': floor_area,
            'opaque_area': opaque_area,
            'window_area': window_area,
            'u_value_opaque': u_value_opaque,
            'u_value_window': u_value_window,
            'outdoor_air_flow': outdoor_air_flow,
            'infiltration': infiltration,
            'heat_recovery': heat_recovery,
            'g_value': g_value,
            'shading_factor': shading_factor,
            'heating_setpoint': heating_setpoint,
            'cooling_setpoint': cooling_setpoint,
            'time_constant': time_constant,
            'daily_water_usage': daily_water_usage,
            'dhw_setpoint': dhw_setpoint,
        }
        
        # Store in session for /results page
        session['last_results'] = results
        session['last_inputs'] = inputs
        
        return render_template('results_comprehensive.html', results=results, inputs=inputs, active_page='results')
        
    except Exception as e:
        return render_template('error.html', error=str(e), active_page='monthly')


@app.route('/download/results_csv')
def download_results_csv():
    """Generate and download complete results as CSV."""
    if 'last_results' not in session:
        return "No results available", 404
    
    results = session['last_results']
    
    # Build CSV content
    import io
    output = io.StringIO()
    
    # Write header - comprehensive fuel×end-use matrix for carbon calculations
    headers = [
        'hour_of_year', 'month', 'day_of_month', 'hour_of_day', 'outdoor_temp_c',
        # Delivered energy (thermal demand)
        'heating_delivered_kwh', 'heating_transmission_loss_kwh', 'heating_ventilation_loss_kwh',
        'heating_solar_gain_kwh', 'heating_internal_gain_kwh', 'heating_utilization_factor',
        'cooling_delivered_kwh', 'cooling_transmission_gain_kwh', 'cooling_ventilation_gain_kwh',
        'cooling_solar_gain_kwh', 'cooling_internal_gain_kwh',
        'dhw_delivered_kwh', 'dhw_water_heating_kwh', 'dhw_storage_loss_kwh', 
        'dhw_distribution_loss_kwh', 'dhw_cold_water_temp_c', 'dhw_temp_rise_c',
        'total_delivered_kwh',
    ]
    
    # Add purchased energy columns: End Use × Fuel Type matrix
    # This allows detailed carbon accounting by both end use and fuel source
    fuel_types = ['natural_gas', 'oil', 'electricity', 'wood_pellets', 'biogas', 'coal', 'pv_electricity']
    
    for fuel in fuel_types:
        headers.extend([
            f'heating_purchased_{fuel}_kwh',
            f'cooling_purchased_{fuel}_kwh',
            f'dhw_purchased_{fuel}_kwh',
            f'lighting_purchased_{fuel}_kwh',
            f'equipment_purchased_{fuel}_kwh',
            f'total_purchased_{fuel}_kwh'
        ])
    
    # Grand total
    headers.append('total_purchased_all_kwh')
    
    output.write(','.join(headers) + '\n')
    
    # Write data rows
    heating_data = results['heating']['hourly_results']
    cooling_data = results['cooling']['hourly_results']
    dhw_data = results['dhw']['hourly_results']
    
    # Get system efficiencies and fuel types from results
    heating_eff = results['summary'].get('heating_efficiency', 0.90)
    cooling_eff = results['summary'].get('cooling_efficiency', 3.0)
    dhw_eff = results['summary'].get('dhw_efficiency', 0.85)
    
    heating_fuel = results['summary'].get('heating_fuel', 'natural_gas')
    cooling_fuel = results['summary'].get('cooling_fuel', 'electricity')
    dhw_fuel = results['summary'].get('dhw_fuel', 'natural_gas')
    
    for i in range(len(heating_data)):
        h = heating_data[i]
        c = cooling_data[i]
        d = dhw_data[i]
        
        # Get hour number (0-indexed in data)
        hour = h.get('hour', i)
        
        # Calculate month from hour (approximation)
        hours_per_month = [744, 672, 744, 720, 744, 720, 744, 744, 720, 744, 720, 744]
        cumulative_hours = 0
        month = 1
        for m, hours in enumerate(hours_per_month, 1):
            if hour < cumulative_hours + hours:
                month = m
                break
            cumulative_hours += hours
        
        # Calculate day and hour of day
        day_of_month = (hour % 744) // 24 + 1
        hour_of_day = hour % 24 + 1
        
        heating_del = h.get('heating_demand', 0)
        cooling_del = c.get('cooling_demand', 0)
        dhw_del = d.get('total_dhw', 0)
        
        heating_purch = heating_del / heating_eff
        cooling_purch = cooling_del / cooling_eff
        dhw_purch = dhw_del / dhw_eff
        
        total_delivered = heating_del + cooling_del + dhw_del
        
        # Lighting and equipment are always electricity (no efficiency loss assumed)
        # These are the same in delivered and purchased
        lighting_purch = 0.0  # Will be added in fuel matrix
        equipment_purch = 0.0  # Will be added in fuel matrix
        
        # Create fuel×end-use matrix for this hour
        fuel_types = ['natural_gas', 'oil', 'electricity', 'wood_pellets', 'biogas', 'coal', 'pv_electricity']
        fuel_matrix = {fuel: {'heating': 0.0, 'cooling': 0.0, 'dhw': 0.0, 'lighting': 0.0, 'equipment': 0.0, 'total': 0.0} for fuel in fuel_types}
        
        # Allocate heating purchased energy to its fuel type
        fuel_matrix[heating_fuel]['heating'] = heating_purch
        fuel_matrix[heating_fuel]['total'] += heating_purch
        
        # Allocate cooling purchased energy to its fuel type
        fuel_matrix[cooling_fuel]['cooling'] = cooling_purch
        fuel_matrix[cooling_fuel]['total'] += cooling_purch
        
        # Allocate DHW purchased energy to its fuel type
        fuel_matrix[dhw_fuel]['dhw'] = dhw_purch
        fuel_matrix[dhw_fuel]['total'] += dhw_purch
        
        # Lighting and equipment are always electricity (no fuel mapping needed)
        # Note: these are zero for hourly calculations since they're handled in monthly aggregation
        # But we include columns for consistency
        
        # Calculate grand total
        total_purchased_all = sum(fuel_data['total'] for fuel_data in fuel_matrix.values())
        
        # Build row starting with time and delivered energy
        row = [
            hour + 1,  # 1-indexed hour of year
            month,
            day_of_month,
            hour_of_day,
            h.get('outdoor_temp', h.get('temperature', 0)),
            # Delivered energy
            heating_del,
            h.get('transmission_loss', 0),
            h.get('ventilation_loss', 0),
            h.get('solar_gain', 0),
            h.get('internal_gain', 0),
            h.get('utilization_factor', 0),
            cooling_del,
            c.get('transmission_gain', 0),
            c.get('ventilation_gain', 0),
            c.get('solar_gain', 0),
            c.get('internal_gain', 0),
            dhw_del,
            d.get('water_heating', 0),
            d.get('storage_loss', 0),
            d.get('distribution_loss', 0),
            d.get('cold_water_temp', 0),
            d.get('temp_rise', 0),
            total_delivered,
        ]
        
        # Add fuel×end-use matrix columns
        for fuel in fuel_types:
            row.extend([
                fuel_matrix[fuel]['heating'],
                fuel_matrix[fuel]['cooling'],
                fuel_matrix[fuel]['dhw'],
                fuel_matrix[fuel]['lighting'],
                fuel_matrix[fuel]['equipment'],
                fuel_matrix[fuel]['total']
            ])
        
        # Add grand total
        row.append(total_purchased_all)
        
        # Format numbers to 4 decimal places (skip first 4 columns which are integers)
        formatted_row = []
        for idx, val in enumerate(row):
            if idx < 4:  # hour, month, day, hour_of_day
                formatted_row.append(str(int(val)))
            elif isinstance(val, (int, float)):
                formatted_row.append(f"{val:.4f}")
            else:
                formatted_row.append(str(val))
        
        output.write(','.join(formatted_row) + '\n')
    
    # Create response
    from flask import Response
    csv_content = output.getvalue()
    return Response(
        csv_content,
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=building_energy_results_8760h.csv'}
    )


@app.route('/download/inputs_txt')
def download_inputs_txt():
    """Generate and download input parameters as TXT."""
    if 'last_results' not in session or 'last_inputs' not in session:
        return "No results available", 404
    
    results = session['last_results']
    inputs = session['last_inputs']
    
    # Build TXT content
    txt = []
    txt.append('═' * 67)
    txt.append(' BUILDING ENERGY CALCULATION - INPUT PARAMETERS')
    txt.append('═' * 67)
    txt.append('')
    
    txt.append('CALCULATION INFO:')
    txt.append('-' * 67)
    txt.append('Calculation Mode: Hourly (8,760 timesteps)')
    txt.append(f"Climate Data: {results.get('epw_location', 'N/A')}")
    from datetime import datetime
    txt.append(f"Date Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    txt.append('')
    
    txt.append('BUILDING ENVELOPE:')
    txt.append('-' * 67)
    txt.append(f"Conditioned Floor Area: {inputs['floor_area']} m²")
    txt.append(f"Opaque Envelope Area: {inputs['opaque_area']} m²")
    txt.append(f"Window Area: {inputs['window_area']} m²")
    txt.append(f"U-Value Opaque: {inputs['u_value_opaque']} W/m²K")
    txt.append(f"U-Value Windows: {inputs['u_value_window']} W/m²K")
    txt.append('')
    
    txt.append('VENTILATION:')
    txt.append('-' * 67)
    txt.append(f"Outdoor Air Flow: {inputs['outdoor_air_flow']} m³/h/m²")
    txt.append(f"Infiltration: {inputs['infiltration']} m³/h/m²")
    txt.append(f"Heat Recovery Efficiency: {inputs['heat_recovery']}")
    txt.append('')
    
    txt.append('SOLAR GAINS:')
    txt.append('-' * 67)
    txt.append(f"G-Value (SHGC): {inputs['g_value']}")
    txt.append(f"Shading Factor: {inputs['shading_factor']}")
    txt.append('')
    
    txt.append('CLIMATE & SETPOINTS:')
    txt.append('-' * 67)
    txt.append(f"Heating Setpoint: {inputs['heating_setpoint']} °C")
    txt.append(f"Cooling Setpoint: {inputs['cooling_setpoint']} °C")
    txt.append(f"Building Time Constant: {inputs['time_constant']} hours")
    txt.append('')
    
    txt.append('DOMESTIC HOT WATER:')
    txt.append('-' * 67)
    txt.append(f"Daily Water Usage: {inputs['daily_water_usage']} L/day")
    txt.append(f"DHW Setpoint: {inputs['dhw_setpoint']} °C")
    txt.append('')
    
    txt.append('SYSTEM EFFICIENCIES:')
    txt.append('-' * 67)
    txt.append(f"Heating System: {inputs.get('heating_system_type', 'N/A')}")
    txt.append(f"Heating Efficiency/COP: {inputs.get('heating_efficiency', 'N/A')}")
    txt.append(f"Cooling System: {inputs.get('cooling_system_type', 'N/A')}")
    txt.append(f"Cooling COP: {inputs.get('cooling_efficiency', 'N/A')}")
    txt.append(f"DHW System: {inputs.get('dhw_system_type', 'N/A')}")
    txt.append(f"DHW Efficiency/COP: {inputs.get('dhw_efficiency', 'N/A')}")
    txt.append('')
    
    txt.append('═' * 67)
    txt.append(' ANNUAL RESULTS SUMMARY')
    txt.append('═' * 67)
    txt.append('')
    
    summary = results['summary']
    txt.append('PURCHASED ENERGY (what you pay for):')
    txt.append(f"Total Energy Use: {summary['total_energy_kwh']} kWh/year")
    txt.append(f"Specific Energy Use: {summary['specific_energy_kwh_m2']} kWh/m²/year")
    txt.append('')
    
    txt.append('DELIVERED ENERGY (thermal demand at space):')
    txt.append(f"Total Delivered: {summary.get('total_delivered_kwh', 'N/A')} kWh/year")
    txt.append('')
    
    txt.append('ENERGY BREAKDOWN (PURCHASED):')
    txt.append('-' * 67)
    txt.append(f"Heating: {summary['heating_energy_kwh']} kWh ({summary['breakdown_pct']['heating']:.1f}%)")
    txt.append(f"  Delivered: {summary.get('heating_delivered_kwh', 'N/A')} kWh")
    txt.append(f"  Efficiency: {summary.get('heating_efficiency', 'N/A')}")
    txt.append(f"  Fuel: {summary.get('heating_fuel', 'N/A')}")
    txt.append(f"Cooling: {summary['cooling_energy_kwh']} kWh ({summary['breakdown_pct']['cooling']:.1f}%)")
    txt.append(f"  Delivered: {summary.get('cooling_delivered_kwh', 'N/A')} kWh")
    txt.append(f"  COP: {summary.get('cooling_efficiency', 'N/A')}")
    txt.append(f"  Fuel: {summary.get('cooling_fuel', 'N/A')}")
    txt.append(f"Hot Water: {summary['dhw_energy_kwh']} kWh ({summary['breakdown_pct']['dhw']:.1f}%)")
    txt.append(f"  Delivered: {summary.get('dhw_delivered_kwh', 'N/A')} kWh")
    txt.append(f"  Efficiency: {summary.get('dhw_efficiency', 'N/A')}")
    txt.append(f"  Fuel: {summary.get('dhw_fuel', 'N/A')}")
    txt.append(f"Lighting: {summary['lighting_energy_kwh']} kWh ({summary['breakdown_pct']['lighting']:.1f}%)")
    txt.append(f"  Fuel: electricity")
    txt.append(f"Equipment: {summary['equipment_energy_kwh']} kWh ({summary['breakdown_pct']['equipment']:.1f}%)")
    txt.append(f"  Fuel: electricity")
    txt.append('')
    
    txt.append('ENERGY BY FUEL TYPE & END USE:')
    txt.append('-' * 67)
    fuel_breakdown = summary.get('fuel_breakdown', {})
    fuel_names = {
        'natural_gas': 'Natural Gas',
        'oil': 'Oil',
        'electricity': 'Grid Electricity',
        'wood_pellets': 'Wood Pellets',
        'biogas': 'Biogas',
        'coal': 'Coal',
        'pv_electricity': 'PV Electricity'
    }
    
    heating_fuel = summary.get('heating_fuel', 'natural_gas')
    cooling_fuel = summary.get('cooling_fuel', 'electricity')
    dhw_fuel = summary.get('dhw_fuel', 'natural_gas')
    
    for fuel_key, fuel_name in fuel_names.items():
        fuel_value = fuel_breakdown.get(fuel_key, 0)
        if fuel_value > 0.01:
            pct = (fuel_value / summary['total_energy_kwh'] * 100) if summary['total_energy_kwh'] > 0 else 0
            txt.append(f"{fuel_name}: {fuel_value:.2f} kWh ({pct:.1f}%)")
            
            # Break down by end use
            if heating_fuel == fuel_key:
                txt.append(f"  - Heating: {summary['heating_energy_kwh']:.2f} kWh")
            if cooling_fuel == fuel_key:
                txt.append(f"  - Cooling: {summary['cooling_energy_kwh']:.2f} kWh")
            if dhw_fuel == fuel_key:
                txt.append(f"  - Hot Water: {summary['dhw_energy_kwh']:.2f} kWh")
            if fuel_key == 'electricity':
                txt.append(f"  - Lighting: {summary['lighting_energy_kwh']:.2f} kWh")
                txt.append(f"  - Equipment: {summary['equipment_energy_kwh']:.2f} kWh")
            txt.append('')
    txt.append('')
    
    txt.append('═' * 67)
    txt.append('End of Report')
    txt.append('═' * 67)
    
    # Create response
    from flask import Response
    txt_content = '\n'.join(txt)
    return Response(
        txt_content,
        mimetype='text/plain',
        headers={'Content-Disposition': 'attachment; filename=building_energy_inputs.txt'}
    )


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5002)

