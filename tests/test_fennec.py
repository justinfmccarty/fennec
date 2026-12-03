from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

import fennec as fn
from fennec.adapter_pbe import snap_orientation, zone_to_bui
from fennec.electricity import _bins_to_hours
from fennec.sizing import h_transmission_W_K, h_ventilation_W_K, heating_design_load_W, unmet_hours

EXAMPLE = Path(__file__).parents[1] / "examples" / "office_floor.json"


@pytest.fixture(scope="module")
def project():
    return fn.load(EXAMPLE)


# ---------------------------------------------------------------- model

def test_example_loads(project):
    assert project.zones[0].net_floor_area_m2 == 450
    assert Path(project.weather.epw_path).is_file()


def _raw():
    import json
    return json.loads(EXAMPLE.read_text())


def test_windows_larger_than_wall_rejected():
    d = _raw()
    d["zones"][0]["surfaces"][0]["windows"][0]["area_m2"] = 200
    with pytest.raises(ValidationError, match="window area"):
        fn.load(d)


def test_unknown_construction_rejected():
    d = _raw()
    d["zones"][0]["surfaces"][0]["construction"] = "nope"
    with pytest.raises(ValidationError, match="unknown opaque construction"):
        fn.load(d)


def test_profile_needs_24_values():
    d = _raw()
    d["use_profiles"][0]["lighting"]["weekday"] = [0.5] * 23
    with pytest.raises(ValidationError, match="24 hourly values"):
        fn.load(d)


def test_setpoint_order():
    d = _raw()
    d["zones"][0]["setpoints"]["cooling_C"] = 18
    with pytest.raises(ValidationError):
        fn.load(d)


def test_ground_needs_perimeter():
    d = _raw()
    d["zones"][0]["surfaces"][4]["boundary"] = "ground"
    with pytest.raises(ValidationError, match="ground_exposed_perimeter_m"):
        fn.load(d)


def test_json_schema_available():
    assert "zones" in fn.io.json_schema()["properties"]


# ---------------------------------------------------------------- adapter

def test_gross_area_minus_windows(project):
    bui = zone_to_bui(project, project.zones[0], (1.0, 1.0))
    by_name = {s["name"]: s for s in bui["building_surface"]}
    assert by_name["wall_N"]["area"] == pytest.approx(105 - 42)
    assert by_name["wall_N window 1"]["area"] == pytest.approx(42)
    assert by_name["wall_N window 1"]["type"] == "transparent"
    total_facade = sum(s["area"] for n, s in by_name.items() if n.startswith("wall_"))
    assert total_facade == pytest.approx(2 * 105 + 2 * 52.5)


def test_capacities_passed_and_checked(project):
    bui = zone_to_bui(project, project.zones[0], (9000, 50000))
    cap = bui["building_parameters"]["system_capacities"]
    assert (cap["heating_capacity"], cap["cooling_capacity"]) == (9000, 50000)
    with pytest.raises(ValueError, match="finite"):
        zone_to_bui(project, project.zones[0], (float("inf"), 1.0))


@pytest.mark.parametrize("tilt,az,expected", [
    (0, 123, (0, 0)),
    (30, 180, (0, 0)),
    (60, 180, (90, 180)),   # pbe itself would make this north-facing
    (90, 200, (90, 180)),
    (90, 350, (90, 0)),
    (180, 0, (0, 0)),
])
def test_snap_orientation(tilt, az, expected):
    assert snap_orientation(tilt, az) == expected


# ---------------------------------------------------------------- sizing

def test_heat_loss_coefficients_by_hand(project):
    z = project.zones[0]
    # walls: U 0.25 x (315 - 126) opaque; windows: 0.9 x 126; bridges 20; slabs adiabatic
    assert h_transmission_W_K(project, z) == pytest.approx(0.25 * 189 + 0.9 * 126 + 20)
    rho_cp = 1.2 * 1005 / 3600
    expected_ve = 0.1 * 1575 * rho_cp + 2.5 * 450 * 0.25 * rho_cp
    assert h_ventilation_W_K(z) == pytest.approx(expected_ve)


def test_heating_design_load_by_hand(project):
    z = project.zones[0]
    h = h_transmission_W_K(project, z) + h_ventilation_W_K(z)
    assert heating_design_load_W(project, z, -4.3) == pytest.approx(h * (21 + 4.3))
    assert heating_design_load_W(project, z, 25.0) == 0.0


# ---------------------------------------------------------------- metrics

def test_self_sufficiency_and_consumption():
    load = pd.Series([2.0, 2.0, 2.0, 0.0])
    pv = pd.Series([0.0, 1.0, 4.0, 3.0])
    assert fn.metrics.self_sufficiency(load, pv) == pytest.approx(3 / 6)
    assert fn.metrics.self_consumption(load, pv) == pytest.approx(3 / 8)


def test_metrics_reject_length_mismatch():
    with pytest.raises(ValueError):
        fn.metrics.self_sufficiency(pd.Series([1.0, 2.0]), pd.Series([1.0]))


# ---------------------------------------------------------------- bin -> hour mapping

