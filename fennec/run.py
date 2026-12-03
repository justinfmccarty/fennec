"""Running projects."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .electricity import simulate_zone, zone_info, zone_results
from .model import Project
from .sizing import Sizing, design_conditions, needs_sizing, size

ENERGY_COLUMNS = [
    "Q_H_kWh", "Q_C_kWh", "Q_C_latent_kWh", "Q_reheat_kWh", "Q_H_sys_kWh", "Q_C_sys_kWh", "Q_DHW_kWh",
    "E_heat_kWh", "E_cool_kWh", "E_dhw_kWh", "E_fans_kWh", "E_pumps_kWh", "E_aux_kWh",
    "E_light_kWh", "E_equip_kWh", "E_total_kWh",
    "F_heat_kWh", "F_cool_kWh", "F_dhw_kWh",
]
BALANCE_COLUMNS = [
    "gain_internal_kWh", "gain_solar_kWh", "Q_H_kWh", "Q_C_kWh",
    "loss_ventilation_kWh", "loss_windows_kWh", "loss_opaque_kWh", "storage_kWh",
]
METHOD = "ISO 13790 simple hourly method (5R1C) with latent, all-air, hot-water and auxiliary loads"
NOT_MODELLED = [
    "humidification",
    "process loads beyond the use profile's equipment power",
    "part-load efficiency of generators (hourly COP/EER from temperatures only)",
    "heat exchange between zones",
]


@dataclass
class Results:
    project: str
    floor_area_m2: float
    zones: dict[str, pd.DataFrame]          # hourly per zone
    info: dict[str, dict] = field(default_factory=dict)
    sizing: Sizing | None = None            # set when FENNEC sized capacities in this run

    def _sum(self, columns: list[str]) -> pd.DataFrame:
        frames = [z[columns] for z in self.zones.values()]
        total = frames[0].copy()
        for f in frames[1:]:
            total = total + f
        return total

    @property
    def hourly(self) -> pd.DataFrame:
        """Building hourly energy (sum of zones), kWh per hour."""
        total = self._sum(ENERGY_COLUMNS)
        total.insert(0, "T_ext_C", next(iter(self.zones.values()))["T_ext_C"])
        return total

    @property
    def monthly(self) -> pd.DataFrame:
        h = self.hourly[ENERGY_COLUMNS]
        return h.groupby(h.index.month).sum().rename_axis("month")

    @property
    def annual(self) -> pd.Series:
        return self.hourly[ENERGY_COLUMNS].sum()

    def heat_balance(self, zone: str | None = None, freq: str = "month") -> pd.DataFrame:
        """Heat balance in kWh: gains + heating - cooling = losses + storage.

        ``Q_C`` is listed as a positive amount of heat removed. Columns sum as
        gain_internal + gain_solar + Q_H - Q_C = loss_ventilation + loss_windows
        + loss_opaque + storage.
        """
        h = self.zones[zone][BALANCE_COLUMNS] if zone else self._sum(BALANCE_COLUMNS)
        key = {"month": h.index.month, "year": [h.index.year[0]] * len(h)}[freq]
        out = h.groupby(key).sum().rename_axis(freq)
        if freq == "month":
            out.loc["year"] = out.sum()
        return out

    def final_energy(self) -> dict[str, float]:
        """Final energy by carrier (electricity, fuels, district heat/cold), kWh/year."""
        out: dict[str, float] = {}
        for i in self.info.values():
            for k, v in i["final_energy_kWh"].items():
                out[k] = out.get(k, 0.0) + v
        return out

    def summary(self) -> dict:
        """Totals for reporting and LCA (final electricity by end use)."""
        a = self.annual
        h = self.hourly
        return {
            "project": self.project,
            "method": METHOD,
            "floor_area_m2": self.floor_area_m2,
            "heating_need_kWh_m2": float(a["Q_H_kWh"] / self.floor_area_m2),
            "cooling_need_kWh_m2": float(a["Q_C_kWh"] / self.floor_area_m2),
            "latent_cooling_kWh_m2": float(a["Q_C_latent_kWh"] / self.floor_area_m2),
            "heating_plant_kWh_m2": float(a["Q_H_sys_kWh"] / self.floor_area_m2),
            "cooling_plant_kWh_m2": float(a["Q_C_sys_kWh"] / self.floor_area_m2),
            "dhw_kWh_m2": float(a["Q_DHW_kWh"] / self.floor_area_m2),
            "unmet_hours_heating": int(sum(i["unmet_hours_heating"] for i in self.info.values())),
            "unmet_hours_cooling": int(sum(i["unmet_hours_cooling"] for i in self.info.values())),
            "electricity_kWh": {k[2:-4]: float(a[k]) for k in ENERGY_COLUMNS if k.startswith("E_")},
            "final_energy_kWh": self.final_energy(),
            "electricity_kWh_m2": float(a["E_total_kWh"] / self.floor_area_m2),
            "peak_electricity_kW": float(h["E_total_kWh"].max()),
            "peak_heating_kW": float(h["Q_H_kWh"].max()),
            "peak_cooling_kW": float(h["Q_C_kWh"].max()),
            "peak_cooling_plant_kW": float(h["Q_C_sys_kWh"].max()),
            "not_modelled": NOT_MODELLED,
            "zones": self.info,
            "sizing": None if self.sizing is None else self.sizing.summary().to_dict(orient="index"),
        }

    def to_csv(self, folder: str | Path) -> Path:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.hourly.to_csv(folder / "hourly_building.csv")
        self.monthly.to_csv(folder / "monthly_building.csv")
        self.heat_balance().to_csv(folder / "heat_balance_monthly.csv")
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


def run(project: Project) -> Results:
    """Simulate every zone (thermally uncoupled) and build the electricity profile.

    Zones without capacities are sized first (``fennec.sizing``). For
    parametric studies, size once with ``fennec.size`` and ``Sizing.apply``,
    then run the variants with fixed capacities and check their unmet hours.
    """
    sizing = None
    if any(needs_sizing(z) for z in project.zones):
        sizing = size(project)
        project = sizing.apply(project)
    st = project.sizing
    t_design = st.heating_design_temperature_C if st.heating_design_temperature_C is not None \
        else design_conditions(project).heating_dry_bulb_C
    zones, info = {}, {}
    for zone in project.zones:
        cap = zone.systems.capacity
        zr = simulate_zone(project, zone, (cap.heating_W, cap.cooling_W or 0.0))
        table = zone_results(project, zone, zr, t_design)
        zones[zone.name] = table
        info[zone.name] = zone_info(zone, zr, table, project.sizing)
    area = sum(z.net_floor_area_m2 for z in project.zones)
    return Results(project.name, area, zones, info, sizing)


def _run_one(project_json: str) -> Results:
    return run(Project.model_validate_json(project_json))


def run_batch(projects: list[Project], workers: int | None = None) -> list[Results]:
    """Run several projects in parallel processes."""
    payload = [p.model_dump_json() for p in projects]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_run_one, payload))
