"""
Domestic Hot Water (DHW) Energy Calculation Module
"""

# Constants
WATER_DENSITY = 1.0  # kg/L
WATER_SPECIFIC_HEAT = 4186  # J/(kg·K)


def calculate_dhw_demand(
    daily_water_usage,  # L/day
    dhw_setpoint,  # °C (typically 60)
    monthly_cold_water_temps,  # List of 12 values in °C
    storage_tank_volume,  # L (informational, not used in this simplified calc)
    tank_standby_loss_rate,  # kWh/day
    distribution_efficiency=0.85  # Efficiency of distribution system (0-1)
):
    """
    Calculate annual domestic hot water energy demand.
    
    Args:
        daily_water_usage: Daily hot water consumption in L/day
        dhw_setpoint: Hot water setpoint temperature in °C
        monthly_cold_water_temps: List of 12 monthly cold water temperatures in °C
        storage_tank_volume: Volume of storage tank in L
        tank_standby_loss_rate: Tank standby losses in kWh/day
        distribution_efficiency: Pipe distribution efficiency (default 0.85)
    
    Returns:
        dict with total DHW demand (kWh), specific DHW demand (kWh/m²),
        and monthly breakdown
    """
    
    # Days per month
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    
    monthly_results = []
    total_dhw_demand = 0.0
    
    for month in range(12):
        days = days_in_month[month]
        cold_water_temp = monthly_cold_water_temps[month]
        
        # Temperature rise needed
        temp_rise = dhw_setpoint - cold_water_temp
        
        # Energy to heat water (before losses)
        # Q = m × c × ΔT
        # mass = volume × density
        monthly_water_usage = daily_water_usage * days  # L
        mass_water = monthly_water_usage * WATER_DENSITY  # kg
        
        # Energy in kWh
        Q_heating = (mass_water * WATER_SPECIFIC_HEAT * temp_rise) / 3600000  # kWh
        
        # Storage tank standby losses
        Q_storage_loss = tank_standby_loss_rate * days  # kWh
        
        # Distribution losses (accounted for by efficiency)
        Q_distribution_loss = Q_heating * (1 - distribution_efficiency) / distribution_efficiency
        
        # Total DHW energy demand for month
        Q_dhw_month = Q_heating + Q_storage_loss + Q_distribution_loss
        
        monthly_results.append({
            'month': month + 1,
            'water_heating': Q_heating,
            'storage_loss': Q_storage_loss,
            'distribution_loss': Q_distribution_loss,
            'total_dhw': Q_dhw_month,
            'cold_water_temp': cold_water_temp,
            'temp_rise': temp_rise
        })
        
        total_dhw_demand += Q_dhw_month
    
    return {
        'total_dhw_demand_kwh': round(total_dhw_demand, 2),
        'monthly_results': monthly_results
    }

