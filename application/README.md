# Building Energy Use Estimate

A comprehensive web-based building energy calculator that estimates five major energy uses: space heating, space cooling, domestic hot water (DHW), lighting, and plug loads. Built with Flask and based on ISO 13790 quasi-steady-state heat balance method.

## Features

### Five Energy Use Categories

1. **Space Heating** - ISO 13790 quasi-steady-state heat balance method
2. **Space Cooling** - Adapted heat balance method for cooling loads
3. **Domestic Hot Water (DHW)** - Water heating energy based on usage and temperature rise
4. **Lighting** - Electricity consumption for lighting systems
5. **Plug Loads** - Electricity consumption for equipment and appliances

### Key Capabilities

- **Comprehensive Energy Analysis**: Calculate all five major building energy uses in one tool
- **Monthly Timestep Calculations**: Detailed month-by-month breakdown of all energy uses
- **Thermal vs. Electric Breakdown**: Separate tracking of thermal energy (heating/cooling/DHW) and electric energy (lighting/equipment)
- **Interactive Input Form**: User-friendly interface with tooltips for all parameters
- **Detailed Results**: Annual totals, specific energy use (kWh/m²), percentage breakdowns, and monthly summaries
- **Multi-Page Navigation**: Separate pages for Method documentation, Estimator, Results, and Plots
- **Print-Friendly Results**: Formatted results page suitable for printing and reporting

## Installation

### Prerequisites

- Python 3.7 or higher
- pip (Python package installer)

### Quick Start

1. Clone the repository:
   ```bash
   cd fennec/application
   ```

2. Run the startup script:
   ```bash
   chmod +x run.sh
   ./run.sh
   ```

3. Open your browser to:
   ```
   http://localhost:5002
   ```

The `run.sh` script will automatically:
- Create a Python virtual environment
- Install all required dependencies
- Start the Flask development server

### Manual Installation

If you prefer to install manually:

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py
```

## Usage

### 1. Navigate to Estimator

Click "Estimator" in the navigation or go to the home page.

### 2. Input Building Parameters

The calculator requires inputs in six categories:

#### Building Envelope
- Conditioned floor area (m²)
- Opaque envelope area (walls + roof, m²)
- Window area (m²)
- U-values for opaque surfaces and windows (W/m²K)

#### Ventilation
- Outdoor air flow rate (m³/h per m²)
- Infiltration rate (m³/h per m²)
- Heat recovery efficiency (0-1)

#### Solar Gains
- G-value of glazing (solar heat gain coefficient, 0-1)
- Shading factor (0-1)

#### Climate & Setpoints
- Heating setpoint temperature (°C)
- Cooling setpoint temperature (°C)
- Building time constant (hours, indicates thermal mass)

#### Internal Gains & Energy Uses
- People: heat gain (W) and occupancy hours (h/month)
- Lighting: power (W) and operating hours (h/month) - generates both electricity use and heat gain
- Equipment: power (W) and operating hours (h/month) - generates both electricity use and heat gain

#### Domestic Hot Water
- Daily water usage (L/day)
- DHW setpoint temperature (°C, typically 60°C)
- Storage tank volume (L)
- Tank standby loss (kWh/day)
- Distribution efficiency (0-1)

#### Monthly Climate Data
- Outdoor air temperature (°C) for each month
- Solar radiation (kWh/m²) for each month
- Form factor (orientation/tilt correction, 0-1) for each month
- Cold water temperature (°C) for each month

### 3. Calculate Energy Use

Click "Calculate Building Energy Use" to run the comprehensive analysis.

### 4. View Results

The results page displays:

**Annual Summary:**
- Total building energy (kWh/year)
- Specific energy use (kWh/m²/year)
- Energy breakdown by category (heating, cooling, DHW, lighting, equipment)
- Percentage contribution of each category
- Thermal vs. electric energy totals

**Monthly Breakdown:**
- All five energy uses for each month
- Monthly totals

**Detailed Results:**
- Individual results for heating, cooling, and DHW
- Heat transfer coefficients (H_T and H_V)
- Input summary for reference

### 5. Method Documentation

Click "Method" in the navigation to view:
- Detailed explanation of calculation methods
- Energy balance equations for all five uses
- Input and output parameter definitions
- References to ISO 13790 and related standards

## Project Structure

```
application/
├── app.py                     # Main Flask application
├── heating_calc.py            # Monthly heating calculation
├── heating_calc_hourly.py     # Hourly heating calculation (EPW mode)
├── cooling_calc.py            # Monthly cooling calculation
├── dhw_calc.py                # Domestic hot water calculation
├── energy_summary.py          # Comprehensive energy summary
├── epw_parser.py              # EPW weather file parser
├── requirements.txt           # Python dependencies
├── run.sh                     # Startup script
├── Procfile                   # Heroku/Railway deployment
├── templates/                 # HTML templates
│   ├── base.html             # Base template with header navigation
│   ├── method.html           # Method documentation
│   ├── index.html            # Estimator input form
│   ├── results_comprehensive.html  # Comprehensive results display
│   ├── plots.html            # Plots placeholder
│   └── error.html            # Error page
└── static/                    # Static assets
    └── css/
        ├── normalize.css
        └── skeleton.css
