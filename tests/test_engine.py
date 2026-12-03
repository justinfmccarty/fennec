import numpy as np
import pytest

from fennec import engine, zone_model
from fennec.engine import ZoneInputs, ZoneParameters


def _params():
    return ZoneParameters.build(floor_area_m2=100, C_m=100 * 165000, A_m=250, H_tr_w=30, H_tr_op=40)


def test_parameters_from_surfaces_by_hand(project):
    z = project.zones[0]
    p = zone_model.parameters(project, z)
    assert p.H_tr_w == pytest.approx(0.9 * 126)
    assert p.H_tr_op == pytest.approx(0.25 * (315 - 126) + 20)
    c_m = 60000 * 189 + 110000 * 900
    assert p.C_m == pytest.approx(c_m)
    assert p.A_m == pytest.approx(c_m**2 / (60000**2 * 189 + 110000**2 * 900))
    assert p.A_t == pytest.approx(4.5 * 450)
    # H_tr_em and H_tr_ms in series give H_tr_op
    assert 1 / (1 / p.H_tr_em + 1 / p.H_tr_ms) == pytest.approx(p.H_tr_op)


def test_steady_state_heat_loss():
    p = _params()
    n = 8760
    x = ZoneInputs(theta_e=np.zeros(n), H_ve=np.full(n, 20.0), phi_int=np.zeros(n), phi_sol=np.zeros(n),
                   theta_H_set=np.full(n, 20.0), theta_C_set=np.full(n, 26.0), phi_H_max=1e6, phi_C_max=1e6)
    r = engine.simulate(p, x)
    # steady state: surface node between air (H_tr_is) and outside (H_tr_w + H_tr_op)
    theta_s = p.H_tr_is * 20 / (p.H_tr_is + p.H_tr_w + p.H_tr_op)
    expected = 20.0 * 20 + p.H_tr_is * (20 - theta_s)
    assert r["Q_H_W"].iloc[-1] == pytest.approx(expected, rel=1e-6)
    assert r["theta_air"].iloc[-1] == pytest.approx(20.0)


def test_capacity_limits_and_free_floating():
    p = _params()
    n = 8760
    x = ZoneInputs(theta_e=np.full(n, -10.0), H_ve=np.full(n, 20.0), phi_int=np.zeros(n), phi_sol=np.zeros(n),
                   theta_H_set=np.full(n, 20.0), theta_C_set=np.full(n, 26.0), phi_H_max=500.0, phi_C_max=0.0)
    r = engine.simulate(p, x)
    assert r["Q_H_W"].max() == pytest.approx(500.0)
    assert r["theta_air"].iloc[-1] < 20.0
    x.phi_H_max = 0.0
    r0 = engine.simulate(p, x)
    assert r0["Q_H_W"].max() == 0.0


def test_operative_control_reaches_operative_setpoint():
    p = _params()
    n = 8760
    x = ZoneInputs(theta_e=np.zeros(n), H_ve=np.full(n, 20.0), phi_int=np.zeros(n), phi_sol=np.zeros(n),
                   theta_H_set=np.full(n, 20.0), theta_C_set=np.full(n, 26.0), phi_H_max=1e6, phi_C_max=1e6,
                   control="operative")
    r = engine.simulate(p, x)
    assert r["theta_op"].iloc[-1] == pytest.approx(20.0)
    assert r["theta_air"].iloc[-1] > 20.0


def test_heat_balance_closes(project):
    z = project.zones[0]
    x, _, _ = zone_model.inputs(project, z, (8000.0, 15000.0))
    r = engine.simulate(zone_model.parameters(project, z), x)
    lhs = r.gain_internal_W + r.gain_solar_W + r.Q_H_W - r.Q_C_W
    rhs = r.loss_ventilation_W + r.loss_windows_W + r.loss_opaque_W + r.storage_W
    assert np.abs(lhs - rhs).max() < 1e-6


def test_too_little_mass_rejected():
    with pytest.raises(ValueError, match="thermal mass"):
        ZoneParameters.build(floor_area_m2=100, C_m=1e5, A_m=1.0, H_tr_w=10, H_tr_op=40)
