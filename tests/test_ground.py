"""Ground floor: ISO 13370 slab on ground, coupled to a ground temperature."""

import numpy as np

import fennec as fn
from fennec import engine, zone_model


def _with_slab(project, u=1 / (0.17 + 0.04), perimeter=40.0, area=100.0):
    p = project.model_copy(deep=True)
    z = p.zones[0]
    p.opaque_constructions.append(p.opaque(z.surfaces[0].construction).model_copy(update={"name": "slab", "u_W_m2K": u}))
    z.surfaces = [s for s in z.surfaces if s.boundary != "ground"] + [
        z.surfaces[0].model_copy(update={"name": "slab_test", "construction": "slab", "tilt_deg": 180.0,
                                         "area_m2": area, "boundary": "ground", "windows": []})]
    z.ground_exposed_perimeter_m = perimeter
    return p


def test_iso13370_uninsulated_slab(project):
    # B' = 5 m, d_t = 0.72 m: U = 2 x 2 / (pi 5 + 0.72) ln(pi 5 / 0.72 + 1) = 0.762 W/m2K
    p = _with_slab(project)
    h_g, h_pe = zone_model.ground_W_K(p, p.zones[0])
    assert abs(h_g / 100 - 0.762) < 0.002
    assert h_pe > 0


def test_insulation_and_size_lower_u(project):
    small = zone_model.ground_W_K(_with_slab(project), _with_slab(project).zones[0])[0] / 100
    insulated = _with_slab(project, u=0.25)
    big = _with_slab(project, area=2500, perimeter=200)
    assert zone_model.ground_W_K(insulated, insulated.zones[0])[0] / 100 < small
    assert zone_model.ground_W_K(big, big.zones[0])[0] / 2500 < small


def test_ground_temperature_is_damped_and_lagged():
    t = np.arange(8760)
    theta_e = 10 + 10 * np.sin(2 * np.pi * t / 8760)
    tg = zone_model.ground_temperature_C(theta_e, 100.0, 50.0)
    assert abs(tg.mean() - 10) < 0.01
    assert 4.5 < (tg.max() - tg.min()) / 2 < 5.0           # amplitude x H_pe / H_g, slightly smoothed
    assert 650 < (np.argmax(tg) - np.argmax(theta_e)) < 810  # about one month later


def test_theta_em_default_is_outdoor_air(project):
    z = project.zones[0]
    par = zone_model.parameters(project, z)
    x, _, _ = zone_model.inputs(project, z, (1e5, 1e5))
    a = engine.simulate(par, x)
    x.theta_em = x.theta_e.copy()
    b = engine.simulate(par, x)
    assert np.allclose(a.Q_H_W, b.Q_H_W) and np.allclose(a.Q_C_W, b.Q_C_W)


def test_slab_heat_balance_closes(project):
    r = fn.run(_with_slab(project))
    hb = r.heat_balance(freq="year").iloc[0]
    gains = hb.gain_internal_kWh + hb.gain_solar_kWh + hb.Q_H_kWh - hb.Q_C_kWh
    losses = hb.loss_ventilation_kWh + hb.loss_windows_kWh + hb.loss_opaque_kWh + hb.storage_kWh
    assert abs(gains - losses) < 1e-3 * abs(gains)