```

## Calculation Methods

### Heating Energy (ISO 13790)

Uses quasi-steady-state heat balance method:

```
Q_H = Q_T + Q_V - η_g × (Q_i + Q_s)
```

Where:
- `Q_H` = Net heating demand
- `Q_T` = Transmission heat losses
- `Q_V` = Ventilation heat losses
- `Q_i` = Internal heat gains (from people, lighting, equipment)
- `Q_s` = Solar heat gains
- `η_g` = Gain utilization factor (accounts for building thermal mass)

Internal and solar gains *reduce* heating demand.

### Cooling Energy

Adapted heat balance method:

```
Q_C = Q_T + Q_V + Q_i + Q_s
```

All gains (solar and internal) *add to* cooling demand and must be removed by the cooling system.

### Domestic Hot Water

```
Q_DHW = Q_heating + Q_storage + Q_distribution
```

Where:
- `Q_heating` = Energy to heat water from cold to setpoint (m × c × ΔT)
- `Q_storage` = Tank standby losses
- `Q_distribution` = Pipe distribution losses

### Lighting & Equipment Energy

Simple power × time calculations:

```
E_lighting = P_lighting × t_operating
E_equipment = P_equipment × t_operating
```

Note: These electrical loads also generate internal heat gains that affect heating and cooling.

## Typical Energy Use Benchmarks

For a residential building (kWh/m²/year):

- **Heating**: 50-150 (varies greatly by climate)
- **Cooling**: 0-30 (depends on climate and building design)
- **DHW**: 10-25
- **Lighting**: 5-15 (lower with LEDs)
- **Plug Loads**: 15-40

**Total Specific Energy**: 100-250 kWh/m²/year (typical range)

## Technologies Used

- **Backend**: Python 3, Flask
- **Frontend**: HTML5, CSS3 (Skeleton CSS framework)
- **Calculations**: NumPy-free pure Python implementation
- **Standards**: ISO 13790, SIA 380/1 (Swiss building energy standard)

## Development

### Running in Debug Mode

```bash
python app.py
```

The server runs on `http://0.0.0.0:5002` by default with debug mode enabled for development.

### Testing Calculations

```bash
python -c "from app import app; print('✓ App loads successfully')"
```

### Kill Process
From in application folder:
```bash
kill $(cat server.pid) 
```

OR
```bash
lsof -i tcp:5002
kill <PID>
```



## Deployment

### Heroku/Railway

The application includes a `Procfile` for easy deployment to Heroku or Railway:

```
web: gunicorn app:app
```

### Environment Variables

No environment variables required for basic operation. The app uses an auto-generated secret key for sessions.

## Future Enhancements

- **EPW Integration**: Full hourly mode for all energy uses (currently only heating supports hourly EPW mode)
- **Interactive Plots**: Visualizations of monthly energy use, load duration curves, and breakdowns
- **Parametric Analysis**: Sensitivity studies and optimization
- **Equipment Efficiency**: Model actual heating/cooling systems (boilers, heat pumps, chillers)
- **Economic Analysis**: Energy costs and simple payback calculations
- **Building Templates**: Pre-configured templates for common building types

## License

Open source - feel free to use and modify for educational and commercial purposes.

## References

- ISO 13790: Energy performance of buildings - Calculation of energy use for space heating and cooling
- SIA 380/1: Thermal energy in buildings
- EnergyPlus EPW weather file format

## Support

For questions or issues, please check the Method documentation page within the application for detailed explanations of calculations and parameters.

---

**Version**: 2.0.0 (Comprehensive Energy Calculator)  
**Last Updated**: October 2025
