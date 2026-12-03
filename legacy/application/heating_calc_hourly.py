"""
Hourly Heating Demand Calculation Module
Based on ISO 13790 quasi-steady-state heat balance method with hourly timestep
"""

# Constants
RHO_AIR = 1.2  # kg/m³ - Air density
C_P_AIR = 1005  # J/(kg·K) - Specific heat capacity of air


def calculate_utilization_factor(gamma, tau):
    """
    Calculate the utilization factor eta_g based on gain/loss ratio and time constant.
    
    Args:
        gamma: Heat gain to loss ratio
        tau: Building time constant in hours
    
    Returns:
        Utilization factor (0-1)
    """
    if gamma <= 0:
        return 0.0
    elif gamma < 1:
        return 1.0
    else:
        # Calculate parameter a based on time constant
        a = 1.0 + tau / 15.0
        eta_g = (1 - gamma ** a) / (1 - gamma ** (a + 1))
        return max(0.0, min(1.0, eta_g))


def calculate_hourly_heating_demand(
    # Building envelope
    floor_area,
    opaque_area,
    window_area,
    u_value_opaque,
    u_value_window,
    
    # Ventilation
    outdoor_air_flow,
    infiltration,
    heat_recovery,
    
    # Solar
    g_value,
    shading_factor,
    hourly_ghi,  # List of 8760 values in Wh/m²
    hourly_form_factors,  # List of 8760 values
    
    # Climate
    hourly_temperatures,  # List of 8760 values in °C
    indoor_temperature,
    
    # Internal gains (hourly averages)
    people_heat_gain,  # W
    people_hours_per_day,  # hours/day
    lighting_heat_gain,  # W
    lighting_hours_per_day,  # hours/day
    appliance_heat_gain,  # W
    appliance_hours_per_day,  # hours/day
    
    # Building thermal mass
    time_constant
):
    """
    Calculate annual heating demand based on hourly heat balance.
    
    Returns:
        dict with total heating demand (kWh), specific heating demand (kWh/m²),
        hourly results, and monthly summary
    """
    
    # Calculate heat transfer coefficients
    H_T = opaque_area * u_value_opaque + window_area * u_value_window  # W/K
    
    # Calculate thermally effective air flow rate
    Vdot_th = outdoor_air_flow * (1 - heat_recovery) + infiltration  # m³/h per m²
    Vdot_th_total = Vdot_th * floor_area  # m³/h total
    
    # Ventilation heat transfer coefficient
    H_V = (Vdot_th_total / 3600) * RHO_AIR * C_P_AIR  # W/K
    
    hourly_results = []
    total_heating_demand = 0.0
    
    # Calculate hourly internal gains based on usage patterns
    # Simple approach: distribute evenly across usage hours
    hours_per_day = 24
    people_fraction = people_hours_per_day / hours_per_day
    lighting_fraction = lighting_hours_per_day / hours_per_day
    appliance_fraction = appliance_hours_per_day / hours_per_day
    
    for hour in range(8760):
        # Temperature difference
        temp_diff = indoor_temperature - hourly_temperatures[hour]
        
        # Transmission heat losses (for 1 hour)
        Q_T = H_T * temp_diff / 1000  # kWh
        
        # Ventilation heat losses (for 1 hour)
        Q_V = H_V * temp_diff / 1000  # kWh
        
        # Total heat losses
        Q_loss = Q_T + Q_V
        
        # Solar heat gains (hourly_ghi is in Wh/m², convert to kWh)
        Q_s = (hourly_ghi[hour] / 1000 * 
               hourly_form_factors[hour] * 
               window_area * 
               g_value * 
               shading_factor)  # kWh
        
        # Internal heat gains (Wh converted to kWh)
        Q_i = ((people_heat_gain * people_fraction + 
                lighting_heat_gain * lighting_fraction + 
                appliance_heat_gain * appliance_fraction) / 1000)  # kWh
        
        # Total heat gains
        Q_gain = Q_s + Q_i
        
        # Calculate gain/loss ratio
        if Q_loss > 0:
            gamma = Q_gain / Q_loss
        else:
            gamma = 0.0
        
        # Calculate utilization factor
        eta_g = calculate_utilization_factor(gamma, time_constant)
        
        # Net heating demand for hour
        Q_H_hour = max(0.0, Q_loss - eta_g * Q_gain)
        
        hourly_results.append({
            'hour': hour + 1,
            'transmission_loss': Q_T,
            'ventilation_loss': Q_V,
            'total_loss': Q_loss,
            'solar_gain': Q_s,
            'internal_gain': Q_i,
            'total_gain': Q_gain,
            'utilization_factor': eta_g,
            'heating_demand': Q_H_hour,
            'temperature': hourly_temperatures[hour]
        })
        
        total_heating_demand += Q_H_hour
    
    # Calculate monthly summaries
    monthly_results = []
    hours_per_month = [744, 672, 744, 720, 744, 720, 744, 744, 720, 744, 720, 744]
    hour_index = 0
    
    for month in range(12):
        month_hours = hours_per_month[month]
        month_data = hourly_results[hour_index:hour_index + month_hours]
        
        monthly_results.append({
            'month': month + 1,
            'transmission_loss': sum(h['transmission_loss'] for h in month_data),
            'ventilation_loss': sum(h['ventilation_loss'] for h in month_data),
            'total_loss': sum(h['total_loss'] for h in month_data),
            'solar_gain': sum(h['solar_gain'] for h in month_data),
            'internal_gain': sum(h['internal_gain'] for h in month_data),
            'total_gain': sum(h['total_gain'] for h in month_data),
            'utilization_factor': sum(h['utilization_factor'] for h in month_data) / len(month_data),
            'heating_demand': sum(h['heating_demand'] for h in month_data),
            'avg_temperature': sum(h['temperature'] for h in month_data) / len(month_data)
        })
        
        hour_index += month_hours
    
    specific_heating_demand = total_heating_demand / floor_area if floor_area > 0 else 0
    
    return {
        'total_heating_demand_kwh': round(total_heating_demand, 2),
        'specific_heating_demand_kwh_m2': round(specific_heating_demand, 2),
        'hourly_results': hourly_results,
        'monthly_results': monthly_results,
        'H_T': round(H_T, 2),
        'H_V': round(H_V, 2)
    }


