"""
Heating Demand Calculation Module
Based on ISO 13790 quasi-steady-state heat balance method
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


def calculate_heating_demand(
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
    indoor_temperature,
    
    # Internal gains
    people_heat_gain,  # W
    people_hours,  # hours/month
    lighting_heat_gain,  # W
    lighting_hours,  # hours/month
    appliance_heat_gain,  # W
    appliance_hours,  # hours/month
    
    # Building thermal mass
    time_constant
):
    """
    Calculate annual heating demand based on monthly heat balance.
    
    Returns:
        dict with total heating demand (kWh), specific heating demand (kWh/m²),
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
    total_heating_demand = 0.0
    
    for month in range(12):
        # Hours in month
        hours_in_month = days_in_month[month] * 24
        
        # Temperature difference
        temp_diff = indoor_temperature - monthly_temperatures[month]
        
        # Transmission heat losses
        Q_T = H_T * temp_diff * hours_in_month / 1000  # kWh
        
        # Ventilation heat losses
        Q_V = H_V * temp_diff * hours_in_month / 1000  # kWh
        
        # Total heat losses
        Q_loss = Q_T + Q_V
        
        # Solar heat gains
        Q_s = (monthly_solar_radiation[month] * 
               form_factors[month] * 
               window_area * 
               g_value * 
               shading_factor)  # kWh
        
        # Internal heat gains (convert from Wh to kWh)
        Q_i = ((people_heat_gain * people_hours + 
                lighting_heat_gain * lighting_hours + 
                appliance_heat_gain * appliance_hours) / 1000)  # kWh
        
        # Total heat gains
        Q_gain = Q_s + Q_i
        
        # Calculate gain/loss ratio
        if Q_loss > 0:
            gamma = Q_gain / Q_loss
        else:
            gamma = 0.0
        
        # Calculate utilization factor
        eta_g = calculate_utilization_factor(gamma, time_constant)
        
        # Net heating demand for month
        Q_H_month = max(0.0, Q_loss - eta_g * Q_gain)
        
        monthly_results.append({
            'month': month + 1,
            'transmission_loss': Q_T,
            'ventilation_loss': Q_V,
            'total_loss': Q_loss,
            'solar_gain': Q_s,
            'internal_gain': Q_i,
            'total_gain': Q_gain,
            'utilization_factor': eta_g,
            'heating_demand': Q_H_month
        })
        
        total_heating_demand += Q_H_month
    
    specific_heating_demand = total_heating_demand / floor_area if floor_area > 0 else 0
    
    return {
        'total_heating_demand_kwh': round(total_heating_demand, 2),
        'specific_heating_demand_kwh_m2': round(specific_heating_demand, 2),
        'monthly_results': monthly_results,
        'H_T': round(H_T, 2),
        'H_V': round(H_V, 2)
    }