def test_bins_to_hours_conserves_bin_energy():
    t = pd.Series([0.2, 0.7, 1.5, 1.9, 5.0])
    q = pd.Series([2.0, 1.0, 3.0, 0.0, 0.0])
    bins = pd.DataFrame({
        "bin_lower_C": [0.0, 1.0, 5.0],
        "H_Q_gen_out_kWh": [3.0, 3.0, 0.0],
        "H_E_hp_in_kWh": [1.0, 0.6, 0.0],
        "H_E_backup_in_kWh": [0.5, 0.0, 0.0],
        "aux": [0.3, 0.2, 0.1],
    })
    e = _bins_to_hours(t, q, bins, 1.0, ["H_E_hp_in_kWh", "H_E_backup_in_kWh"], "H_Q_gen_out_kWh", "aux")
    # bin 0: 1.5 kWh over 3 kWh heat -> 1.0 and 0.5, aux 0.3 shared 2:1
    assert e.iloc[0] == pytest.approx(1.0 + 0.2)
    assert e.iloc[1] == pytest.approx(0.5 + 0.1)
    # bin 1: all to the hour with load; bin 5: no load, aux spread evenly
    assert e.iloc[2] == pytest.approx(0.6 + 0.2)
    assert e.iloc[3] == pytest.approx(0.0)
    assert e.iloc[4] == pytest.approx(0.1)
    assert e.sum() == pytest.approx(1.5 + 0.6 + 0.6)


# ---------------------------------------------------------------- full run

FIXED = (9000.0, 50000.0)  # close to the sized values; keeps these tests to one simulation


@pytest.fixture(scope="module")
def result(project):
    p = project.model_copy(deep=True)
    p.zones[0].systems.capacity.heating_W, p.zones[0].systems.capacity.cooling_W = FIXED
    return fn.run(p)


@pytest.mark.slow
def test_run_shape_and_no_nans(result):
    h = result.hourly
    assert len(h) == 8760
    assert not h.isna().any().any()
    assert (h.filter(like="E_") >= -1e-9).all().all()


@pytest.mark.slow
def test_heat_pump_mapping_conserves_pbe_total(result):
    hp = result.info["floor"]["heat_pump"]
    mapped = result.annual["E_heat_kWh"] + result.annual["E_cool_kWh"]
    assert mapped == pytest.approx(hp["E_total_pbe_kWh"], rel=1e-6)


@pytest.mark.slow
def test_lighting_electricity_matches_schedule(project, result):
    use = project.use("office_illustrative")
    h = result.zones["floor"]
    # office hours on a working day vs a Sunday
    assert h.loc["2025-01-08 10:00", "E_light_kWh"] == pytest.approx(8 * 450 * 0.9 / 1000)   # Wednesday
    assert h.loc["2025-01-12 10:00", "E_light_kWh"] == pytest.approx(8 * 450 * 0.05 / 1000)  # Sunday
    assert use.lighting.weekday[10] == 0.9


@pytest.mark.slow
def test_calendar_dates_and_holidays(result):
    h = result.zones["floor"]
    assert h.index[0] == pd.Timestamp("2025-01-01 00:00")
    occupied = 8 * 450 * 0.9 / 1000
    empty = 8 * 450 * 0.05 / 1000
    # IT, 2025: Thu 25 Dec and Fri 26 Dec are holidays; Wed 24 Dec and Mon 29 Dec are not
    for day, expected in [("2025-12-24", occupied), ("2025-12-25", empty),
                          ("2025-12-26", empty), ("2025-12-29", occupied),
                          ("2025-07-14", occupied), ("2025-07-19", empty)]:
        assert h.loc[f"{day} 10:00", "E_light_kWh"] == pytest.approx(expected), day


def test_leap_calendar_year_rejected():
    d = _raw()
    d["run"]["calendar_year"] = 2024
    with pytest.raises(ValidationError, match="leap year"):
        fn.load(d)


@pytest.mark.slow
def test_leap_weather_file_noted(result):
    assert any("29 February" in n for n in result.info["floor"]["notes"])


@pytest.mark.slow
def test_loads_respect_capacity(result):
    cap = result.info["floor"]["capacity_W"]
    assert (cap["heating"], cap["cooling"]) == FIXED
    assert result.sizing is None
    z = result.zones["floor"]
    assert z["Q_H_zone_kWh"].max() <= cap["heating"] / 1000 * 1.001
    assert z["Q_C_zone_kWh"].max() <= cap["cooling"] / 1000 * 1.001


@pytest.mark.slow
def test_no_ahu_cooling_without_coil(result):
    # example AHU has no cooling coil: all cooling is zone cooling
    z = result.zones["floor"]
    assert z["Q_C_ahu_kWh"].abs().max() == 0.0
    assert (z["Q_C_kWh"] - z["Q_C_zone_kWh"]).abs().max() == 0.0


def test_ahu_column_lookup_is_exact():
    from fennec.electricity import _col
    df = pd.DataFrame({"Q_ahu_coil_ahu": [1.0], "Q_ahu_coil_req_ahu": [5.0]})
    assert _col(df, "Q_ahu_coil").iloc[0] == 1.0
