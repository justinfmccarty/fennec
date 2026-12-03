"""
Hourly Cooling Demand Calculation Module
Based on quasi-steady-state heat balance method adapted for hourly timesteps
"""

# Constants
RHO_AIR = 1.2  # kg/m³ - Air density
C_P_AIR = 1005  # J/(kg·K) - Specific heat capacity of air


def calculate_hourly_cooling_demand(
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
    hourly_ghi,  # List of 8760 values in W/m²
    hourly_form_factors,  # List of 8760 values
    
    # Climate
    hourly_temperatures,  # List of 8760 values in °C
    cooling_setpoint,  # °C
    
    # Internal gains (per day, will be converted to hourly)
    people_heat_gain,  # W
    people_hours_per_day,
    lighting_heat_gain,  # W
    lighting_hours_per_day,
    appliance_heat_gain,  # W
    appliance_hours_per_day,
    
    # Building thermal mass
    time_constant  # Not used in cooling (no utilization factor)
):
    """
    Calculate annual cooling demand based on hourly heat balance.
    For cooling, all gains ADD to the cooling load.
    
    Returns:
        dict with total cooling demand (kWh), specific cooling demand (kWh/m²),
        monthly summary, and hourly results
    """
    
    # Calculate heat transfer coefficients
    H_T = opaque_area * u_value_opaque + window_area * u_value_window  # W/K
    
    # Calculate thermally effective air flow rate
    Vdot_th = outdoor_air_flow * (1 - heat_recovery) + infiltration  # m³/h per m²
    Vdot_th_total = Vdot_th * floor_area  # m³/h total
    
    # Ventilation heat transfer coefficient
    H_V = (Vdot_th_total / 3600) * RHO_AIR * C_P_AIR  # W/K
    
    # Convert daily hours to hourly gains (simple disaggregation - no schedule)
    # Assume gains are spread evenly across operating hours
    people_gain_per_hour = people_heat_gain * (people_hours_per_day / 24)  # W average
    lighting_gain_per_hour = lighting_heat_gain * (lighting_hours_per_day / 24)  # W average
    appliance_gain_per_hour = appliance_heat_gain * (appliance_hours_per_day / 24)  # W average
    
    hourly_results = []
    total_cooling_demand = 0.0
    
    # Monthly aggregation tracking
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    hours_in_month = [d * 24 for d in days_in_month]
    monthly_cooling = [0.0] * 12
    
    for hour in range(8760):
        # Determine which month we're in
        cumulative_hours = 0
        month = 0
        for m in range(12):
            if hour < cumulative_hours + hours_in_month[m]:
                month = m
                break
            cumulative_hours += hours_in_month[m]
        
        # Temperature difference (reversed for cooling)
        temp_diff = hourly_temperatures[hour] - cooling_setpoint
        
        # Only calculate cooling when outdoor temp > setpoint
        if temp_diff > 0:
            # Transmission heat gains (into building)
            Q_T = H_T * temp_diff  # W
            
            # Ventilation heat gains (into building)
            Q_V = H_V * temp_diff  # W
            
            # Solar heat gains
            # Convert GHI from W/m² to hourly energy
            Q_s = (hourly_ghi[hour] * 
                   hourly_form_factors[hour] * 
                   window_area * 
                   g_value * 
                   shading_factor)  # W
            
            # Internal heat gains
            Q_i = people_gain_per_hour + lighting_gain_per_hour + appliance_gain_per_hour  # W
            
            # Total cooling power needed (all gains must be removed)
            Q_C_hour_W = Q_T + Q_V + Q_s + Q_i  # W
            
            # Convert to kWh for this hour
            Q_C_hour = Q_C_hour_W / 1000  # kWh
        else:
            Q_T = 0
            Q_V = 0
            Q_s = 0
            Q_i = 0
            Q_C_hour = 0
        
        hourly_results.append({
            'hour': hour,
            'month': month + 1,
            'transmission_gain': Q_T / 1000,  # kWh
            'ventilation_gain': Q_V / 1000,
            'solar_gain': Q_s / 1000,
            'internal_gain': Q_i / 1000,
            'cooling_demand': Q_C_hour,
            'outdoor_temp': hourly_temperatures[hour]
        })
        
        total_cooling_demand += Q_C_hour
        monthly_cooling[month] += Q_C_hour
    
    # Create monthly summary
    monthly_results_summary = []
    for month in range(12):
        monthly_results_summary.append({
            'month': month + 1,
            'cooling_demand': round(monthly_cooling[month], 2),
            'outdoor_temp': sum(hourly_temperatures[h] for h in range(8760) 
                              if hourly_results[h]['month'] == month + 1) / hours_in_month[month]
        })
    
    specific_cooling_demand = total_cooling_demand / floor_area if floor_area > 0 else 0
    
    return {
        'total_cooling_demand_kwh': round(total_cooling_demand, 2),
        'specific_cooling_demand_kwh_m2': round(specific_cooling_demand, 2),
        'monthly_results': monthly_results_summary,
        'hourly_results': hourly_results,
        'H_T': round(H_T, 2),
        'H_V': round(H_V, 2)
    }

