import numpy as np
import pytest

import fennec as fn
from fennec import profiles


def test_shape_and_no_nans(result):
    h = result.hourly
    assert len(h) == 8760 and h.index[0].year == 2025
    assert not h.isna().any().any()
    assert (h.filter(like="Q_") >= -1e-9).all().all()
    assert (h.filter(like="E_") >= -1e-12).all().all()


def test_heat_balance_table_closes(result):
    b = result.heat_balance()
    lhs = b.gain_internal_kWh + b.gain_solar_kWh + b.Q_H_kWh - b.Q_C_kWh
    rhs = b.loss_ventilation_kWh + b.loss_windows_kWh + b.loss_opaque_kWh + b.storage_kWh
    assert np.allclose(lhs, rhs, atol=1e-6)
    assert list(b.index[:12]) == list(range(1, 13)) and b.index[-1] == "year"


def test_electricity_by_end_use(project, result):
    z = result.zones["floor"]
    use = project.use(project.zones[0].use_profile)
    lpd, a = use.lighting_W_m2, 450
    # CEA office: weekday 10:00 lighting 1.0; Saturday and holidays 0.1
    assert z.loc["2025-01-08 10:00", "E_light_kWh"] == pytest.approx(lpd * a * 1.0 / 1000)   # Wednesday
    assert z.loc["2025-01-04 10:00", "E_light_kWh"] == pytest.approx(lpd * a * 0.1 / 1000)   # Saturday
    assert z.loc["2025-12-25 10:00", "E_light_kWh"] == pytest.approx(lpd * a * 0.1 / 1000)   # Christmas (IT)
    # dedicated outdoor air: the heating plant delivers the zone's need; cooling adds the latent load
    assert np.allclose(z["Q_H_sys_kWh"], z["Q_H_kWh"])
    assert np.allclose(z["Q_C_sys_kWh"], z["Q_C_kWh"] + z["Q_C_latent_kWh"])
    assert np.allclose(z["E_heat_kWh"], z["Q_H_sys_kWh"] / z["heating_efficiency"])
    c = z["Q_C_sys_kWh"] > 0
    assert np.allclose(z.loc[c, "E_cool_kWh"], z.loc[c, "Q_C_sys_kWh"] / z.loc[c, "cooling_efficiency"])
    total = z[["E_heat_kWh", "E_cool_kWh", "E_dhw_kWh", "E_fans_kWh", "E_pumps_kWh", "E_aux_kWh",
               "E_light_kWh", "E_equip_kWh"]].sum(axis=1)
    assert np.allclose(total, z["E_total_kWh"])


def test_loads_within_capacity(result):
    cap = result.info["floor"]["capacity_W"]
    z = result.zones["floor"]
    assert z["Q_H_kWh"].max() <= cap["heating"] / 1000 * (1 + 1e-9)
    assert z["Q_C_kWh"].max() <= cap["cooling"] / 1000 * (1 + 1e-9)


def test_summary_and_notes(result):
    s = result.summary()
    assert s["method"].startswith("ISO 13790")
    assert any("29 February" in n for n in s["zones"]["floor"]["notes"])
    assert set(s["electricity_kWh"]) == {"heat", "cool", "dhw", "fans", "pumps", "aux", "light", "equip", "total"}
    assert "humidification" in s["not_modelled"]


def test_fixed_capacity_runs_once(project):
    p = project.model_copy(deep=True)
    p.zones[0].systems.capacity.heating_W, p.zones[0].systems.capacity.cooling_W = 9000.0, 15000.0
    r = fn.run(p)
    assert r.sizing is None
    assert r.info["floor"]["capacity_W"] == {"heating": 9000.0, "cooling": 15000.0}


def test_batch_matches_single(project, result):
    sized = result.sizing.apply(project)
    out = fn.run_batch([sized, sized], workers=2)
    assert out[0].annual["E_total_kWh"] == pytest.approx(result.annual["E_total_kWh"], rel=1e-9)


def test_profile_libraries():
    av = profiles.available()
    assert {"CEA-CH", "CEA-DE", "CEA-SG"} <= set(av)
    for lib, names in av.items():
        for n in names:
            profiles.get(lib, n)          # every stored profile validates
    with pytest.raises(KeyError, match="no occupants"):
        profiles.get("CEA-CH", "PARKING")


def test_non_electric_carriers(project):
    p = project.model_copy(deep=True)
    from fennec.model import Boiler, DistrictCooling
    p.zones[0].systems.heating = Boiler(fuel="natural_gas", efficiency=0.9)
    p.zones[0].systems.cooling = DistrictCooling()
    r = fn.run(p)
    z = r.zones["floor"]
    assert z["E_heat_kWh"].sum() == 0 and z["E_cool_kWh"].sum() == 0
    fe = r.final_energy()
    assert fe["natural_gas"] == pytest.approx((z["Q_H_sys_kWh"].sum() + z["Q_DHW_kWh"].sum()) / 0.9)
    assert fe["district_cold"] == pytest.approx(z["Q_C_sys_kWh"].sum())
    assert fe["electricity"] == pytest.approx(z["E_total_kWh"].sum())


def test_doe_library_units_and_days():
    p = profiles.get("DOE-90.1-2019", "SmallOffice")
    u = p.use_profile
    assert u.lighting_W_m2 == pytest.approx(0.64 / 0.09290304, rel=1e-3)        # 0.64 W/ft2
    assert u.occupant_density_m2_per_person == pytest.approx(92.90304 / 5.6, rel=1e-3)  # 5.6 people/1000 ft2
    assert (p.setpoints.heating_C, p.setpoints.heating_setback_C) == (21.11, 15.56)
    assert u.occupancy.weekday[10] > 0 and u.occupancy.sunday[10] == 0
    assert "DOE-90.1-2019" in profiles.available()
    assert profiles.skipped("DOE-90.1-2019") == {}


def test_library_profile_runs(project):
    p = project.model_copy(deep=True)
    lib = profiles.get("DOE-90.1-2019", "MediumOffice")
    p.use_profiles.append(lib.use_profile)
    p.zones[0].use_profile = lib.use_profile.name
    p.zones[0].setpoints = lib.setpoints
    r = fn.run(p)
    assert r.summary()["unmet_hours_cooling"] <= p.sizing.unmet_hours_cooling + 5
