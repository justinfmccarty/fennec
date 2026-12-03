import numpy as np
import pytest

from fennec import schedules, solar, systems
from fennec.model import Chiller, Emitters, HeatPump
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


def test_heat_pump_matches_its_rating_point():
    from fennec.model import RATED_HEATING, RATED_COOLING
    for src in ("air", "ground", "water"):
        hp = HeatPump(source=src)
        cop, t_src, t_flow = RATED_HEATING[src]
        assert systems.hp_eta(hp) * systems.carnot_heating(t_flow, t_src, hp.approach_K) == pytest.approx(cop)
        ch = Chiller(sink=src)
        eer, t_sink, t_sup = RATED_COOLING[src]
        assert systems.chiller_eta(ch) * systems.carnot_cooling(t_sup, t_sink, ch.approach_K) == pytest.approx(eer)


def test_cop_by_hand_and_emitters():
    hp = HeatPump(rated_cop=3.5, rated_source_C=7.0, rated_flow_C=35.0)
    eta = 3.5 / ((35 + 5 + 273.15) / (40 - 2))
    te = np.array([-4.3, 15.0])
    # underfloor: flow 35 C at the design temperature, 25 C at 15 C outdoor
    cop = systems.cop_heating(hp, Emitters(), te, None, design_C=-4.3)
    assert cop[0] == pytest.approx(eta * (40 + 273.15) / (40 - (-9.3)))
    assert cop[1] == pytest.approx(eta * (30 + 273.15) / (30 - 10))
    rad = systems.cop_heating(hp, Emitters(heating="radiators"), te, None, design_C=-4.3)
    assert np.all(rad < cop)                      # higher flow temperature, lower COP


def test_eer_by_hand_and_cap():
    ch = Chiller(rated_eer=4.0)                   # rated at A35 / W18
    eta = 4.0 / ((18 - 5 + 273.15) / (40 - 13))
    eer = systems.eer_cooling(ch, Emitters(), np.array([30.0, 0.0]))
    assert eer[0] == pytest.approx(eta * (13 + 273.15) / (35 - 13))
    assert eer[1] == ch.max_eer                   # capped


def test_defrost_only_in_frosting_conditions():
    hp = HeatPump(defrost=True, defrost_cop_reduction=0.5)
    te = np.array([0.0, 0.0, 10.0, -10.0])
    rh = np.array([90.0, 50.0, 90.0, 90.0])
    base = systems.cop_heating(HeatPump(), Emitters(), te, rh, design_C=-8)
    frost = systems.cop_heating(hp, Emitters(), te, rh, design_C=-8)
    assert np.allclose(base - frost, [0.5, 0.0, 0.0, 0.0])


def test_ground_source_defaults_to_rating_condition():
    hp = HeatPump(source="ground")
    assert np.all(systems.hp_source_C(hp, np.array([-10.0, 30.0])) == 0.0)
    assert np.all(systems.hp_source_C(HeatPump(source="ground", source_temperature_C=6.0), np.zeros(2)) == 6.0)


def test_carriers():
    from fennec.model import Boiler, DistrictCooling, DistrictHeating, NoCooling
    assert systems.heating_carrier(HeatPump()) == "electricity"
    assert systems.heating_carrier(Boiler(fuel="biomass")) == "biomass"
    assert systems.heating_carrier(DistrictHeating()) == "district_heat"
    assert systems.cooling_carrier(DistrictCooling()) == "district_cold"
    assert systems.cooling_carrier(NoCooling()) is None
