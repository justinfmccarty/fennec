from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import fennec as fn
from fennec import adapter_pbe, sizing
from fennec.design_conditions import from_epw, read_epw, saturation_pressure_Pa, wet_bulb_C

ROOT = Path(__file__).parents[1]
EPW = ROOT / "examples" / "weather" / "2020_Milan.epw"


@pytest.fixture(scope="module")
def project():
    return fn.load(ROOT / "examples" / "office_floor.json")


# ---------------------------------------------------------------- psychrometrics

def test_saturation_pressure_reference_values():
    # ASHRAE Fundamentals table: 20 C -> 2339 Pa, 0 C -> 611 Pa, -10 C (ice) -> 260 Pa
    assert saturation_pressure_Pa(20.0) == pytest.approx(2339, rel=2e-3)
    assert saturation_pressure_Pa(0.0) == pytest.approx(611, rel=2e-3)
    assert saturation_pressure_Pa(-10.0) == pytest.approx(260, rel=5e-3)


def test_wet_bulb():
    assert wet_bulb_C(30.0, 18.44, 101325)[0] == pytest.approx(22.0, abs=0.1)   # 30 C, 50 % RH
    assert wet_bulb_C(25.0, 25.0, 101325)[0] == pytest.approx(25.0, abs=0.01)   # saturated
    assert wet_bulb_C(-5.0, -10.0, 101325)[0] < -5.0


# ---------------------------------------------------------------- design conditions

def test_design_conditions_are_percentiles_of_hourly_data():
    _, d = read_epw(EPW)
    dc = from_epw(EPW)
    assert dc.heating_99_6.dry_bulb_C == pytest.approx(np.percentile(d["dry_bulb_C"], 0.4), abs=0.05)
    assert dc.cooling_0_4.dry_bulb_C == pytest.approx(np.percentile(d["dry_bulb_C"], 99.6), abs=0.05)
    assert dc.heating_99_6.dry_bulb_C <= dc.heating_99.dry_bulb_C < dc.cooling_1.dry_bulb_C <= dc.cooling_0_4.dry_bulb_C
    assert dc.cooling_0_4.wet_bulb_C < dc.cooling_0_4.dry_bulb_C
    assert (dc.coldest_month, dc.warmest_month) == (1, 7)
    assert 5 < dc.cooling_0_4.daily_range_K < 20


def test_header_is_ignored(tmp_path):
    lines = EPW.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    lines[1] = "DESIGN CONDITIONS,1,fake,,Heating,1,-40.0,-35.0\n"
    fake = tmp_path / "fake.epw"
    fake.write_text("".join(lines), encoding="utf-8")
    assert from_epw(fake).heating_99_6.dry_bulb_C == from_epw(EPW).heating_99_6.dry_bulb_C


def test_ddy_structure(tmp_path):
    path = from_epw(EPW).to_ddy(tmp_path / "milan.ddy")
    text = path.read_text()
    assert text.count("Site:Location,") == 1
    assert text.count("SizingPeriod:DesignDay,") == 4
    # EnergyPlus SizingPeriod:DesignDay has 26 fields (as in EnergyPlus' own .ddy files)
    code = "\n".join(line.split("!")[0] for line in text.splitlines())  # drop comments as EnergyPlus does
    for block in code.split("SizingPeriod:DesignDay,")[1:]:
        body = block.split(";")[0]
        assert body.count(",") + 1 == 26
    assert "WinterDesignDay" in text and "SummerDesignDay" in text


# ---------------------------------------------------------------- unmet hours

def test_unmet_hours_counts_occupied_hours_beyond_tolerance(project):
    z = project.zones[0]  # heating 21 / setback 16, cooling 26 / setback 30
    idx = pd.date_range("2025-01-01", periods=6, freq="h")
    prof = pd.DataFrame({"occupancy_profile": [1, 1, 1, 1, 0, 1],
                         "heating_profile": [1, 1, 1, 1, 1, 0],
                         "cooling_profile": [1, 1, 1, 1, 1, 0]}, index=idx)
    hourly = pd.DataFrame({"T_op": [19.9, 20.1, 27.1, 26.9, 10.0, 15.5]}, index=idx)
    # 19.9 < 20 -> heating unmet; 27.1 > 27 -> cooling unmet; hour 4 unoccupied;
    # hour 5 occupied in setback: 15.5 > 16 - 1 -> met
    assert sizing.unmet_hours(z, hourly, prof, 1.0) == (1, 1)


