"""Latent loads, all-air systems, domestic hot water and auxiliary energy."""

import numpy as np
import pytest

import fennec as fn
from fennec import airside
from fennec.electricity import simulate_zone
from fennec.model import AllAir, Boiler, Chiller, DirectElectric, DomesticHotWater
from fennec.weather import load_weather

A = 450.0
RHO_CP = 1.2 * 1005 / 3600


def _fixed(project, **systems):
    p = project.model_copy(deep=True)
    z = p.zones[0]
    z.systems.capacity.heating_W, z.systems.capacity.cooling_W = 30000.0, 30000.0
    for k, v in systems.items():
        setattr(z.systems, k, v)
    return p


def _weather(p):
    w = load_weather(p.weather.epw_path, p.run.calendar_year).data
    x_e = airside.outdoor_humidity_ratio(w["dew_point_C"].to_numpy(float), w["pressure_Pa"].to_numpy(float))
    return x_e, w["pressure_Pa"].to_numpy(float)


# ---------------------------------------------------------------- latent

def test_latent_load_matches_moisture_balance(project):
    p = _fixed(project)
    r = fn.run(p)
    z = r.zones["floor"]
    zone = p.zones[0]
    h = simulate_zone(p, zone, (30000.0, 30000.0)).hourly
    x_e, pres = _weather(p)
    use = p.use(zone.use_profile)
    x_max = airside.humidity_ratio_at(h["theta_C_set"].to_numpy(), 60.0, pres)
    m = 1.2 * (h["airflow_m3_h"].to_numpy() + zone.infiltration_ach * zone.volume_m3) / 3600
    g = A / use.occupant_density_m2_per_person * h["sched_occupancy"].to_numpy() * 45.0 / airside.H_FG
    expect = np.where(h["sched_cooling"].to_numpy() > 0, airside.H_FG * np.maximum(m * (x_e - x_max) + g, 0), 0)
    assert np.allclose(z["Q_C_latent_kWh"].to_numpy(), expect / 1000)
    assert z["Q_C_latent_kWh"].sum() > 0


def test_no_latent_without_limit_or_cooling(project):
    p = _fixed(project)
    p.zones[0].setpoints.max_relative_humidity_pct = None
    assert fn.run(p).zones["floor"]["Q_C_latent_kWh"].sum() == 0
    from fennec.model import NoCooling
    p2 = _fixed(project, cooling=NoCooling())
    z = fn.run(p2).zones["floor"]
    assert z["Q_C_latent_kWh"].sum() == 0 and z["E_cool_kWh"].sum() == 0


def test_latent_raises_cooling_electricity(project):
    p = _fixed(project)
    dry = p.model_copy(deep=True)
    dry.zones[0].setpoints.max_relative_humidity_pct = None
    assert fn.run(p).annual["E_cool_kWh"] > fn.run(dry).annual["E_cool_kWh"]


# ---------------------------------------------------------------- hot water

def test_dhw_volume_and_losses(project):
    p = _fixed(project, heating=DirectElectric(), dhw=DomesticHotWater(hot_water_C=55, cold_water_C=10, loss_fraction=0.3))
    use = p.use(p.zones[0].use_profile)
    use.dhw_L_per_person_day = 3.0
    z = fn.run(p).zones["floor"]
    h = simulate_zone(p, p.zones[0], (30000.0, 30000.0)).hourly
    people = A / use.occupant_density_m2_per_person
    litres = (people * 3.0 * h["sched_occupancy"] / sum(use.occupancy.weekday)).sum()
    useful = litres * 4186 / 3600 * 45 / 1000                      # kWh
    assert z["Q_DHW_kWh"].sum() == pytest.approx(useful * 1.3, rel=1e-9)
    assert z["E_dhw_kWh"].sum() == pytest.approx(z["Q_DHW_kWh"].sum())     # direct electric, efficiency 1
    assert z["Q_DHW_kWh"].min() > 0                                 # losses run all year


def test_dhw_heat_pump_cop_below_space_heating(project):
    p = _fixed(project)
    p.use(p.zones[0].use_profile).dhw_L_per_person_day = 3.0
    z = fn.run(p).zones["floor"]
    on = z["Q_DHW_kWh"] > 0
    cop_dhw = (z.loc[on, "Q_DHW_kWh"] / z.loc[on, "E_dhw_kWh"])
    assert (cop_dhw < z.loc[on, "heating_efficiency"] + 1e-9).all()


