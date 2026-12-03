"""5R1C hourly zone model: ISO 13790:2008 Annex C (simple hourly method).

The zone is a network of five conductances and one heat capacity:

    theta_sup --H_ve-- theta_air --H_tr_is-- theta_s --H_tr_ms-- theta_m --H_tr_em-- theta_e
                          |                    |                   |
                    Phi_ia + Phi_HC         Phi_st             Phi_m, C_m
                                               |
                                    theta_e --H_tr_w--

theta_air  internal air temperature        theta_s  central (surface) node
theta_m    thermal mass temperature        theta_e  outdoor air
theta_sup  supply air temperature (outdoor air unless given; heat recovery is in H_ve)

Heating/cooling (Phi_HC) is delivered to the air node and controlled on air
temperature (ISO 13790 Annex C) or, optionally, on operative temperature,
limited by the zone's heating and cooling capacity.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

H_IS = 3.45        # W/(m2 K), heat transfer coefficient air node - surface node
H_MS = 9.1         # W/(m2 K), heat transfer coefficient surface node - mass node
LAMBDA_AT = 4.5    # ratio internal surface area / floor area
PHI_10 = 10.0      # W/m2, test heating power for the control step
H_VE_MIN = 1e-3    # W/K, avoids division by zero with no ventilation


@dataclass(frozen=True)
class ZoneParameters:
    floor_area_m2: float     # A_f
    A_t: float               # m2, total internal surface area
    A_m: float               # m2, effective mass area
    C_m: float               # J/K, internal heat capacity
    H_tr_w: float            # W/K, windows
    H_tr_op: float           # W/K, opaque elements + thermal bridges
    H_tr_is: float           # W/K
    H_tr_ms: float           # W/K
    H_tr_em: float           # W/K

    @classmethod
    def build(cls, floor_area_m2: float, C_m: float, A_m: float, H_tr_w: float, H_tr_op: float):
        A_t = LAMBDA_AT * floor_area_m2
        H_tr_is = H_IS * A_t
        H_tr_ms = H_MS * A_m
        if H_tr_op <= 0:
            H_tr_em = 0.0
        elif H_tr_op >= H_tr_ms:
            raise ValueError(
                f"opaque conductance {H_tr_op:.0f} W/K >= mass-surface conductance {H_tr_ms:.0f} W/K: "
                "the 5R1C network needs more internal thermal mass area (check areal heat capacities)"
            )
        else:
            H_tr_em = 1.0 / (1.0 / H_tr_op - 1.0 / H_tr_ms)
        return cls(floor_area_m2, A_t, A_m, C_m, H_tr_w, H_tr_op, H_tr_is, H_tr_ms, H_tr_em)


@dataclass
class ZoneInputs:
    """Hourly inputs, all arrays of equal length (W, W/K, deg C)."""

    theta_e: np.ndarray        # outdoor air temperature
    H_ve: np.ndarray           # ventilation conductance incl. heat recovery effect
    phi_int: np.ndarray        # internal gains
    phi_sol: np.ndarray        # solar gains (net of sky radiation)
    theta_H_set: np.ndarray    # heating setpoint in force
    theta_C_set: np.ndarray    # cooling setpoint in force
    phi_H_max: float           # heating capacity (>= 0)
    phi_C_max: float           # cooling capacity (>= 0)
    control: str = "air"       # "air" or "operative": temperature held at the setpoint
    theta_sup: np.ndarray | None = None   # supply air temperature of H_ve; None = theta_e
    theta_em: np.ndarray | None = None    # boundary temperature of H_tr_em (outdoor air and
                                          # ground, conductance-weighted); None = theta_e


def gain_split(p: ZoneParameters, phi_int: np.ndarray, phi_sol: np.ndarray):
    """Distribute gains over the three nodes."""
    phi_ia = 0.5 * phi_int
    rest = 0.5 * phi_int + phi_sol
    phi_m = (p.A_m / p.A_t) * rest
    phi_st = (1.0 - p.A_m / p.A_t - p.H_tr_w / (H_MS * p.A_t)) * rest
    return phi_ia, phi_st, phi_m


def simulate(p: ZoneParameters, x: ZoneInputs, theta_m0: float = 20.0, warmup_hours: int = 720) -> pd.DataFrame:
    """Run the hourly model. The last ``warmup_hours`` of the year are run first
    to settle the mass temperature; results cover the original hours only."""
    n = len(x.theta_e)
    idx = np.r_[np.arange(n - warmup_hours, n), np.arange(n)] if warmup_hours else np.arange(n)

    te = x.theta_e[idx]
    tsup = (x.theta_e if x.theta_sup is None else x.theta_sup)[idx]
    tem = (x.theta_e if x.theta_em is None else x.theta_em)[idx]
    hve = np.maximum(x.H_ve[idx], H_VE_MIN)
    phi_ia, phi_st, phi_m = gain_split(p, x.phi_int[idx], x.phi_sol[idx])
    th_set, tc_set = x.theta_H_set[idx], x.theta_C_set[idx]

    cm = p.C_m / 3600.0
    h_ms, h_is, h_w, h_em = p.H_tr_ms, p.H_tr_is, p.H_tr_w, p.H_tr_em
    phi_10 = PHI_10 * p.floor_area_m2
    air_control = x.control == "air"

    m = len(te)
    out = {k: np.empty(m) for k in ("theta_air", "theta_s", "theta_m", "theta_m_t", "phi_hc")}
    theta_m_prev = theta_m0

    for t in range(m):
        h_tr_1 = 1.0 / (1.0 / hve[t] + 1.0 / h_is)
        h_tr_2 = h_tr_1 + h_w
        h_tr_3 = 1.0 / (1.0 / h_tr_2 + 1.0 / h_ms)
        den_m = cm + 0.5 * (h_tr_3 + h_em)

        def state(phi_hc: float):
            phi_mtot = (phi_m[t] + h_em * tem[t] + h_tr_3 * (phi_st[t] + h_w * te[t]
                        + h_tr_1 * ((phi_ia[t] + phi_hc) / hve[t] + tsup[t])) / h_tr_2)
            th_m_t = (theta_m_prev * (cm - 0.5 * (h_tr_3 + h_em)) + phi_mtot) / den_m
            th_m = 0.5 * (th_m_t + theta_m_prev)
            th_s = (h_ms * th_m + phi_st[t] + h_w * te[t]
                    + h_tr_1 * (tsup[t] + (phi_ia[t] + phi_hc) / hve[t])) / (h_ms + h_w + h_tr_1)
            th_air = (h_is * th_s + hve[t] * tsup[t] + phi_ia[t] + phi_hc) / (h_is + hve[t])
            return th_air, th_s, th_m, th_m_t

        # control (Annex C): free-floating first, then the power that reaches the setpoint
        s0 = state(0.0)
        c0 = s0[0] if air_control else 0.3 * s0[0] + 0.7 * s0[1]
        if th_set[t] <= c0 <= tc_set[t]:
            phi, s = 0.0, s0
        else:
            target = th_set[t] if c0 < th_set[t] else tc_set[t]
            s10 = state(phi_10)
            c10 = s10[0] if air_control else 0.3 * s10[0] + 0.7 * s10[1]
            phi_un = phi_10 * (target - c0) / (c10 - c0)
            phi = min(max(phi_un, -x.phi_C_max), x.phi_H_max)
            # temperatures are linear in phi
            f = phi / phi_10
            s = tuple(a + f * (b - a) for a, b in zip(s0, s10))

        out["theta_air"][t], out["theta_s"][t], out["theta_m"][t], out["theta_m_t"][t] = s
        out["phi_hc"][t] = phi
        theta_m_prev = s[3]

    keep = slice(m - n, m)
    th_m_prev_series = np.r_[theta_m0, out["theta_m_t"][:-1]][keep]
    res = pd.DataFrame({k: v[keep] for k, v in out.items()})
    res["theta_e"] = x.theta_e
    res["theta_op"] = 0.3 * res["theta_air"] + 0.7 * res["theta_s"]
    phi_hc = res["phi_hc"].to_numpy()
    res["Q_H_W"] = np.clip(phi_hc, 0, None)
    res["Q_C_W"] = np.clip(-phi_hc, 0, None)

    # heat balance (W, losses positive): gains + Q_H - Q_C = ventilation + transmission + storage
    hve_keep = np.maximum(x.H_ve, H_VE_MIN)
    res["gain_internal_W"] = x.phi_int
    res["gain_solar_W"] = x.phi_sol
    res["loss_ventilation_W"] = hve_keep * (res["theta_air"] - (x.theta_e if x.theta_sup is None else x.theta_sup))
    # the gain split sends a fraction H_tr_w / (9.1 A_t) of the non-air gains straight
    # out through the windows (it reaches no node); counted here as window loss
    direct = p.H_tr_w / (H_MS * p.A_t) * (0.5 * x.phi_int + x.phi_sol)
    res["loss_windows_W"] = h_w * (res["theta_s"] - x.theta_e) + direct
    res["loss_opaque_W"] = h_em * (res["theta_m"] - (x.theta_e if x.theta_em is None else x.theta_em))
    res["storage_W"] = p.C_m / 3600.0 * (res["theta_m_t"].to_numpy() - th_m_prev_series)
    return res.drop(columns=["theta_m_t", "phi_hc"])