# ---------------------------------------------------------------- search (fake simulation)

def _fake_run_zone(heat_needed=12000.0, cool_needed=40000.0):
    """Unmet hours fall linearly with capacity; limits reached at the 'needed' values."""
    def run_zone(project, zone, capacity_W, quiet=True):
        h, c = capacity_W
        n = 8760
        idx = pd.date_range("2025-01-01", periods=n, freq="h")
        uh = int(max(0.0, 150 + 1000 * (1 - h / heat_needed)))
        uc = int(max(0.0, 150 + 1000 * (1 - c / cool_needed)))
        t = np.full(n, 23.0)
        t[:uh] = 10.0
        t[n - uc:] = 35.0
        prof = pd.DataFrame({"occupancy_profile": 1.0, "heating_profile": 1.0, "cooling_profile": 1.0}, index=idx)
        return adapter_pbe.ZoneRun(zone.name, pd.DataFrame({"T_op": t}, index=idx), pd.Series(dtype=float), prof, {})
    return run_zone


def test_search_finds_limit(monkeypatch, project):
    monkeypatch.setattr(adapter_pbe, "run_zone", _fake_run_zone())
    zs = sizing.size_zone(project, project.zones[0])
    assert zs.heating_W == pytest.approx(12000, rel=0.06) and zs.heating_W >= 12000 * 0.999
    assert zs.cooling_W == pytest.approx(40000, rel=0.06) and zs.cooling_W >= 40000 * 0.999
    assert zs.unmet_hours_heating <= 150 and zs.unmet_hours_cooling <= 150
    assert zs.heating_limited_by == "unmet_hours"
    assert len(zs.trials) <= project.sizing.max_runs


def test_design_load_is_minimum(monkeypatch, project):
    monkeypatch.setattr(adapter_pbe, "run_zone", _fake_run_zone(heat_needed=100.0))
    zs = sizing.size_zone(project, project.zones[0])
    assert zs.heating_W == pytest.approx(zs.heating_design_load_W, rel=0.06)
    assert zs.heating_limited_by == "design_load"


def test_user_capacity_kept_and_no_cooling(monkeypatch, project):
    monkeypatch.setattr(adapter_pbe, "run_zone", _fake_run_zone())
    p = project.model_copy(deep=True)
    p.zones[0].systems.capacity.heating_W = 5000.0
    p.zones[0].systems.heat_pump.cooling = False
    zs = sizing.size_zone(p, p.zones[0])
    assert (zs.heating_W, zs.cooling_W, zs.heating_limited_by) == (5000.0, 0.0, "user")
    assert not sizing.needs_sizing(sizing.Sizing(p.name, {"floor": zs}, None).apply(p).zones[0])


def test_apply_fills_capacities(monkeypatch, project):
    monkeypatch.setattr(adapter_pbe, "run_zone", _fake_run_zone())
    sz = fn.size(project)
    sized = sz.apply(project)
    assert sized.zones[0].systems.capacity.heating_W == sz.zones["floor"].heating_W
    assert project.zones[0].systems.capacity.heating_W is None  # original untouched


# ---------------------------------------------------------------- real sizing

@pytest.mark.slow
def test_real_sizing_meets_limits(project):
    res = fn.run(project)
    zs = res.sizing.zones["floor"]
    assert len(zs.trials) <= project.sizing.max_runs
    assert res.info["floor"]["unmet_hours_cooling"] <= project.sizing.unmet_hours_cooling + 10
    assert res.info["floor"]["unmet_hours_heating"] <= project.sizing.unmet_hours_heating + 10
    assert zs.heating_W >= zs.heating_design_load_W
