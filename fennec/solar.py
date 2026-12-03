"""Solar irradiance on building surfaces.

Sun position: NREL SPA (pvlib), at the middle of each hour.
Irradiance on a tilted surface: Perez sky model (pvlib), ground albedo 0.2.
Any tilt and azimuth is supported (azimuth 0 = N, 90 = E; tilt 0 = up).
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .weather import load_weather

ALBEDO = 0.2


@lru_cache(maxsize=16)
def _sun(path: str, calendar_year: int) -> pd.DataFrame:
    import pvlib

    w = load_weather(path, calendar_year)
    tz = w.location.time_zone_h
    # fixed-offset zone; Etc/GMT signs are inverted
    tzname = "UTC" if tz == 0 else f"Etc/GMT{'-' if tz > 0 else '+'}{abs(int(round(tz)))}"
    mid = (w.index + pd.Timedelta(minutes=30)).tz_localize(tzname)
    sp = pvlib.solarposition.get_solarposition(mid, w.location.latitude, w.location.longitude,
                                               altitude=w.location.elevation_m)
    out = pd.DataFrame(index=w.index)
    out["zenith"] = sp["apparent_zenith"].to_numpy()
    out["azimuth"] = sp["azimuth"].to_numpy()
    out["dni_extra"] = pvlib.irradiance.get_extra_radiation(mid).to_numpy()
    out["airmass"] = pvlib.atmosphere.get_relative_airmass(sp["apparent_zenith"]).to_numpy()
    return out


@lru_cache(maxsize=512)
def _poa(path: str, calendar_year: int, tilt: float, azimuth: float) -> np.ndarray:
    import pvlib

    w = load_weather(path, calendar_year)
    s = _sun(path, calendar_year)
    r = pvlib.irradiance.get_total_irradiance(
        tilt, azimuth, s["zenith"], s["azimuth"],
        w.data["dni_W_m2"].to_numpy(), w.data["ghi_W_m2"].to_numpy(), w.data["dhi_W_m2"].to_numpy(),
        dni_extra=s["dni_extra"], airmass=s["airmass"], model="perez", albedo=ALBEDO,
    )
    poa = np.nan_to_num(r["poa_global"].to_numpy(dtype=float), nan=0.0)
    poa = np.clip(poa, 0.0, None)
    poa.setflags(write=False)
    return poa


def irradiance(epw_path: str, calendar_year: int, tilt_deg: float, azimuth_deg: float) -> np.ndarray:
    """Hourly total irradiance on the surface plane [W/m2], 8760 values."""
    return _poa(epw_path, calendar_year, round(float(tilt_deg), 3), round(float(azimuth_deg) % 360.0, 3))
