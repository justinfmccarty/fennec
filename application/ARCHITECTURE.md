# System Architecture - Building Energy Use Estimate

## Data Flow Diagram

```mermaid
flowchart TD
    Start([User Opens Estimator]) --> InputForm[Input Form - index.html]
    
    InputForm --> |User fills 6 sections| InputData{Input Data}
    
    InputData --> EnvData[Building Envelope<br/>- Floor area<br/>- Opaque area<br/>- Window area<br/>- U-values]
    InputData --> VentData[Ventilation<br/>- Outdoor air flow<br/>- Infiltration<br/>- Heat recovery]
    InputData --> SolarData[Solar<br/>- G-value<br/>- Shading factor]
    InputData --> ClimateData[Climate & Setpoints<br/>- Heating setpoint<br/>- Cooling setpoint<br/>- Time constant]
    InputData --> GainsData[Internal Gains<br/>- People heat & hours<br/>- Lighting power & hours<br/>- Equipment power & hours]
    InputData --> DHWData[DHW Parameters<br/>- Daily water usage<br/>- DHW setpoint<br/>- Tank parameters]
    InputData --> MonthlyData[Monthly Climate<br/>- 12 × Temperature<br/>- 12 × Solar radiation<br/>- 12 × Form factors<br/>- 12 × Cold water temp]
    
    EnvData --> CalcRoute[/POST /calculate Route/]
    VentData --> CalcRoute
    SolarData --> CalcRoute
    ClimateData --> CalcRoute
    GainsData --> CalcRoute
    DHWData --> CalcRoute
    MonthlyData --> CalcRoute
    
    CalcRoute --> |Extract parameters| HeatingCalc[Heating Calculation<br/>heating_calc.py]
    CalcRoute --> |Extract parameters| CoolingCalc[Cooling Calculation<br/>cooling_calc.py]
    CalcRoute --> |Extract parameters| DHWCalc[DHW Calculation<br/>dhw_calc.py]
    
    HeatingCalc --> |For each month| HeatingLoop{Month Loop<br/>12 iterations}
    HeatingLoop --> |Calculate| HeatingComponents[Q_T + Q_V<br/>Transmission & Ventilation<br/>Losses]
    HeatingLoop --> |Calculate| HeatingGains[Q_s + Q_i<br/>Solar & Internal<br/>Gains]
    HeatingComponents --> UtilFactor[Calculate η_g<br/>Gain Utilization Factor<br/>based on γ and τ]
    HeatingGains --> UtilFactor
    UtilFactor --> HeatingDemand[Q_H = Q_T + Q_V<br/>- η_g × Q_s + Q_i]
    HeatingDemand --> |Monthly results| HeatingResults{Heating Results}
    
    CoolingCalc --> |For each month| CoolingLoop{Month Loop<br/>12 iterations}
    CoolingLoop --> |If T_out > T_cool| CoolingComponents[Q_T + Q_V + Q_s + Q_i<br/>All gains ADD to<br/>cooling load]
    CoolingComponents --> |Monthly results| CoolingResults{Cooling Results}
    
    DHWCalc --> |For each month| DHWLoop{Month Loop<br/>12 iterations}
    DHWLoop --> |Calculate| WaterHeating[Q_heating<br/>m × c × ΔT]
    DHWLoop --> |Add| StorageLoss[Q_storage<br/>Tank standby losses]
    DHWLoop --> |Add| DistLoss[Q_distribution<br/>Pipe losses]
    WaterHeating --> DHWDemand[Q_DHW = Q_heating<br/>+ Q_storage + Q_distribution]
    StorageLoss --> DHWDemand
    DistLoss --> DHWDemand
    DHWDemand --> |Monthly results| DHWResults{DHW Results}
    
    HeatingResults --> |total_heating_demand_kwh<br/>specific_heating_demand_kwh_m2<br/>monthly_results<br/>H_T, H_V| EnergySummary[Energy Summary<br/>energy_summary.py]
    
    CoolingResults --> |total_cooling_demand_kwh<br/>specific_cooling_demand_kwh_m2<br/>monthly_results<br/>H_T, H_V| EnergySummary
    
    DHWResults --> |total_dhw_demand_kwh<br/>monthly_results| EnergySummary
    
    GainsData --> |lighting_power<br/>lighting_hours| LightingCalc[Lighting Energy<br/>P × t]
    GainsData --> |equipment_power<br/>equipment_hours| EquipmentCalc[Equipment Energy<br/>P × t]
    
    LightingCalc --> |lighting_energy_kwh| EnergySummary
    EquipmentCalc --> |equipment_energy_kwh| EnergySummary
    
    EnergySummary --> |Aggregate| TotalEnergy[Total Energy<br/>Sum all 5 categories]
    EnergySummary --> |Calculate| Breakdown[Percentage Breakdown<br/>Each category / Total]
    EnergySummary --> |Separate| ThermalElectric[Thermal vs Electric<br/>Heating+Cooling+DHW vs<br/>Lighting+Equipment]
    EnergySummary --> |Compile| MonthlyBreakdown[Monthly Summary<br/>All 5 × 12 months]
    
    TotalEnergy --> FinalResults{Comprehensive Results}
    Breakdown --> FinalResults
    ThermalElectric --> FinalResults
    MonthlyBreakdown --> FinalResults
    
    FinalResults --> |Store in session| SessionData[(Flask Session<br/>last_results<br/>last_inputs)]
    
    SessionData --> ResultsPage[Results Page<br/>results_comprehensive.html]
    
    ResultsPage --> Display1[Annual Summary<br/>Total & Specific Energy]
    ResultsPage --> Display2[Energy Breakdown Table<br/>5 categories + %]
    ResultsPage --> Display3[Monthly Breakdown<br/>12 × 6 columns]
    ResultsPage --> Display4[Detailed Results<br/>Individual calculations]
    ResultsPage --> Display5[Input Summary<br/>Reference]
    
    Display1 --> UserView([User Views Results])
    Display2 --> UserView
    Display3 --> UserView
    Display4 --> UserView
    Display5 --> UserView
    
    UserView --> |Navigate| MethodPage[Method Page]
    UserView --> |Navigate| NewCalc[New Calculation]
    UserView --> |Print| PrintResults[Print Results]
    
    style Start fill:#e1f5e1
    style UserView fill:#e1f5e1
    style HeatingCalc fill:#ffe1e1
    style CoolingCalc fill:#e1e1ff
    style DHWCalc fill:#ffe1ff
    style EnergySummary fill:#fff4e1
    style FinalResults fill:#e1ffe1
    style SessionData fill:#f0f0f0
```

