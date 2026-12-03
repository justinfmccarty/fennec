"""EPW weather files.

Results are indexed by ``run.calendar_year`` (a non-leap year, 8760 h). The
weather file supplies the hour-by-hour values in file order; if it contains
29 February (leap-year actual-weather files), those 24 hours are removed so
the remaining days line up with the calendar.

EPW hour 1 covers 00:00-01:00. Solar positions are evaluated at the middle
of each hour.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

# zero-based EPW column numbers
EPW_COLUMNS = {
    "year": 0, "month": 1, "day": 2, "hour": 3,
    "dry_bulb_C": 6, "dew_point_C": 7, "rh_pct": 8, "pressure_Pa": 9,
    "ghi_W_m2": 13, "dni_W_m2": 14, "dhi_W_m2": 15,
    "wind_dir_deg": 20, "wind_speed_m_s": 21,
}
_MISSING = {"dry_bulb_C": 99.9, "dew_point_C": 99.9, "pressure_Pa": 999999,
            "ghi_W_m2": 9999, "dni_W_m2": 9999, "dhi_W_m2": 9999,
            "wind_speed_m_s": 999, "wind_dir_deg": 999}


@dataclass(frozen=True)
class EpwLocation:
    city: str
    country: str
    latitude: float
    longitude: float
    time_zone_h: float
    elevation_m: float


def read_epw_raw(path: str | Path) -> tuple[EpwLocation, pd.DataFrame]:
    """All data rows as in the file (8760 or 8784)."""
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
    for col, missing in _MISSING.items():
        data.loc[data[col] >= missing, col] = np.nan
    if data["dry_bulb_C"].isna().mean() > 0.01:
        raise ValueError(f"{path.name}: more than 1 % of dry-bulb values missing")
    return location, data


@dataclass
class Weather:
    location: EpwLocation
    source: str
    data: pd.DataFrame          # 8760 rows, indexed by calendar_year hour starts
    dropped_feb29: bool

    @property
    def index(self) -> pd.DatetimeIndex:
        return self.data.index


@lru_cache(maxsize=16)
def load_weather(path: str, calendar_year: int) -> Weather:
    loc, d = read_epw_raw(path)
    leap = bool(((d["month"] == 2) & (d["day"] == 29)).any())
    if leap:
        d = d[~((d["month"] == 2) & (d["day"] == 29))]
    if len(d) != 8760:
        raise ValueError(f"{Path(path).name}: expected 8760 hourly rows (after removing 29 Feb), got {len(d)}")
    d = d.reset_index(drop=True)
    d = d.interpolate(limit_direction="both")  # isolated missing values
    for col in ("ghi_W_m2", "dni_W_m2", "dhi_W_m2"):
        d[col] = d[col].clip(lower=0.0)
    d.index = pd.date_range(f"{calendar_year}-01-01", periods=8760, freq="h", name="time")
    return Weather(loc, Path(path).name, d, leap)