def test_dhw_own_generator_and_carrier(project):
    p = _fixed(project, dhw=DomesticHotWater(generator=Boiler(fuel="natural_gas", efficiency=0.9)))
    p.use(p.zones[0].use_profile).dhw_L_per_person_day = 3.0
    r = fn.run(p)
    z = r.zones["floor"]
    assert z["E_dhw_kWh"].sum() == 0
    assert r.final_energy()["natural_gas"] == pytest.approx(z["Q_DHW_kWh"].sum() / 0.9)


def test_library_dhw_reaches_use_profile():
    from fennec import profiles
    assert profiles.get("CEA-CH", "MULTI_RES").use_profile.dhw_L_per_person_day == 35.0
    assert profiles.get("DOE-90.1-2019", "MediumOffice").use_profile.dhw_L_per_person_day > 0


# ---------------------------------------------------------------- auxiliary

def test_auxiliary_energy(project):
    from fennec.model import Auxiliary
    p = _fixed(project, cooling=Chiller(sink="water"),
               auxiliary=Auxiliary(pumps_heating_fraction=0.02, pumps_cooling_fraction=0.03,
                                   heat_rejection_fraction=0.04, continuous_W_m2=1.0))
    z = fn.run(p).zones["floor"]
    pumps = 0.02 * (z["Q_H_sys_kWh"] + z["Q_DHW_kWh"]) + 0.03 * z["Q_C_sys_kWh"]
    assert np.allclose(z["E_pumps_kWh"], pumps)
    assert np.allclose(z["E_aux_kWh"], 0.04 * z["Q_C_sys_kWh"] + A / 1000)
    air = _fixed(project, cooling=Chiller(sink="air"))
    assert np.allclose(fn.run(air).zones["floor"]["E_aux_kWh"], 0.0)


# ---------------------------------------------------------------- all-air

def _all_air(project, **kw):
    ah = AllAir(supply_airflow_m3_h_m2=15.0, **kw)
    p = _fixed(project, air=ah)
    p.zones[0].systems.ventilation.heat_recovery_efficiency = 0.0
    return p, ah


def test_all_air_requires_outdoor_air(project):
    p = project.model_copy(deep=True)
    p.zones[0].systems.ventilation = None
    with pytest.raises(ValueError, match="minimum outdoor airflow"):
        type(p.zones[0].systems).model_validate({**p.zones[0].systems.model_dump(),
                                                  "air": {"type": "all_air", "supply_airflow_m3_h_m2": 10}})


def test_all_air_zone_sees_infiltration_only(project):
    p, _ = _all_air(project)
    zone = p.zones[0]
    h = simulate_zone(p, zone, (30000.0, 30000.0)).hourly
    from fennec import zone_model
    sch = zone_model.zone_schedules(p, zone)
    h_ve, flow = zone_model.ventilation_W_K(p, zone, sch, h["theta_e"].to_numpy())
    assert np.allclose(h_ve, zone.infiltration_ach * zone.volume_m3 * RHO_CP)
    assert flow.max() > 0


def test_all_air_coil_balance(project):
    """Constant volume, no economizer: coil = rho c V (T_in - T_supply); reheat = room heating with supply air."""
    p, ah = _all_air(project, economizer=False, fan_operation="continuous")
    zone = p.zones[0]
    h = simulate_zone(p, zone, (30000.0, 30000.0)).hourly
    x_e, pres = _weather(p)
    r = airside.all_air(p, zone, ah, zone.systems.ventilation, h, x_e, pres)
    v = 15.0 * A
    assert np.allclose(h["supply_m3_h"], v)
    fan = ah.fan_W_per_m3_s * v / 3600 * airside.fan_power_fraction(ah, np.ones(1))[0]
    assert np.allclose(r.fan_W, fan)
    f = h["airflow_m3_h"].to_numpy() / v
    t_in = f * h["theta_e"].to_numpy() + (1 - f) * h["theta_air"].to_numpy() + fan / (RHO_CP * v)
    assert np.allclose(r.coil_cooling_W - r.coil_heating_W, RHO_CP * v * (t_in - ah.supply_air_temperature_C))
    assert np.allclose(r.reheat_W, h["Q_H_W"])
    assert (r.coil_latent_W >= 0).all()