## Module Interaction Diagram

```mermaid
graph LR
    subgraph "Web Layer"
        A[app.py<br/>Flask Routes]
        B[base.html<br/>Navigation]
        C[index.html<br/>Input Form]
        D[results_comprehensive.html<br/>Results Display]
        E[method.html<br/>Documentation]
    end
    
    subgraph "Calculation Layer"
        F[heating_calc.py<br/>ISO 13790]
        G[cooling_calc.py<br/>Cooling Loads]
        H[dhw_calc.py<br/>Water Heating]
        I[energy_summary.py<br/>Aggregation]
    end
    
    subgraph "Data Layer"
        J[(Session Storage<br/>Results & Inputs)]
        K[DEFAULTS<br/>Default Values]
    end
    
    A -->|render| C
    A -->|render| D
    A -->|render| E
    C -->|POST| A
    A -->|call| F
    A -->|call| G
    A -->|call| H
    F -->|results| I
    G -->|results| I
    H -->|results| I
    I -->|summary| A
    A -->|store| J
    J -->|load| D
    K -->|populate| C
    B -->|extends| C
    B -->|extends| D
    B -->|extends| E
    
    style A fill:#4CAF50,color:#fff
    style F fill:#f44336,color:#fff
    style G fill:#2196F3,color:#fff
    style H fill:#9C27B0,color:#fff
    style I fill:#FF9800,color:#fff
```

## Key Data Transformations

### 1. User Input → Calculation Parameters

```mermaid
flowchart LR
    A[Form Fields<br/>~60 inputs] -->|request.form.get| B[Python Variables<br/>float conversion]
    B -->|pack into args| C[Function Parameters]
    C -->|pass to| D[Calculation Functions]
    
    style A fill:#e3f2fd
    style D fill:#fff3e0
```

### 2. Heating Calculation Flow

```mermaid
flowchart TD
    A[Monthly Loop<br/>i = 0 to 11] --> B{T_out < T_heat?}
    B -->|Yes| C[Calculate Q_T<br/>H_T × ΔT × hours]
    B -->|No| Z[Q_H = 0]
    C --> D[Calculate Q_V<br/>H_V × ΔT × hours]
    D --> E[Calculate Q_s<br/>GHI × FF × A × g × shade]
    E --> F[Calculate Q_i<br/>People + Light + Equip]
    F --> G[Calculate γ<br/>γ = Q_g / Q_loss]
    G --> H{γ > 1?}
    H -->|Yes| I[η_g = f1γ, τ<br/>Limited by thermal mass]
    H -->|No| J[η_g = f2γ, τ<br/>All gains utilized]
    I --> K[Q_H = Q_T + Q_V<br/>- η_g × Q_g]
    J --> K
    Z --> L[Append to results]
    K --> L
    L --> M{i < 11?}
    M -->|Yes| A
    M -->|No| N[Sum all months<br/>Return total]
```

### 3. Energy Summary Assembly

```mermaid
flowchart TD
    A[Heating Results] -->|total_kwh| E[Sum Builder]
    B[Cooling Results] -->|total_kwh| E
    C[DHW Results] -->|total_kwh| E
    D1[Lighting Calc] -->|P × t / 1000| E
    D2[Equipment Calc] -->|P × t / 1000| E
    
    E --> F[Total Energy<br/>Sum of 5]
    F --> G[Specific Energy<br/>Total / floor_area]
    F --> H[Percentage Calc<br/>Each / Total × 100]
    F --> I[Category Split<br/>Thermal vs Electric]
    
    A -->|monthly_results| J[Monthly Assembler]
    B -->|monthly_results| J
    C -->|monthly_results| J
    D1 --> J
    D2 --> J
    
    J --> K[12 × 6 Matrix<br/>Month × Category]
    
    F --> L{Comprehensive<br/>Summary Dict}
    G --> L
    H --> L
    I --> L
    K --> L
    
    style L fill:#4CAF50,color:#fff
```

