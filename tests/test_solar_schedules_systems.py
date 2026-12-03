import numpy as np
import pytest

from fennec import schedules, solar, systems
from fennec.model import HeatPump
from fennec.weather import load_weather
from conftest import EPW


def test_horizontal_irradiance_matches_ghi():
    w = load_weather(str(EPW), 2025)
    poa = solar.irradiance(str(EPW), 2025, 0.0, 0.0)
    assert poa.sum() == pytest.approx(w.data["ghi_W_m2"].sum(), rel=0.03)


def test_orientation_order():
    year = {az: solar.irradiance(str(EPW), 2025, 90, az).sum() for az in (0, 90, 180, 270)}
    assert year[180] > year[90] > year[0] and year[180] > year[270] > year[0]
    assert solar.irradiance(str(EPW), 2025, 30, 180).sum() > solar.irradiance(str(EPW), 2025, 0, 0).sum()


def test_leap_weather_dropped_feb29():
    w = load_weather(str(EPW), 2025)
    assert w.dropped_feb29 and len(w.data) == 8760
    assert w.index[0].year == 2025


def test_day_types_and_holidays():
    t = schedules.day_types(2025, "IT")
    assert len(t) == 365
    assert t[0] == "sunday"                      # 1 Jan holiday (Wednesday)
    assert t[3] == "saturday" and t[4] == "sunday"
    assert t[358] == "sunday"                    # 25 Dec, Thursday, holiday
    assert t[357] == "weekday"                   # 24 Dec
    zh = schedules.day_types(2025, "CH", "ZH")
    assert zh[107] == "sunday"                   # Good Friday 18 Apr (Zurich), day index 107
    assert schedules.day_types(2025, "CH")[107] == "weekday"   # not a national holiday


def test_cop_by_hand():
    hp = HeatPump()
    te = np.array([-4.3, 0.0, 15.0, 30.0])
    cop = systems.cop_heating(hp, te, design_C=-4.3)
    # at design: supply 35 + 5 approach, source -4.3 - 5
    assert cop[0] == pytest.approx(0.45 * (40 + 273.15) / (40 - (-9.3)))
    assert cop[2] == pytest.approx(0.45 * (30 + 273.15) / (30 - 10))
    eer = systems.eer_cooling(hp, te)
    assert eer[3] == pytest.approx(0.45 * (11 + 273.15) / (35 - 11))
    assert systems.eer_cooling(hp, np.array([0.0]))[0] == hp.max_cop   # capped


def test_ground_source_uses_mean_temperature():
    hp = HeatPump(source_type="ground")
    te = np.array([-10.0, 10.0, 30.0])
    assert np.all(systems.source_C(hp, te) == 10.0)
