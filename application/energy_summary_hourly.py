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
    floor_area,
    heating_efficiency=0.90,  # System efficiency or COP
    cooling_efficiency=3.0,  # COP
    dhw_efficiency=0.85,  # System efficiency or COP
    heating_fuel='natural_gas',  # Fuel type for heating
    cooling_fuel='electricity',  # Fuel type for cooling
    dhw_fuel='natural_gas'  # Fuel type for DHW
):
    """
    Create comprehensive energy summary from hourly calculation results.
    
    Returns:
        dict with detailed breakdown of all energy uses
    """
    
    # Extract totals from hourly calculations (DELIVERED ENERGY)
    heating_delivered_kwh = heating_results.get('total_heating_demand_kwh', 0)
    cooling_delivered_kwh = cooling_results.get('total_cooling_demand_kwh', 0)
    dhw_delivered_kwh = dhw_results.get('total_dhw_demand_kwh', 0)
    
    # Calculate PURCHASED ENERGY (accounting for system efficiency)
    heating_purchased_kwh = heating_delivered_kwh / heating_efficiency
    cooling_purchased_kwh = cooling_delivered_kwh / cooling_efficiency
    dhw_purchased_kwh = dhw_delivered_kwh / dhw_efficiency
    
    # Calculate lighting and equipment energy (hourly disaggregation)
    # Average hourly power × 8760 hours
    avg_lighting_power = lighting_power * (lighting_hours_per_day / 24)  # W average
    avg_equipment_power = equipment_power * (equipment_hours_per_day / 24)  # W average
    
    total_lighting_energy = (avg_lighting_power * 8760) / 1000  # kWh
    total_equipment_energy = (avg_equipment_power * 8760) / 1000  # kWh
    
    # Categorize by type (PURCHASED)
    thermal_purchased = heating_purchased_kwh + cooling_purchased_kwh + dhw_purchased_kwh
    electric_energy = total_lighting_energy + total_equipment_energy
    
    # Total building energy (PURCHASED)
    total_purchased = thermal_purchased + electric_energy
    
    # Total DELIVERED energy (for comparison)
    total_delivered = heating_delivered_kwh + cooling_delivered_kwh + dhw_delivered_kwh + electric_energy
    
    # Specific energy (per floor area, based on PURCHASED)
    specific_energy = total_purchased / floor_area if floor_area > 0 else 0
    
    # Calculate energy by fuel type
    fuel_breakdown = {
        'natural_gas': 0.0,
        'oil': 0.0,
        'electricity': 0.0,
        'wood_pellets': 0.0,
        'biogas': 0.0,
        'coal': 0.0,
        'pv_electricity': 0.0  # Future feature
    }
    
    # Add heating energy to appropriate fuel
    fuel_breakdown[heating_fuel] += heating_purchased_kwh
    
    # Add cooling energy to appropriate fuel
    fuel_breakdown[cooling_fuel] += cooling_purchased_kwh
    
    # Add DHW energy to appropriate fuel
    fuel_breakdown[dhw_fuel] += dhw_purchased_kwh
    
    # Lighting and equipment are always electricity
    fuel_breakdown['electricity'] += total_lighting_energy + total_equipment_energy
    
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
    
    # Energy breakdown by percentage (based on PURCHASED energy)
    breakdown_pct = {
        'heating': (heating_purchased_kwh / total_purchased * 100) if total_purchased > 0 else 0,
        'cooling': (cooling_purchased_kwh / total_purchased * 100) if total_purchased > 0 else 0,
        'dhw': (dhw_purchased_kwh / total_purchased * 100) if total_purchased > 0 else 0,
        'lighting': (total_lighting_energy / total_purchased * 100) if total_purchased > 0 else 0,
        'equipment': (total_equipment_energy / total_purchased * 100) if total_purchased > 0 else 0
    }
    
    return {
        # PURCHASED ENERGY (primary - what you pay for)
        'total_energy_kwh': round(total_purchased, 2),
        'specific_energy_kwh_m2': round(specific_energy, 2),
        'heating_energy_kwh': round(heating_purchased_kwh, 2),
        'cooling_energy_kwh': round(cooling_purchased_kwh, 2),
        'dhw_energy_kwh': round(dhw_purchased_kwh, 2),
        'lighting_energy_kwh': round(total_lighting_energy, 2),
        'equipment_energy_kwh': round(total_equipment_energy, 2),
        'total_thermal_kwh': round(thermal_purchased, 2),
        'total_electric_kwh': round(electric_energy, 2),
        'breakdown_pct': breakdown_pct,
        'monthly_summary': monthly_summary,
        
        # DELIVERED ENERGY (secondary - actual thermal/cooling demand)
        'total_delivered_kwh': round(total_delivered, 2),
        'heating_delivered_kwh': round(heating_delivered_kwh, 2),
        'cooling_delivered_kwh': round(cooling_delivered_kwh, 2),
        'dhw_delivered_kwh': round(dhw_delivered_kwh, 2),
        
        # System efficiencies (for reference)
        'heating_efficiency': heating_efficiency,
        'cooling_efficiency': cooling_efficiency,
        'dhw_efficiency': dhw_efficiency,
        
        # Fuel type breakdown
        'fuel_breakdown': fuel_breakdown,
        'heating_fuel': heating_fuel,
        'cooling_fuel': cooling_fuel,
        'dhw_fuel': dhw_fuel
    }

