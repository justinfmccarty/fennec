"""Running projects."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .adapter_pbe import run_zone
from .electricity import zone_electricity
from .model import Project
from .sizing import Sizing, needs_sizing, size

ENERGY_COLUMNS = [
    "Q_H_kWh", "Q_C_kWh", "Q_H_zone_kWh", "Q_C_zone_kWh", "Q_H_ahu_kWh", "Q_C_ahu_kWh",
    "E_heat_kWh", "E_cool_kWh", "E_fans_kWh", "E_light_kWh", "E_equip_kWh", "E_total_kWh",
]


@dataclass
class Results:
    project: str
    floor_area_m2: float
    zones: dict[str, pd.DataFrame]          # hourly per zone
    info: dict[str, dict] = field(default_factory=dict)
    sizing: Sizing | None = None            # set when FENNEC sized capacities in this run

    @property
    def hourly(self) -> pd.DataFrame:
        """Building hourly energy (sum of zones)."""
        frames = [z[ENERGY_COLUMNS] for z in self.zones.values()]
        total = frames[0].copy()
        for f in frames[1:]:
            total = total + f
        first = next(iter(self.zones.values()))
        total.insert(0, "T_ext_C", first["T_ext_C"])
        total.insert(0, "weather_time", first["weather_time"])
        return total

    @property
    def monthly(self) -> pd.DataFrame:
        h = self.hourly[ENERGY_COLUMNS]
        return h.groupby(h.index.month).sum().rename_axis("month")

    @property
    def annual(self) -> pd.Series:
        return self.hourly[ENERGY_COLUMNS].sum()

    def summary(self) -> dict:
        """Totals for reporting and LCA (final electricity by end use)."""
        a = self.annual
        h = self.hourly
        return {
            "project": self.project,
            "floor_area_m2": self.floor_area_m2,
            "heating_need_kWh_m2": float(a["Q_H_kWh"] / self.floor_area_m2),
            "cooling_need_kWh_m2": float(a["Q_C_kWh"] / self.floor_area_m2),
            "unmet_hours_heating": int(sum(i["unmet_hours_heating"] for i in self.info.values())),
            "unmet_hours_cooling": int(sum(i["unmet_hours_cooling"] for i in self.info.values())),
            "electricity_kWh": {k[2:-4]: float(a[k]) for k in ENERGY_COLUMNS if k.startswith("E_")},
            "electricity_kWh_m2": float(a["E_total_kWh"] / self.floor_area_m2),
            "peak_electricity_kW": float(h["E_total_kWh"].max()),
            "peak_heating_kW": float(h["Q_H_kWh"].max()),
            "peak_cooling_kW": float(h["Q_C_kWh"].max()),
            "zones": self.info,
            "sizing": None if self.sizing is None else self.sizing.summary().to_dict(orient="index"),
        }

    def to_csv(self, folder: str | Path) -> Path:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.hourly.to_csv(folder / "hourly_building.csv")
        self.monthly.to_csv(folder / "monthly_building.csv")
        for name, df in self.zones.items():
            df.to_csv(folder / f"hourly_zone_{name}.csv")
        return folder

    def to_parquet(self, folder: str | Path) -> Path:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.hourly.to_parquet(folder / "hourly_building.parquet")
        for name, df in self.zones.items():
            df.to_parquet(folder / f"hourly_zone_{name}.parquet")
        return folder


def run(project: Project, quiet: bool = True) -> Results:
    """Simulate every zone (thermally uncoupled) and build the electricity profile.

    Zones without capacities are sized first (``fennec.sizing``), which takes
    several simulations per zone. For parametric studies, size once with
    ``fennec.size`` and ``Sizing.apply``, then run the variants with fixed
    capacities and check their unmet hours.
    """
    sizing = None
    if any(needs_sizing(z) for z in project.zones):
        sizing = size(project, quiet=quiet)
        project = sizing.apply(project)
    zones, info = {}, {}
    for zone in project.zones:
        cap = zone.systems.capacity
        zr = run_zone(project, zone, (cap.heating_W, cap.cooling_W or 0.0), quiet=quiet)
        df, zinfo = zone_electricity(project, zone, zr)
        zones[zone.name] = df
        zinfo["pbe_issues"] = zr.issues
        info[zone.name] = zinfo
    area = sum(z.net_floor_area_m2 for z in project.zones)
    return Results(project.name, area, zones, info, sizing)


def _run_one(project_json: str) -> Results:
    return run(Project.model_validate_json(project_json))


def run_batch(projects: list[Project], workers: int | None = None) -> list[Results]:
    """Run several projects in separate processes (pbe is patched per process)."""
    payload = [p.model_dump_json() for p in projects]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_run_one, payload))
