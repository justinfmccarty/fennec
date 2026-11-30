"""
Comprehensive Building Energy Summary Module
Combines heating, cooling, DHW, lighting, and plug loads
"""


def calculate_energy_summary(
    heating_results,
    cooling_results,
    dhw_results,
    lighting_power,  # W
    lighting_hours_monthly,  # hours/month
    equipment_power,  # W
    equipment_hours_monthly,  # hours/month
    floor_area
):
    """
    Create comprehensive energy summary combining all energy uses.
    
    Returns:
        dict with detailed breakdown of all energy uses
    """
    
    # Calculate lighting energy (electric)
    total_lighting_energy = (lighting_power * lighting_hours_monthly * 12) / 1000  # kWh
    
    # Calculate equipment/plug load energy (electric)
    total_equipment_energy = (equipment_power * equipment_hours_monthly * 12) / 1000  # kWh
    
    # Extract totals from other calculations
    heating_energy = heating_results.get('total_heating_demand_kwh', 0)
    cooling_energy = cooling_results.get('total_cooling_demand_kwh', 0)
    dhw_energy = dhw_results.get('total_dhw_demand_kwh', 0)
    
    # Categorize by type
    thermal_energy = heating_energy + cooling_energy + dhw_energy
    electric_energy = total_lighting_energy + total_equipment_energy
    
    # Total building energy
    total_energy = thermal_energy + electric_energy
    
    # Specific energy (per floor area)
    specific_energy = total_energy / floor_area if floor_area > 0 else 0
    
    # Monthly breakdown
    monthly_summary = []
    for month in range(12):
        heating_month = heating_results['monthly_results'][month]['heating_demand'] if month < len(heating_results.get('monthly_results', [])) else 0
        cooling_month = cooling_results['monthly_results'][month]['cooling_demand'] if month < len(cooling_results.get('monthly_results', [])) else 0
        dhw_month = dhw_results['monthly_results'][month]['total_dhw'] if month < len(dhw_results.get('monthly_results', [])) else 0
        
        # Lighting and equipment are assumed constant monthly
        lighting_month = (lighting_power * lighting_hours_monthly) / 1000
        equipment_month = (equipment_power * equipment_hours_monthly) / 1000
        
        monthly_total = heating_month + cooling_month + dhw_month + lighting_month + equipment_month
        
        monthly_summary.append({
            'month': month + 1,
            'heating': heating_month,
            'cooling': cooling_month,
            'dhw': dhw_month,
            'lighting': lighting_month,
            'equipment': equipment_month,
            'total': monthly_total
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


