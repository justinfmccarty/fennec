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


def main() -> None:
    proj = fn.load(HERE / "office_floor.json")
    res = fn.run(proj)
    OUT.mkdir(exist_ok=True)
    res.to_csv(OUT)
    plot_weeks(res, OUT / "fig_1_office_floor_weeks.png")
    summary = res.summary()
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(json.dumps({k: v for k, v in summary.items() if k != "zones"}, indent=2, default=float))


if __name__ == "__main__":
    main()
