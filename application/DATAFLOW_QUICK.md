# Quick Reference: Data Flow

## Simple Input → Output Flow

```mermaid
flowchart LR
    A[👤 User Input<br/>60+ parameters] -->|POST /calculate| B[⚙️ Flask App<br/>app.py]
    
    B -->|Building params| C1[🔥 Heating Calc]
    B -->|Building params| C2[❄️ Cooling Calc]
    B -->|Water params| C3[💧 DHW Calc]
    B -->|Power × time| C4[💡 Lighting Calc]
    B -->|Power × time| C5[🔌 Equipment Calc]
    
    C1 -->|26,169 kWh| D[📊 Energy Summary]
    C2 -->|0 kWh| D
    C3 -->|1,754 kWh| D
    C4 -->|1,752 kWh| D
    C5 -->|15,768 kWh| D
    
    D -->|45,442 kWh<br/>227 kWh/m²| E[📄 Results Page]
    E --> F[👁️ User Views<br/>Comprehensive Results]
    
    style A fill:#e1f5e1
    style B fill:#4CAF50,color:#fff
    style D fill:#FF9800,color:#fff
    style E fill:#2196F3,color:#fff
    style F fill:#e1f5e1
```

## The Dual Nature of Internal Gains

```mermaid
flowchart TD
    A[Lighting Power: 50W<br/>Operating: 2920 h/month] --> B{Dual Purpose}
    
    B -->|As HEAT GAIN| C[Heating Calculation<br/>REDUCES heating demand<br/>by η_g × 50W × 2920h]
    
    B -->|As HEAT GAIN| D[Cooling Calculation<br/>INCREASES cooling demand<br/>by 50W × 2920h]
    
    B -->|As ELECTRICITY| E[Energy Use Tracking<br/>ADDS 1,752 kWh/year<br/>to total energy]
    
    C --> F[Same input,<br/>THREE different uses!]
    D --> F
    E --> F
    
    style A fill:#fff9c4
    style B fill:#4CAF50,color:#fff
    style F fill:#ff9800,color:#fff
```

## From Monthly Data to Annual Summary

```mermaid
flowchart TD
    A[Month 1: Jan] --> Z[Sum all months]
    B[Month 2: Feb] --> Z
    C[Month 3: Mar] --> Z
    D[...]  --> Z
    L[Month 12: Dec] --> Z
    
    Z[Total: 26,169 kWh] --> M[÷ Floor Area]
    M[Specific: 131 kWh/m²] --> N[Compare to benchmarks]
    
    A1[Jan: 5°C → 15°C rise<br/>= HIGH heating] --> A
    B1[Feb: 5°C → 15°C rise<br/>= HIGH heating] --> B
    L1[Dec: 5°C → 15°C rise<br/>= HIGH heating] --> L
    
    style Z fill:#4CAF50,color:#fff
    style M fill:#FF9800,color:#fff
```

## Results Structure (What Gets Stored)

```
results = {
    'heating': {
        'total_heating_demand_kwh': 26168.82,
        'specific_heating_demand_kwh_m2': 130.84,
        'monthly_results': [12 months of data],
        'H_T': 470.0,  # Transmission coefficient
        'H_V': 115.2   # Ventilation coefficient
    },
    'cooling': {
        'total_cooling_demand_kwh': 0.0,
        'specific_cooling_demand_kwh_m2': 0.0,
        'monthly_results': [12 months of data],
        'H_T': 470.0,
        'H_V': 115.2
    },
    'dhw': {
        'total_dhw_demand_kwh': 1753.64,
        'monthly_results': [12 months of data]
    },
    'summary': {
        'heating_energy_kwh': 26168.82,
        'cooling_energy_kwh': 0.0,
        'dhw_energy_kwh': 1753.64,
        'lighting_energy_kwh': 1752.0,
        'equipment_energy_kwh': 15768.0,
        'total_thermal_kwh': 27922.46,    # Heating + Cooling + DHW
        'total_electric_kwh': 17520.0,    # Lighting + Equipment
        'total_energy_kwh': 45442.46,
        'specific_energy_kwh_m2': 227.21,
        'breakdown_pct': {
            'heating': 57.6,
            'cooling': 0.0,
            'dhw': 3.9,
            'lighting': 3.9,
            'equipment': 34.7
        },
        'monthly_summary': [
            {
                'month': 1,
                'heating': 3200.5,
                'cooling': 0.0,
                'dhw': 150.2,
                'lighting': 146.0,
                'equipment': 1314.0,
                'total': 4810.7
            },
            ... 11 more months
        ]
    }
}
```

## Key Transformations

| Step | Input | Processing | Output |
|------|-------|------------|--------|
| 1 | Form data (strings) | `request.form.get()` + `float()` | Python variables |
| 2 | Python variables | Pass to calculation functions | Function parameters |
| 3 | Temperature difference | `H_T × ΔT × hours` | Q_T (transmission loss) |
| 4 | Solar radiation | `GHI × FF × A × g × shade` | Q_s (solar gain) |
| 5 | Gains vs Losses | `γ = Q_gains / Q_losses` | Gain-loss ratio |
| 6 | γ and τ | Utilization factor equations | η_g (0 to 1) |
| 7 | Losses and gains | `Q_H = losses - η_g × gains` | Monthly heating |
| 8 | 12 monthly values | `sum(monthly)` | Annual total |
| 9 | Annual total | `total / floor_area` | Specific energy |
| 10 | 5 category totals | Individual / sum × 100 | Percentage breakdown |

## Session Persistence Flow

```mermaid
sequenceDiagram
    participant U as User
    participant E as Estimator Page
    participant F as Flask /calculate
    participant S as Session Storage
    participant R as Results Page
    
    U->>E: Fill form
    E->>F: POST form data
    F->>F: Run 5 calculations
    F->>F: Create summary
    F->>S: Store last_results
    F->>S: Store last_inputs
    F->>R: Render results
    R->>U: Display comprehensive results
    
    Note over U,R: User navigates away
    
    U->>R: Click "Results" again
    R->>S: Load last_results
    R->>S: Load last_inputs
    R->>U: Display same results (no recalc!)
```

## Complete File Dependencies

```
User Fills Form
      ↓
app.py (/calculate route)
      ↓
    ┌─┴─┬─────┬─────┬─────────┬──────────┐
    ↓   ↓     ↓     ↓         ↓          ↓
heating cooling dhw  lighting equipment  |
_calc   _calc   _calc (inline) (inline)  |
.py     .py     .py                      |
    ↓   ↓     ↓     ↓         ↓          ↓
    └───┴──┬──┴─────┴─────────┴──────────┘
           ↓
    energy_summary.py
           ↓
    Comprehensive results dict
           ↓
    Session storage
           ↓
    results_comprehensive.html
           ↓
    User sees 5 energy categories
```

---

## 🎯 Key Insight

The system transforms **60+ user inputs** through **5 parallel calculations** into a **single comprehensive energy summary** with:
- Total energy (kWh and kWh/m²)
- 5 category breakdown (absolute and %)
- 12 monthly summaries (5 categories × 12 months = 60 data points)
- Thermal vs. electric split

**All stored in session** so users can navigate between pages without losing results!


