"""
Cooling Demand Calculation Module
Based on ISO 13790 quasi-steady-state heat balance method adapted for cooling
"""

# Constants
RHO_AIR = 1.2  # kg/m³ - Air density
C_P_AIR = 1005  # J/(kg·K) - Specific heat capacity of air


def calculate_cooling_demand(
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
    monthly_solar_radiation,  # List of 12 values in kWh/m²
    form_factors,  # List of 12 values
    
    # Climate
    monthly_temperatures,  # List of 12 values in °C
    cooling_setpoint,  # °C
    
    # Internal gains
    people_heat_gain,  # W
    people_hours,  # hours/month
    lighting_heat_gain,  # W
    lighting_hours,  # hours/month
    appliance_heat_gain,  # W
    appliance_hours,  # hours/month
    
    # Building thermal mass
    time_constant  # Not used in cooling calc (no gain utilization factor)
):
    """
    Calculate annual cooling demand based on monthly heat balance.
    For cooling, solar and internal gains ADD to the cooling load.
    
    Returns:
        dict with total cooling demand (kWh), specific cooling demand (kWh/m²),
        and monthly breakdown
    """
    
    # Days per month (non-leap year)
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    
    # Calculate heat transfer coefficients
    H_T = opaque_area * u_value_opaque + window_area * u_value_window  # W/K
    
    # Calculate thermally effective air flow rate
    Vdot_th = outdoor_air_flow * (1 - heat_recovery) + infiltration  # m³/h per m²
    Vdot_th_total = Vdot_th * floor_area  # m³/h total
    
    # Ventilation heat transfer coefficient
    H_V = (Vdot_th_total / 3600) * RHO_AIR * C_P_AIR  # W/K
    
    monthly_results = []
    total_cooling_demand = 0.0
    
    for month in range(12):
        # Hours in month
        hours_in_month = days_in_month[month] * 24
        
        # Temperature difference (reversed for cooling)
        temp_diff = monthly_temperatures[month] - cooling_setpoint
        
        # Only calculate cooling when outdoor temp > setpoint
        if temp_diff > 0:
            # Transmission heat gains (into building)
            Q_T = H_T * temp_diff * hours_in_month / 1000  # kWh
            
            # Ventilation heat gains (into building)
            Q_V = H_V * temp_diff * hours_in_month / 1000  # kWh
            
            # Solar heat gains
            Q_s = (monthly_solar_radiation[month] * 
                   form_factors[month] * 
                   window_area * 
                   g_value * 
                   shading_factor)  # kWh
            
            # Internal heat gains
            Q_i = ((people_heat_gain * people_hours + 
                    lighting_heat_gain * lighting_hours + 
                    appliance_heat_gain * appliance_hours) / 1000)  # kWh
            
            # Total cooling load (all gains must be removed)
            Q_C_month = Q_T + Q_V + Q_s + Q_i
        else:
            Q_T = 0
            Q_V = 0
            Q_s = 0
            Q_i = 0
            Q_C_month = 0
        
        monthly_results.append({
            'month': month + 1,
            'transmission_gain': Q_T,
            'ventilation_gain': Q_V,
            'solar_gain': Q_s,
            'internal_gain': Q_i,
            'cooling_demand': Q_C_month,
            'outdoor_temp': monthly_temperatures[month]
        })
        
        total_cooling_demand += Q_C_month
    
    specific_cooling_demand = total_cooling_demand / floor_area if floor_area > 0 else 0
    
    return {
        'total_cooling_demand_kwh': round(total_cooling_demand, 2),
        'specific_cooling_demand_kwh_m2': round(specific_cooling_demand, 2),
        'monthly_results': monthly_results,
        'H_T': round(H_T, 2),
        'H_V': round(H_V, 2)
    }

