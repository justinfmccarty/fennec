"""Calendar and hourly schedules.

Day types: weekday (Mon-Fri), saturday, sunday. Public holidays of
``site.country`` (and ``site.subdivision``, e.g. a Swiss canton) use the
sunday profile.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .model import DayProfile

DAY_TYPES = ("weekday", "saturday", "sunday")


@lru_cache(maxsize=32)
def day_types(calendar_year: int, country: str, subdivision: str | None = None) -> tuple[str, ...]:
    """Day type for each of the 365 days of ``calendar_year``."""
    import holidays

    hol = holidays.country_holidays(country, subdiv=subdivision, years=calendar_year)
    days = pd.date_range(f"{calendar_year}-01-01", periods=365, freq="D")
    out = []
    for d in days:
        if d.date() in hol or d.day_of_week == 6:
            out.append("sunday")
        elif d.day_of_week == 5:
            out.append("saturday")
        else:
            out.append("weekday")
    return tuple(out)


def hourly(profile: DayProfile, types: tuple[str, ...]) -> np.ndarray:
    """8760 hourly values of a day profile for the given day types."""
    by_type = {t: np.asarray(profile.day(t), dtype=float) for t in DAY_TYPES}
    return np.concatenate([by_type[t] for t in types])