## Session Data Structure

```mermaid
classDiagram
    class Session {
        +dict last_results
        +dict last_inputs
        +dict epw_data (optional)
    }
    
    class LastResults {
        +dict heating
        +dict cooling
        +dict dhw
        +dict summary
        +bool hourly_mode
    }
    
    class HeatingResults {
        +float total_heating_demand_kwh
        +float specific_heating_demand_kwh_m2
        +list monthly_results
        +float H_T
        +float H_V
    }
    
    class CoolingResults {
        +float total_cooling_demand_kwh
        +float specific_cooling_demand_kwh_m2
        +list monthly_results
        +float H_T
        +float H_V
    }
    
    class DHWResults {
        +float total_dhw_demand_kwh
        +list monthly_results
    }
    
    class Summary {
        +float heating_energy_kwh
        +float cooling_energy_kwh
        +float dhw_energy_kwh
        +float lighting_energy_kwh
        +float equipment_energy_kwh
        +float total_thermal_kwh
        +float total_electric_kwh
        +float total_energy_kwh
        +float specific_energy_kwh_m2
        +dict breakdown_pct
        +list monthly_summary
    }
    
    class LastInputs {
        +float floor_area
        +float heating_setpoint
        +float cooling_setpoint
        +float daily_water_usage
        +str ...
    }
    
    Session --> LastResults
    Session --> LastInputs
    LastResults --> HeatingResults
    LastResults --> CoolingResults
    LastResults --> DHWResults
    LastResults --> Summary
```

## Calculation Dependencies

```mermaid
graph TD
    subgraph "Independent Calculations"
        A[Heating<br/>ISO 13790]
        B[Cooling<br/>Heat Balance]
        C[DHW<br/>Water Heating]
        D[Lighting<br/>P × t]
        E[Equipment<br/>P × t]
    end
    
    subgraph "Shared Inputs"
        F[Building Envelope]
        G[Ventilation]
        H[Climate Data]
        I[Internal Gains]
    end
    
    subgraph "Dependent Calculation"
        J[Energy Summary<br/>Requires ALL 5]
    end
    
    F --> A
    F --> B
    G --> A
    G --> B
    H --> A
    H --> B
    H --> C
    I --> A
    I --> B
    I --> D
    I --> E
    
    A -->|Results| J
    B -->|Results| J
    C -->|Results| J
    D -->|Results| J
    E -->|Results| J
    
    style J fill:#FF9800,color:#fff
```

## Navigation Flow

```mermaid
stateDiagram-v2
    [*] --> Estimator: User arrives
    
    Estimator --> Estimator: Edit inputs
    Estimator --> Calculate: Submit form
    
    Calculate --> Results: Display results
    Calculate --> Error: Calculation fails
    
    Results --> Estimator: New calculation
    Results --> Results: Stay (session data)
    Results --> Method: Learn about calcs
    Results --> Plots: View charts (future)
    Results --> Print: Print results
    
    Method --> Estimator: Return to form
    Method --> Results: View last results
    
    Plots --> Results: Return to results
    
    Error --> Estimator: Return to form
    
    Print --> Results: Return
    
    note right of Calculate
        POST /calculate
        - Runs 5 calculations
        - Stores in session
        - Returns results
    end note
    
    note right of Results
        Session persists:
        - last_results
        - last_inputs
        - epw_data (if uploaded)
    end note
```

---

## Summary

### Data Flow Sequence:

1. **User Input** → Form fields (60+ parameters across 6 sections)
2. **Form Submission** → Flask `/calculate` route extracts all parameters
3. **Parallel Calculations** → 5 independent calculations run:
   - Heating (uses gains, outputs demand)
   - Cooling (uses gains, outputs demand)  
   - DHW (uses cold water temps, outputs demand)
   - Lighting (outputs electricity use)
   - Equipment (outputs electricity use)
4. **Energy Summary** → Takes all 5 results as INPUT, outputs:
   - Total energy (kWh)
   - Specific energy (kWh/m²)
   - Percentage breakdown
   - Thermal vs. electric split
   - Monthly matrix (12 × 6)
5. **Session Storage** → Results stored for page navigation
6. **Results Display** → Renders comprehensive results page
7. **User Actions** → Print, navigate, new calculation

### Key Insight:

**Internal gains (people, lighting, equipment) serve DUAL purposes:**
- **INPUT to heating/cooling**: Reduce heating demand / increase cooling demand
- **OUTPUT as energy use**: Lighting and equipment are tracked as electricity consumption

This creates a feedback loop where the same parameters flow through multiple calculations!


