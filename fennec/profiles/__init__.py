"""Use-profile libraries.

``CEA-CH``, ``CEA-DE``, ``CEA-SG``: City Energy Analyst use types (MIT,
ETH Zurich A/S); the Swiss set is derived from SIA 2024.
``DOE-90.1-2019``: DOE prototype-building schedules with ASHRAE 90.1-2019
loads (NREL openstudio-standards, BSD-3 style).

    from fennec import profiles
    profiles.available()                       # {"CEA-CH": [...], ...}
    p = profiles.get("CEA-CH", "OFFICE")
    p.use_profile, p.setpoints, p.ventilation_airflow_m3_h_m2
    p.use_profile.dhw_L_per_person_day        # also on the library profile
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..model import Setpoints, UseProfile

_DIR = Path(__file__).parent
_FILES = {"CEA-CH": "cea_ch.json", "CEA-DE": "cea_de.json", "CEA-SG": "cea_sg.json",
          "DOE-90.1-2019": "doe_90_1_2019.json"}


@dataclass(frozen=True)
class LibraryProfile:
    library: str
    use_type: str
    use_profile: UseProfile
    setpoints: Setpoints
    ventilation_airflow_m3_h_m2: float
    dhw_L_per_person_day: float


@lru_cache(maxsize=8)
def _load(library: str) -> dict:
    if library not in _FILES:
        raise KeyError(f"unknown library {library!r}; available: {sorted(_FILES)}")
    return json.loads((_DIR / _FILES[library]).read_text(encoding="utf-8"))


def available() -> dict[str, list[str]]:
    return {lib: sorted(_load(lib)["profiles"]) for lib in _FILES}


def skipped(library: str) -> dict[str, str]:
    """Use types of the source that could not be converted, with the reason."""
    return dict(_load(library)["skipped"])


def get(library: str, use_type: str) -> LibraryProfile:
    lib = _load(library)
    if use_type not in lib["profiles"]:
        why = lib["skipped"].get(use_type)
        raise KeyError(f"{use_type!r} not in {library}" + (f" ({why})" if why else
                       f"; available: {sorted(lib['profiles'])}"))
    p = lib["profiles"][use_type]
    use = UseProfile.model_validate({**p["use_profile"], "dhw_L_per_person_day": p["dhw_L_per_person_day"]})
    return LibraryProfile(
        library, use_type, use,
        Setpoints.model_validate(p["setpoints"]), p["ventilation_airflow_m3_h_m2"], p["dhw_L_per_person_day"],
    )
