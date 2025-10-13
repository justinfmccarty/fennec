"""
Hourly Domestic Hot Water (DHW) Energy Calculation Module
"""

# Constants
WATER_DENSITY = 1.0  # kg/L
WATER_SPECIFIC_HEAT = 4186  # J/(kg·K)


def calculate_hourly_dhw_demand(
    daily_water_usage,  # L/day
    dhw_setpoint,  # °C (typically 60)
    hourly_cold_water_temps,  # List of 8760 values in °C
    storage_tank_volume,  # L (informational)
    tank_standby_loss_rate,  # kWh/day
    distribution_efficiency=0.85  # Efficiency of distribution system (0-1)
):
    """
    Calculate annual domestic hot water energy demand on hourly basis.
    
    Args:
        daily_water_usage: Daily hot water consumption in L/day
        dhw_setpoint: Hot water setpoint temperature in °C
        hourly_cold_water_temps: List of 8760 hourly cold water temperatures in °C
        storage_tank_volume: Volume of storage tank in L (informational)
        tank_standby_loss_rate: Tank standby losses in kWh/day
        distribution_efficiency: Pipe distribution efficiency (default 0.85)
    
    Returns:
        dict with total DHW demand (kWh), monthly breakdown, and hourly results
    """
    
    # Disaggregate daily water usage to hourly (simple average - no schedule)
    hourly_water_usage = daily_water_usage / 24  # L/hour average
    
    # Disaggregate tank standby loss to hourly
    hourly_standby_loss = tank_standby_loss_rate / 24  # kWh/hour
    
    hourly_results = []
    total_dhw_demand = 0.0
    
    # Monthly aggregation tracking
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    hours_in_month = [d * 24 for d in days_in_month]
    monthly_dhw = [0.0] * 12
    monthly_heating = [0.0] * 12
    monthly_storage = [0.0] * 12
    monthly_distribution = [0.0] * 12
    
    for hour in range(8760):
        # Determine which month we're in
        cumulative_hours = 0
        month = 0
        for m in range(12):
            if hour < cumulative_hours + hours_in_month[m]:
                month = m
                break
            cumulative_hours += hours_in_month[m]
        
        cold_water_temp = hourly_cold_water_temps[hour]
        
        # Temperature rise needed
        temp_rise = dhw_setpoint - cold_water_temp
        
        # Energy to heat water for this hour
        # Q = m × c × ΔT
        mass_water = hourly_water_usage * WATER_DENSITY  # kg
        
        # Energy in kWh
        Q_heating = (mass_water * WATER_SPECIFIC_HEAT * temp_rise) / 3600000  # kWh
        
        # Storage tank standby losses (constant per hour)
        Q_storage_loss = hourly_standby_loss  # kWh
        
        # Distribution losses (proportional to heating)
        Q_distribution_loss = Q_heating * (1 - distribution_efficiency) / distribution_efficiency
        
        # Total DHW energy demand for this hour
        Q_dhw_hour = Q_heating + Q_storage_loss + Q_distribution_loss
        
        hourly_results.append({
            'hour': hour,
            'month': month + 1,
            'water_heating': round(Q_heating, 4),
            'storage_loss': round(Q_storage_loss, 4),
            'distribution_loss': round(Q_distribution_loss, 4),
            'total_dhw': round(Q_dhw_hour, 4),
            'cold_water_temp': cold_water_temp,
            'temp_rise': temp_rise
        })
        
        total_dhw_demand += Q_dhw_hour
        monthly_dhw[month] += Q_dhw_hour
        monthly_heating[month] += Q_heating
        monthly_storage[month] += Q_storage_loss
        monthly_distribution[month] += Q_distribution_loss
    
    # Create monthly summary
    monthly_results_summary = []
    for month in range(12):
        # Calculate average cold water temp for month
        month_hours = [h for h in range(8760) if hourly_results[h]['month'] == month + 1]
        avg_cold_temp = sum(hourly_cold_water_temps[h] for h in month_hours) / len(month_hours)
        
        monthly_results_summary.append({
            'month': month + 1,
            'water_heating': round(monthly_heating[month], 2),
            'storage_loss': round(monthly_storage[month], 2),
            'distribution_loss': round(monthly_distribution[month], 2),
            'total_dhw': round(monthly_dhw[month], 2),
            'cold_water_temp': round(avg_cold_temp, 2),
            'temp_rise': round(dhw_setpoint - avg_cold_temp, 2)
        })
    
    return {
        'total_dhw_demand_kwh': round(total_dhw_demand, 2),
        'monthly_results': monthly_results_summary,
        'hourly_results': hourly_results
    }

