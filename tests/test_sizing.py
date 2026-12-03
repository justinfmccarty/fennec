import numpy as np
import pandas as pd
import pytest

import fennec as fn
from fennec import electricity, sizing
from fennec.design_conditions import from_epw, read_epw, saturation_pressure_Pa, wet_bulb_C
from conftest import EPW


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

def _hourly(t_air, t_op, occ, th=21.0, tc=26.0):
    n = len(t_air)
    return pd.DataFrame({"theta_air": t_air, "theta_op": t_op, "sched_occupancy": occ,
                         "theta_H_set": np.full(n, th), "theta_C_set": np.full(n, tc)})


def test_unmet_hours_follow_controlled_temperature():
    h = _hourly(t_air=[19.9, 20.1, 27.1, 26.5, 10.0], t_op=[21.0, 21.0, 26.0, 27.5, 10.0], occ=[1, 1, 1, 1, 0])
    # air: hour 0 below 20 (heating), hour 2 above 27 (cooling); hour 4 unoccupied
    assert sizing.unmet_hours(h, 1.0, "air") == (1, 1)
    # operative: only hour 3 above 27
    assert sizing.unmet_hours(h, 1.0, "operative") == (0, 1)


# ---------------------------------------------------------------- search (fake simulation)

def _fake(heat_needed=12000.0, cool_needed=40000.0, cool_floor=0):
    """Unmet hours fall linearly with capacity down to the limit; cooling can level off at cool_floor."""
    def simulate_zone(project, zone, capacity_W):
        h, c = capacity_W
        n = 8760
        uh = int(max(0.0, 150 + 1000 * (1 - h / heat_needed)))
        uc = int(max(cool_floor, 150 + 1000 * (1 - c / cool_needed)))
        t = np.full(n, 23.0)
        t[:uh] = 10.0
        t[n - uc:] = 35.0
        df = _hourly(t, t, np.ones(n))
        return electricity.ZoneRun(zone.name, df, capacity_W)
    return simulate_zone


def test_search_finds_limit(monkeypatch, project):
    monkeypatch.setattr(electricity, "simulate_zone", _fake())
    zs = sizing.size_zone(project, project.zones[0])
    assert 12000 * 0.999 <= zs.heating_W <= 12000 * 1.03
    assert 40000 * 0.999 <= zs.cooling_W <= 40000 * 1.03
    assert zs.unmet_hours_heating <= 150 and zs.unmet_hours_cooling <= 150
    assert (zs.heating_limited_by, zs.cooling_limited_by) == ("unmet_hours", "unmet_hours")
    assert len(zs.trials) <= project.sizing.max_runs


def test_design_load_is_minimum(monkeypatch, project):
    monkeypatch.setattr(electricity, "simulate_zone", _fake(heat_needed=100.0))
    zs = sizing.size_zone(project, project.zones[0])
    assert zs.heating_W == pytest.approx(zs.heating_design_load_W, rel=0.03)
    assert zs.heating_limited_by == "design_load"


def test_plateau_stops_growth(monkeypatch, project):
    # cooling cannot go below 400 unmet hours whatever the capacity
    monkeypatch.setattr(electricity, "simulate_zone", _fake(cool_floor=400))
    zs = sizing.size_zone(project, project.zones[0])
    assert zs.cooling_limited_by == "plateau"
    assert zs.cooling_W < 1.2 * 40000 * (1 - 250 / 1000) / (1 - 0) + 40000  # stays near where the floor is reached
    assert zs.unmet_hours_cooling <= 400 + sizing.PLATEAU_H


def test_user_capacity_kept_and_no_cooling(monkeypatch, project):
    monkeypatch.setattr(electricity, "simulate_zone", _fake())
    p = project.model_copy(deep=True)
    p.zones[0].systems.capacity.heating_W = 5000.0
    from fennec.model import NoCooling
    p.zones[0].systems.cooling = NoCooling()
    zs = sizing.size_zone(p, p.zones[0])
    assert (zs.heating_W, zs.cooling_W) == (5000.0, 0.0)
    assert (zs.heating_limited_by, zs.cooling_limited_by) == ("user", "no_cooling")


def test_apply_fills_capacities(monkeypatch, project):
    monkeypatch.setattr(electricity, "simulate_zone", _fake())
    sz = fn.size(project)
    sized = sz.apply(project)
    assert sized.zones[0].systems.capacity.heating_W == sz.zones["floor"].heating_W
    assert project.zones[0].systems.capacity.heating_W is None
    assert not sizing.needs_sizing(sized.zones[0])


# ---------------------------------------------------------------- real sizing

def test_real_sizing_meets_limits(result, project):
    zs = result.sizing.zones["floor"]
    assert len(zs.trials) <= project.sizing.max_runs
    info = result.info["floor"]
    assert info["unmet_hours_heating"] <= project.sizing.unmet_hours_heating
    assert info["unmet_hours_cooling"] <= project.sizing.unmet_hours_cooling + 5
    assert zs.heating_W >= zs.heating_design_load_W


def test_chicago_close_to_ashrae():
    # ASHRAE 2009 Chicago O'Hare: heating 99.6 % -20.0 C, cooling 0.4 % 33.3 C, daily range 10.5 K
    from conftest import ROOT
    dc = from_epw(ROOT / "examples" / "weather" / "USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw")
    assert dc.heating_99_6.dry_bulb_C == pytest.approx(-20.0, abs=1.0)
    assert dc.cooling_0_4.dry_bulb_C == pytest.approx(33.3, abs=1.5)
    assert dc.cooling_0_4.daily_range_K == pytest.approx(10.5, abs=1.0)
