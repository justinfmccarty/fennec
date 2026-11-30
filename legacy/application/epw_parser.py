"""
EPW (EnergyPlus Weather) File Parser
Extracts climate data from EPW files for building energy calculations
"""


def parse_epw_file(file_stream):
    """
    Parse an EPW file and extract hourly climate data.
    
    Args:
        file_stream: File-like object containing EPW data
    
    Returns:
        dict with:
            - hourly_temperatures: List of 8760 hourly dry bulb temperatures (°C)
            - hourly_ghi: List of 8760 hourly global horizontal irradiance (Wh/m²)
            - monthly_avg_temperatures: List of 12 monthly average temperatures
            - monthly_total_ghi: List of 12 monthly total GHI (kWh/m²)
            - location: Location string
    """
    
    # Read file content
    content = file_stream.read()
    if isinstance(content, bytes):
        content = content.decode('utf-8')
    
    lines = content.split('\n')
    
    # Parse header (first 8 lines)
    location = "Unknown"
    if len(lines) > 0:
        location_parts = lines[0].split(',')
        if len(location_parts) > 1:
            location = f"{location_parts[1].strip()}, {location_parts[3].strip()}"
    
    # Find start of data (after header, usually line 8)
    data_start = 8
    
    hourly_temperatures = []
    hourly_ghi = []
    
    # Parse hourly data
    for i in range(data_start, len(lines)):
        line = lines[i].strip()
        if not line:
            continue
            
        parts = line.split(',')
        
        # EPW format: Year,Month,Day,Hour,Minute,Data Source and Uncertainty Flags,
        # Dry Bulb Temperature,Dew Point Temperature,Relative Humidity,
        # Atmospheric Station Pressure,Extraterrestrial Horizontal Radiation,
        # Extraterrestrial Direct Normal Radiation,Horizontal Infrared Radiation Intensity,
        # Global Horizontal Radiation,Direct Normal Radiation,Diffuse Horizontal Radiation,...
        
        if len(parts) >= 14:
            try:
                # Dry bulb temperature (index 6)
                temp = float(parts[6])
                hourly_temperatures.append(temp)
                
                # Global Horizontal Radiation (index 13) in Wh/m²
                ghi = float(parts[13])
                hourly_ghi.append(ghi)
                
            except (ValueError, IndexError):
                continue
    
    # If we don't have exactly 8760 hours, pad or truncate
    if len(hourly_temperatures) < 8760:
        # Pad with last value or zeros
        last_temp = hourly_temperatures[-1] if hourly_temperatures else 0
        last_ghi = hourly_ghi[-1] if hourly_ghi else 0
        while len(hourly_temperatures) < 8760:
            hourly_temperatures.append(last_temp)
            hourly_ghi.append(last_ghi)
    elif len(hourly_temperatures) > 8760:
        hourly_temperatures = hourly_temperatures[:8760]
        hourly_ghi = hourly_ghi[:8760]
    
    # Calculate monthly summaries
    hours_per_month = [744, 672, 744, 720, 744, 720, 744, 744, 720, 744, 720, 744]  # Standard year
    
    monthly_avg_temperatures = []
    monthly_total_ghi = []
    
    hour_index = 0
    for month_hours in hours_per_month:
        month_temps = hourly_temperatures[hour_index:hour_index + month_hours]
        month_ghi = hourly_ghi[hour_index:hour_index + month_hours]
        
        # Average temperature
        avg_temp = sum(month_temps) / len(month_temps) if month_temps else 0
        monthly_avg_temperatures.append(round(avg_temp, 1))
        
        # Total GHI in kWh/m²
        total_ghi = sum(month_ghi) / 1000  # Convert Wh to kWh
        monthly_total_ghi.append(round(total_ghi, 1))
        
        hour_index += month_hours
    
    return {
        'hourly_temperatures': hourly_temperatures,
        'hourly_ghi': hourly_ghi,
        'monthly_avg_temperatures': monthly_avg_temperatures,
        'monthly_total_ghi': monthly_total_ghi,
        'location': location,
        'hours_count': len(hourly_temperatures)
    }


def expand_monthly_to_hourly(monthly_values):
    """
    Expand monthly values to hourly by repeating each month's value for all hours in that month.
    
    Args:
        monthly_values: List of 12 monthly values
    
    Returns:
        List of 8760 hourly values
    """
    hours_per_month = [744, 672, 744, 720, 744, 720, 744, 744, 720, 744, 720, 744]
    hourly_values = []
    
    for month_idx, hours in enumerate(hours_per_month):
        monthly_value = monthly_values[month_idx] if month_idx < len(monthly_values) else 0
        hourly_values.extend([monthly_value] * hours)
    
    return hourly_values