def test_all_air_heat_balance_closes(project):
    p, _ = _all_air(project, economizer=True, minimum_flow_fraction=0.3)
    b = fn.run(p).heat_balance()
    lhs = b.gain_internal_kWh + b.gain_solar_kWh + b.Q_H_kWh - b.Q_C_kWh
    rhs = b.loss_ventilation_kWh + b.loss_windows_kWh + b.loss_opaque_kWh + b.storage_kWh
    assert np.allclose(lhs, rhs, atol=1e-6)


def test_economizer_and_vav_save_energy(project):
    base, _ = _all_air(project, economizer=False, fan_operation="continuous")
    econ, _ = _all_air(project, economizer=True, fan_operation="continuous")
    vav, _ = _all_air(project, economizer=True, minimum_flow_fraction=0.3)
    e_base, e_econ, e_vav = (fn.run(p).annual for p in (base, econ, vav))
    assert e_econ["Q_C_sys_kWh"] < e_base["Q_C_sys_kWh"]
    assert e_vav["E_fans_kWh"] < e_econ["E_fans_kWh"]
    assert e_vav["Q_reheat_kWh"] < e_econ["Q_reheat_kWh"]


def test_all_air_cools_more_than_ideal_loads(project):
    """Constant volume at a fixed supply temperature: the coil cools the whole supply flow."""
    p, _ = _all_air(project, economizer=False, fan_operation="continuous")
    doas = _fixed(project)
    doas.zones[0].systems.ventilation.heat_recovery_efficiency = 0.0
    a, d = fn.run(p).annual, fn.run(doas).annual
    assert a["Q_C_sys_kWh"] > d["Q_C_sys_kWh"]
    assert a["Q_reheat_kWh"] > 0


def test_all_air_without_infiltration_or_night_air(project):
    """A core zone: no infiltration and no air at night must not give NaN supply temperatures."""
    p, _ = _all_air(project, minimum_flow_fraction=0.3)
    p.zones[0].infiltration_ach = 0.0
    h = fn.run(p).hourly
    assert not h.isna().any().any()


def test_supply_air_reset_and_night_cycle(project):
    p, ah = _all_air(project, supply_air_reset=(10.0, 16.0, 20.0, 12.0))
    zone = p.zones[0]
    h = simulate_zone(p, zone, (30000.0, 30000.0)).hourly
    te, ts = h["theta_e"].to_numpy(), h["supply_temperature_C"].to_numpy()
    assert np.allclose(ts[te <= 10], 16.0) and np.allclose(ts[te >= 20], 12.0)
    cyc = h["night_cycle"].to_numpy(bool)
    assert cyc.any() and (h.loc[cyc, "airflow_m3_h"] == 0).all()
    z = fn.run(p).zones["floor"]
    assert (z.loc[cyc, "Q_reheat_kWh"] == 0).all()


def test_direct_expansion_has_no_chilled_water_pumps(project):
    from fennec.model import Auxiliary
    p = _fixed(project, cooling=Chiller(sink="air", direct_expansion=True), auxiliary=Auxiliary(pumps_heating_fraction=0.0))
    assert fn.run(p).annual["E_pumps_kWh"] == pytest.approx(0.0, abs=1e-9)


def test_fan_curve_floor_and_full_flow(project):
    _, ah = _all_air(project)
    pf = airside.fan_power_fraction(ah, np.array([0.0, 0.1, 0.25, 0.5, 1.0]))
    assert pf[0] == pf[1] == pf[2]                       # held at its 25 % flow value
    assert 0.05 < pf[2] < 0.1 and abs(pf[4] - 1) < 0.01  # prototype curve: 7 % at 25 % flow
    assert np.all(np.diff(pf[2:]) > 0)


def test_library_ventilation_closed_in_warmup_hour():
    from fennec import profiles
    u = profiles.get("DOE-90.1-2019", "MediumOffice").use_profile
    hvac = [h > 0 or c > 0 for h, c in zip(u.heating.weekday, u.cooling.weekday)]
    first = hvac.index(True)
    assert u.ventilation.weekday[first] == 0 and u.ventilation.weekday[first + 1] == 1
    hosp = profiles.get("DOE-90.1-2019", "Hospital").use_profile
    assert all(v == 1 for v in hosp.ventilation.weekday)  # 24 h HVAC: no warm-up hour
