"""Run the office-floor example and plot one winter and one summer week.

    python examples/run_office_floor.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import fennec as fn

HERE = Path(__file__).parent
OUT = HERE / "out"

END_USES = [  # column, label, colour (muted, earthy)
    ("E_heat_kWh", "Heating (HP)", "#b5651d"),
    ("E_cool_kWh", "Cooling (HP)", "#4f7c82"),
    ("E_fans_kWh", "Fans", "#8a8a5c"),
    ("E_light_kWh", "Lighting", "#d9b44a"),
    ("E_equip_kWh", "Equipment", "#7d6b91"),
]


def plot_weeks(res: fn.Results, path: Path) -> None:
    h = res.hourly
    weeks = [("Winter week", "2025-01-13", "2025-01-19 23:00"), ("Summer week", "2025-07-14", "2025-07-20 23:00")]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharey=True)
    for ax, (title, start, end) in zip(axes, weeks):
        w = h.loc[start:end]
        ax.stackplot(w.index, *[w[c] for c, _, _ in END_USES],
                     labels=[l for _, l, _ in END_USES], colors=[c for _, _, c in END_USES], alpha=0.9)
        ax.set_title(title, loc="left", fontsize=10)
        ax.set_ylabel("Electricity [kWh/h]")
        ax.grid(alpha=0.3)
    axes[0].legend(loc="upper left", ncol=5, fontsize=8, frameon=False)
    fig.suptitle(f"{res.project}: hourly electricity by end use", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def plot_sizing(res: fn.Results, proj: fn.Project, path: Path) -> None:
    zs = next(iter(res.sizing.zones.values()))
    c = zs.curve
    res_limits = (proj.sizing.unmet_hours_heating, proj.sizing.unmet_hours_cooling)
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, cap, unmet, limit, chosen, colour, label in [
        (axes[0], "heating_W", "unmet_hours_heating", res_limits[0], zs.heating_W, "#b5651d", "Heating"),
        (axes[1], "cooling_W", "unmet_hours_cooling", res_limits[1], zs.cooling_W, "#4f7c82", "Cooling"),
    ]:
        d = c.sort_values(cap)
        ax.plot(d[cap] / 1000, d[unmet], "o-", color=colour)
        ax.axhline(limit, color="0.4", ls="--", lw=1)
        ax.axvline(chosen / 1000, color="0.4", ls=":", lw=1)
        ax.set_xlabel(f"{label} capacity [kW]")
        ax.set_ylabel("Occupied unmet hours [h]")
        ax.grid(alpha=0.3)
    axes[0].axvline(zs.heating_design_load_W / 1000, color="#b5651d", ls=":", lw=1)
    fig.suptitle(f"{res.project}: sizing search ({len(c)} simulations)", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def main() -> None:
    proj = fn.load(HERE / "office_floor.json")
    OUT.mkdir(exist_ok=True)
    fn.design_conditions.from_epw(proj.weather.epw_path).to_ddy(OUT / "design_days.ddy")
    res = fn.run(proj)  # sizes capacities first (no capacities in the example)
    res.to_csv(OUT)
    res.sizing.summary().to_csv(OUT / "sizing.csv")
    plot_weeks(res, OUT / "fig_1_office_floor_weeks.png")
    plot_sizing(res, proj, OUT / "fig_2_office_floor_sizing.png")
    summary = res.summary()
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(json.dumps({k: v for k, v in summary.items() if k != "zones"}, indent=2, default=float))


if __name__ == "__main__":
    main()
