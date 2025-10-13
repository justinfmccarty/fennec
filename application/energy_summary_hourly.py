"""
Comprehensive Building Energy Summary Module - Hourly Version
Combines heating, cooling, DHW, lighting, and plug loads from hourly calculations
"""


def calculate_energy_summary_hourly(
    heating_results,
    cooling_results,
    dhw_results,
    lighting_power,  # W
    lighting_hours_per_day,  # hours/day average
    equipment_power,  # W
    equipment_hours_per_day,  # hours/day average
    floor_area
):
    """
    Create comprehensive energy summary from hourly calculation results.
    
    Returns:
        dict with detailed breakdown of all energy uses
    """
    
    # Extract totals from hourly calculations
    heating_energy = heating_results.get('total_heating_demand_kwh', 0)
    cooling_energy = cooling_results.get('total_cooling_demand_kwh', 0)
    dhw_energy = dhw_results.get('total_dhw_demand_kwh', 0)
    
    # Calculate lighting and equipment energy (hourly disaggregation)
    # Average hourly power × 8760 hours
    avg_lighting_power = lighting_power * (lighting_hours_per_day / 24)  # W average
    avg_equipment_power = equipment_power * (equipment_hours_per_day / 24)  # W average
    
    total_lighting_energy = (avg_lighting_power * 8760) / 1000  # kWh
    total_equipment_energy = (avg_equipment_power * 8760) / 1000  # kWh
    
    # Categorize by type
    thermal_energy = heating_energy + cooling_energy + dhw_energy
    electric_energy = total_lighting_energy + total_equipment_energy
    
    # Total building energy
    total_energy = thermal_energy + electric_energy
    
    # Specific energy (per floor area)
    specific_energy = total_energy / floor_area if floor_area > 0 else 0
    
    # Monthly breakdown from hourly results
    monthly_summary = []
    
    # Get monthly results from each calculation
    heating_monthly = heating_results.get('monthly_results', [])
    cooling_monthly = cooling_results.get('monthly_results', [])
    dhw_monthly = dhw_results.get('monthly_results', [])
    
    days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    
    for month in range(12):
        # Extract monthly values
        heating_month = heating_monthly[month]['heating_demand'] if month < len(heating_monthly) else 0
        cooling_month = cooling_monthly[month]['cooling_demand'] if month < len(cooling_monthly) else 0
        dhw_month = dhw_monthly[month]['total_dhw'] if month < len(dhw_monthly) else 0
        
        # Lighting and equipment - disaggregate to monthly
        hours_this_month = days_in_month[month] * 24
        lighting_month = (avg_lighting_power * hours_this_month) / 1000
        equipment_month = (avg_equipment_power * hours_this_month) / 1000
        
        monthly_total = heating_month + cooling_month + dhw_month + lighting_month + equipment_month
        
        monthly_summary.append({
            'month': month + 1,
            'heating': round(heating_month, 2),
            'cooling': round(cooling_month, 2),
            'dhw': round(dhw_month, 2),
            'lighting': round(lighting_month, 2),
            'equipment': round(equipment_month, 2),
            'total': round(monthly_total, 2)
        })
    
    # Energy breakdown by percentage
    breakdown_pct = {
        'heating': (heating_energy / total_energy * 100) if total_energy > 0 else 0,
        'cooling': (cooling_energy / total_energy * 100) if total_energy > 0 else 0,
        'dhw': (dhw_energy / total_energy * 100) if total_energy > 0 else 0,
        'lighting': (total_lighting_energy / total_energy * 100) if total_energy > 0 else 0,
        'equipment': (total_equipment_energy / total_energy * 100) if total_energy > 0 else 0
    }
    
    return {
        # Totals by category
        'heating_energy_kwh': round(heating_energy, 2),
        'cooling_energy_kwh': round(cooling_energy, 2),
        'dhw_energy_kwh': round(dhw_energy, 2),
        'lighting_energy_kwh': round(total_lighting_energy, 2),
        'equipment_energy_kwh': round(total_equipment_energy, 2),
        
        # Totals by type
        'total_thermal_kwh': round(thermal_energy, 2),
        'total_electric_kwh': round(electric_energy, 2),
        'total_energy_kwh': round(total_energy, 2),
        'specific_energy_kwh_m2': round(specific_energy, 2),
        
        # Percentage breakdown
        'breakdown_pct': breakdown_pct,
        
        # Monthly summary
        'monthly_summary': monthly_summary
    }

