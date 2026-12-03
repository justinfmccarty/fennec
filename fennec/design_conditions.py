"""Design conditions computed from the hourly data of an EPW file.

EPW headers are not always correct (or empty), so nothing is taken from the
``DESIGN CONDITIONS`` header line. The method follows the ASHRAE Handbook
definitions, applied to the single year in the file:

* Heating 99.6 % / 99 %: dry-bulb temperature at the 0.4th / 1st percentile
  of all hours (exceeded in 99.6 % / 99 % of hours).
* Cooling 0.4 % / 1 %: dry-bulb at the 99.6th / 99th percentile, with the
  mean coincident wet-bulb (hours within +/-0.5 K of that dry-bulb).
* Daily dry-bulb range: mean daily range of the warmest month.
* Wind: mean wind speed and most frequent direction coincident with the
  design hours.

ASHRAE tables use 20-30 years of data; one typical or actual year gives a
less extreme, less stable estimate. Cooling design days use the ASHRAE
clear-sky model (clearness 1.0) rather than fitted tau values.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

EPW_COLUMNS = {
    "year": 0, "month": 1, "day": 2, "hour": 3,
    "dry_bulb_C": 6, "dew_point_C": 7, "rh_pct": 8, "pressure_Pa": 9,
    "wind_dir_deg": 20, "wind_speed_m_s": 21,
}
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


# ---------------------------------------------------------------- EPW

@dataclass
class EpwLocation:
    city: str
    country: str
    latitude: float
    longitude: float
    time_zone_h: float
    elevation_m: float


def read_epw(path: str | Path) -> tuple[EpwLocation, pd.DataFrame]:
    path = Path(path)
    with path.open(encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    loc = lines[0].strip().split(",")
    location = EpwLocation(
        city=loc[1].strip(), country=loc[3].strip(),
        latitude=float(loc[6]), longitude=float(loc[7]),
        time_zone_h=float(loc[8]), elevation_m=float(loc[9]),
    )
    rows = [ln.strip().split(",") for ln in lines[8:] if ln.strip()]
    data = pd.DataFrame({k: [r[i] for r in rows] for k, i in EPW_COLUMNS.items()})
    data = data.apply(pd.to_numeric, errors="coerce")
    # EPW missing-value codes
    for col, missing in [("dry_bulb_C", 99.9), ("dew_point_C", 99.9), ("pressure_Pa", 999999),
                         ("wind_speed_m_s", 999), ("wind_dir_deg", 999)]:
        data.loc[data[col] >= missing, col] = np.nan
    if data["dry_bulb_C"].isna().mean() > 0.01:
        raise ValueError(f"{path.name}: more than 1 % of dry-bulb values missing")
    return location, data


# ---------------------------------------------------------------- psychrometrics (ASHRAE Fundamentals ch. 1)

def saturation_pressure_Pa(t_C: np.ndarray) -> np.ndarray:
    t = np.asarray(t_C, dtype=float) + 273.15
    over_ice = np.exp(-5.6745359e3 / t + 6.3925247 - 9.677843e-3 * t + 6.2215701e-7 * t**2
                      + 2.0747825e-9 * t**3 - 9.484024e-13 * t**4 + 4.1635019 * np.log(t))
    over_water = np.exp(-5.8002206e3 / t + 1.3914993 - 4.8640239e-2 * t + 4.1764768e-5 * t**2
                        - 1.4452093e-8 * t**3 + 6.5459673 * np.log(t))
    return np.where(t < 273.15, over_ice, over_water)


def humidity_ratio(p_w_Pa: np.ndarray, p_Pa: np.ndarray) -> np.ndarray:
    return 0.621945 * p_w_Pa / (p_Pa - p_w_Pa)


def wet_bulb_C(db_C, dp_C, p_Pa) -> np.ndarray:
    """Thermodynamic wet-bulb from dry-bulb, dew point and pressure (bisection)."""
    db, dp, p = (np.atleast_1d(np.asarray(x, dtype=float)) for x in np.broadcast_arrays(db_C, dp_C, p_Pa))
    w = humidity_ratio(saturation_pressure_Pa(dp), p)
    lo, hi = dp.copy(), db.copy()
    for _ in range(60):
        wb = 0.5 * (lo + hi)
        ws = humidity_ratio(saturation_pressure_Pa(wb), p)
        above = ((2501 - 2.326 * wb) * ws - 1.006 * (db - wb)) / (2501 + 1.86 * db - 4.186 * wb)
        below = ((2830 - 0.24 * wb) * ws - 1.006 * (db - wb)) / (2830 + 1.86 * db - 2.1 * wb)
        w_at = np.where(wb >= 0, above, below)
        too_high = w_at > w
        hi = np.where(too_high, wb, hi)
        lo = np.where(too_high, lo, wb)
    return 0.5 * (lo + hi)


# ---------------------------------------------------------------- design conditions

@dataclass
class DesignDay:
    name: str
    kind: str                 # "heating" | "cooling"
    annual_percent: float     # 99.6, 99, 0.4, 1
    month: int
    day: int
    dry_bulb_C: float
    daily_range_K: float
    wet_bulb_C: float
    pressure_Pa: float
    wind_speed_m_s: float
    wind_dir_deg: float


@dataclass
class DesignConditions:
    location: EpwLocation
    source: str
    hours: int
    coldest_month: int
    warmest_month: int
    heating_99_6: DesignDay
    heating_99: DesignDay
    cooling_0_4: DesignDay
    cooling_1: DesignDay

    @property
    def heating_dry_bulb_C(self) -> float:
        return self.heating_99_6.dry_bulb_C

    @property
    def cooling_dry_bulb_C(self) -> float:
        return self.cooling_0_4.dry_bulb_C

    def design_days(self) -> list[DesignDay]:
        return [self.heating_99_6, self.heating_99, self.cooling_0_4, self.cooling_1]

    def to_dict(self) -> dict:
        return asdict(self)

    def to_ddy(self, path: str | Path) -> Path:
        path = Path(path)
        path.write_text(_ddy_text(self), encoding="utf-8")
        return path


def _mode_direction(dirs: pd.Series) -> float:
    d = dirs.dropna()
    if d.empty:
        return 0.0
    sectors = (np.round(d / 10.0) * 10) % 360
    return float(sectors.value_counts().idxmax())


def from_epw(path: str | Path) -> DesignConditions:
    loc, d = read_epw(path)
    db = d["dry_bulb_C"]
    p_mean = float(d["pressure_Pa"].mean())
    monthly = db.groupby(d["month"]).mean()
    coldest, warmest = int(monthly.idxmin()), int(monthly.idxmax())

    daily = d.groupby(["month", "day"])["dry_bulb_C"].agg(lambda s: s.max() - s.min())
    warm_range = float(daily.loc[warmest].mean())

    def heating(pct: float) -> DesignDay:
        t = float(np.percentile(db.dropna(), 100 - pct))
        sel = d[db <= t]
        return DesignDay(
            name=f"{loc.city} Htg {pct:g}% Condns DB (FENNEC from hourly data)",
            kind="heating", annual_percent=pct, month=coldest, day=21,
            dry_bulb_C=round(t, 1), daily_range_K=0.0, wet_bulb_C=round(t, 1),
            pressure_Pa=round(p_mean), wind_speed_m_s=round(float(sel["wind_speed_m_s"].mean()), 1),
            wind_dir_deg=_mode_direction(sel["wind_dir_deg"]),
        )

    def cooling(pct: float) -> DesignDay:
        t = float(np.percentile(db.dropna(), 100 - pct))
        near = d[(db >= t - 0.5) & (db <= t + 0.5)]
        if len(near) < 3:
            near = d[db >= t]
        wb = wet_bulb_C(near["dry_bulb_C"], near["dew_point_C"],
                        near["pressure_Pa"].fillna(p_mean))
        hot = d[db >= t]
        return DesignDay(
            name=f"{loc.city} Clg {pct:g}% Condns DB=>MWB (FENNEC from hourly data)",
            kind="cooling", annual_percent=pct, month=warmest, day=21,
            dry_bulb_C=round(t, 1), daily_range_K=round(warm_range, 1),
            wet_bulb_C=round(float(np.nanmean(wb)), 1), pressure_Pa=round(p_mean),
            wind_speed_m_s=round(float(hot["wind_speed_m_s"].mean()), 1),
            wind_dir_deg=_mode_direction(hot["wind_dir_deg"]),
        )

    return DesignConditions(
        location=loc, source=Path(path).name, hours=len(d),
        coldest_month=coldest, warmest_month=warmest,
        heating_99_6=heating(99.6), heating_99=heating(99.0),
        cooling_0_4=cooling(0.4), cooling_1=cooling(1.0),
    )


# ---------------------------------------------------------------- DDY

def _field(value, comment: str, last: bool = False) -> str:
    end = ";" if last else ","
    return f"  {value}{end}".ljust(32) + f"!- {comment}\n"


def _ddy_text(dc: DesignConditions) -> str:
    loc = dc.location
    out = [
        " ! Design days computed by FENNEC from the hourly data of "
        f"{dc.source} ({dc.hours} h), not from the EPW header.\n",
        " ! Percentiles follow ASHRAE definitions but use only this one year of data.\n",
        " ! Cooling days use the ASHRAE clear-sky model (clearness 1.0).\n\n",
        " Site:Location,\n",
        _field(f"{loc.city}{'_' + loc.country if loc.country.strip(' -') else ''} Design_Conditions", "Name"),
        _field(f"{loc.latitude:.2f}", "Latitude {N+ S-}"),
        _field(f"{loc.longitude:.2f}", "Longitude {W- E+}"),
        _field(f"{loc.time_zone_h:.2f}", "Time Zone Relative to GMT {GMT+/-}"),
        _field(f"{loc.elevation_m:.2f}", "Elevation {m}", last=True),
        "\n",
        f" ! Coldest month={MONTHS[dc.coldest_month - 1]}, warmest month={MONTHS[dc.warmest_month - 1]}\n\n",
    ]
    for dd in dc.design_days():
        heating = dd.kind == "heating"
        out += [
            f" ! {dd.kind.capitalize()} {dd.annual_percent:g}%, MaxDB={dd.dry_bulb_C}C"
            + ("" if heating else f" MWB={dd.wet_bulb_C}C") + "\n",
            " SizingPeriod:DesignDay,\n",
            _field(dd.name, "Name"),
            _field(dd.month, "Month"),
            _field(dd.day, "Day of Month"),
            _field("WinterDesignDay" if heating else "SummerDesignDay", "Day Type"),
            _field(dd.dry_bulb_C, "Maximum Dry-Bulb Temperature {C}"),
            _field(dd.daily_range_K, "Daily Dry-Bulb Temperature Range {deltaC}"),
            _field("DefaultMultipliers", "Dry-Bulb Temperature Range Modifier Type"),
            _field("", "Dry-Bulb Temperature Range Modifier Day Schedule Name"),
            _field("Wetbulb", "Humidity Condition Type"),
            _field(dd.wet_bulb_C, "Wetbulb or DewPoint at Maximum Dry-Bulb {C}"),
            _field("", "Humidity Condition Day Schedule Name"),
            _field("", "Humidity Ratio at Maximum Dry-Bulb {kgWater/kgDryAir}"),
            _field("", "Enthalpy at Maximum Dry-Bulb {J/kg}"),
            _field("", "Daily Wet-Bulb Temperature Range {deltaC}"),
            _field(f"{dd.pressure_Pa:.0f}", "Barometric Pressure {Pa}"),
            _field(dd.wind_speed_m_s, "Wind Speed {m/s}"),
            _field(f"{dd.wind_dir_deg:.0f}", "Wind Direction {Degrees; N=0, S=180}"),
            _field("No", "Rain Indicator"),
            _field("No", "Snow Indicator"),
            _field("No", "Daylight Saving Time Indicator"),
            _field("ASHRAEClearSky", "Solar Model Indicator"),
            _field("", "Beam Solar Day Schedule Name"),
            _field("", "Diffuse Solar Day Schedule Name"),
            _field("", "ASHRAE Clear Sky Optical Depth for Beam Irradiance (taub)"),
            _field("", "ASHRAE Clear Sky Optical Depth for Diffuse Irradiance (taud)"),
            _field("0.00" if heating else "1.00", "Sky Clearness", last=True),
            "\n",
        ]
    return "".join(out)
