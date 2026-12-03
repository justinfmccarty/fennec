"""Building 59 (LBNL Wang Hall) check: FENNEC vs measured electricity.

Data: Luo et al. (2022), Dryad doi:10.7941/D1N33Q (CC0). Not stored in the
repository; pass the folder of the unpacked ``Bldg59_clean data``.

    python tools/b59_check.py "<.../Bldg59_clean data>" <work folder>

Scope (agreed): the area served by rooftop units 1-2 (meter ``hvac_S``),
1,630 m2, April-December 2019 (after the heat-pump change and the late-2018
operating change). Timestamps UTC -> PST (fixed UTC-8).

Choices, FENNEC check (assumptions marked):
* weather: site station, sensor 2 (sensor 1 reads ~2 K warm in sun);
  DNI/DHI by Erbs decomposition; pressure from 230 m elevation (assumed);
  wind not measured (2 m/s placeholder, unused by the loads).
* geometry (assumed): two floors of 815 m2, 25 m deep, 4.2 m floor to floor,
  long axis north-south (wings named north/south), facades E, W and S end,
  40 % glazing, roof on top, floors adiabatic.
* envelope (assumed): Title 24-2013 prescriptive fixed glazing U 2.04 W/m2K,
  SHGC 0.25; wall U 0.35, roof U 0.19 (white), fins 0.8, manual blinds.
* hvac_S zero readings are meter dropouts (fans ran throughout; with zeros
  dropped the cold-weather baseline matches the fan estimate from nameplate
  and measured speed). Hours with < 3 valid 15-min samples are dropped.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib

import fennec
from fennec import model as fm, profiles
from fennec.design_conditions import saturation_pressure_Pa

LAT, LON, ELEV, TZ = 37.876, -122.253, 230.0, -8.0
P0, P1 = "2019-04-01", "2019-12-31"
A = 1630.0
FL, DEPTH, H, WWR = A / 2, 25.0, 4.2, 0.40
LEN = FL / DEPTH
F = lambda f: (f - 32) / 1.8


def read(data: Path, name: str, cols=None) -> pd.DataFrame:
    x = pd.read_csv(data / name, usecols=(["date"] + cols) if cols else None)
    x["date"] = pd.to_datetime(x["date"], format="mixed") - pd.Timedelta(hours=8)
    return x.set_index("date").sort_index()


def weather_hourly(data: Path) -> pd.DataFrame:
    return read(data, "site_weather.csv").loc["2019"].resample("h", label="left", closed="left").mean()


def write_epw(path: Path, h: pd.DataFrame, temp_col: str, label: str) -> None:
    idx_mid = h.index + pd.Timedelta(minutes=30)
    sp = pvlib.solarposition.get_solarposition(idx_mid.tz_localize("Etc/GMT+8"), LAT, LON)
    z = sp["apparent_zenith"].to_numpy()
    ghi = h["solar_radiation_set_1"].clip(lower=0).to_numpy()
    er = pvlib.irradiance.erbs(ghi, z, idx_mid)
    dni = np.where(z < 88, np.nan_to_num(er["dni"]), 0.0).clip(0, 1100)
    dhi = np.where(z < 88, np.nan_to_num(er["dhi"]), ghi)
    t = h[temp_col].to_numpy()
    td = np.minimum(h["dew_point_temperature_set_1d"].to_numpy(), t)
    rh = np.clip(100 * saturation_pressure_Pa(td) / saturation_pressure_Pa(t), 1, 100)
    p = float(pvlib.atmosphere.alt2pres(ELEV))
    lines = [f"LOCATION,LBNL Building 59 site station,CA,USA,LBNL site data {label},999999,{LAT},{LON},{TZ},{ELEV}",
             "DESIGN CONDITIONS,0", "TYPICAL/EXTREME PERIODS,0", "GROUND TEMPERATURES,0",
             "HOLIDAYS/DAYLIGHT SAVINGS,No,0,0,0",
             f"COMMENTS 1,FENNEC tools/b59_check.py from Dryad doi:10.7941/D1N33Q site_weather.csv (CC0); UTC->PST; {label}",
             "COMMENTS 2,DNI/DHI from GHI by Erbs decomposition (pvlib); pressure from elevation; wind placeholder 2 m/s",
             "DATA PERIODS,1,1,Data,Tuesday, 1/ 1,12/31"]
    for i, ts in enumerate(h.index):
        lines.append(",".join(map(str, [ts.year, ts.month, ts.day, ts.hour + 1, 0, "?9?9?9?9E0?9?9?9?9?9?9?9?9?9?9?9?9?9?9?9*9*9?9?9?9",
                                        f"{t[i]:.1f}", f"{td[i]:.1f}", f"{rh[i]:.0f}", f"{p:.0f}", 9999, 9999, 9999,
                                        f"{ghi[i]:.0f}", f"{dni[i]:.0f}", f"{dhi[i]:.0f}", 999999, 999999, 999999, 9999,
                                        270, 2.0, 99, 99, 9999, 99999, 9, 999999999, 999, 0.999, 999, 99, 999, 999, 99])))
    path.write_text("\n".join(lines) + "\n")


def measured(data: Path):
    ele = read(data, "ele.csv")[["mels_S", "lig_S", "hvac_S", "hvac_N"]].loc[P0:P1]
    meas = ele.resample("h").mean()
    q = ele["hvac_S"].where(ele["hvac_S"] >= 0.05)            # zeros = dropouts
    hv = q.resample("h").mean().where(q.resample("h").count() >= 3)
    return ele, meas, hv


def daytype(s: pd.Series) -> pd.DataFrame:
    k = np.where(s.index.dayofweek < 5, "weekday", np.where(s.index.dayofweek == 5, "saturday", "sunday"))
    return s.groupby([k, s.index.hour]).mean().unstack(0)


def measured_use(data: Path, meas: pd.DataFrame) -> fm.UseProfile:
    oc = read(data, "occ.csv")
    o = oc.sum(axis=1).resample("h").mean()
    o = o[o.index.dayofweek < 5]
    prof = o.groupby(o.index.hour).mean()
    dm, dl = daytype(meas["mels_S"]), daytype(meas["lig_S"])

    def frac(dt):
        m = dt.to_numpy().max()
        return fm.DayProfile(**{k: list((dt[k] / m).round(3)) for k in ("weekday", "saturday", "sunday")})

    on = [1.0] * 24
    sat = [0.0] * 22 + [1.0, 1.0]
    return fm.UseProfile(
        name="B59-measured", source="Dryad doi:10.7941/D1N33Q: mels_S/lig_S Apr-Dec 2019, occ counts May 2018-Feb 2019",
        occupant_density_m2_per_person=round(A / prof.max(), 1), sensible_gain_W_per_person=70.0,
        lighting_W_m2=round(dl.to_numpy().max() * 1000 / A, 2), equipment_W_m2=round(dm.to_numpy().max() * 1000 / A, 2),
        occupancy=fm.DayProfile(weekday=list((prof / prof.max()).round(3)), saturday=[0.0] * 24, sunday=[0.0] * 24),
        lighting=frac(dl), equipment=frac(dm),
        heating=fm.DayProfile(weekday=on, saturday=sat, sunday=on),
        cooling=fm.DayProfile(weekday=on, saturday=sat, sunday=on),
        ventilation=fm.DayProfile(weekday=on, sunday=on))


def surfaces(rot=0.0, wwr=WWR, ext_shade=0.8):
    az = lambda a: (a + rot) % 360

    def wall(name, a, area):
        return dict(name=name, construction="curtain_wall_opaque", area_m2=round(area, 1), azimuth_deg=az(a), tilt_deg=90,
                    windows=[dict(construction="t24_2013_glazing", area_m2=round(wwr * area, 1), fixed_shading_factor=ext_shade,
                                  movable_shading=dict(g_value_with_shading=0.12, threshold_W_m2=300))])
    return [wall("wall_E", 90, LEN * 2 * H), wall("wall_W", 270, LEN * 2 * H), wall("wall_S", 180, DEPTH * 2 * H),
            dict(name="roof", construction="roof_white", area_m2=FL, tilt_deg=0),
            dict(name="floor_slabs", construction="raised_floor_slab", area_m2=A, tilt_deg=180, boundary="adiabatic"),
            dict(name="slab_soffit", construction="slab_soffit", area_m2=FL, tilt_deg=0, boundary="adiabatic")]


def project(variant: str, epw: str, use_meas: fm.UseProfile, rot=0.0, wwr=WWR, g=0.29, u_w=2.04, ext_shade=0.8) -> fm.Project:
    """Variants:
    blind             DOE MediumOffice loads/setpoints, dedicated outdoor air (FENNEC default system)
    blind_all_air     the same with the system type known (all-air VAV; supply 1 cfm/ft2, 13 C, 30 % minimum flow)
    informed          measured loads/setpoints, DOE outdoor air, dedicated outdoor air
    informed_all_air  measured loads/setpoints + measured RTU 1-2 operation (supply 26,800 cfm 24/7, 19 C,
                      design minimum outdoor air 2 x 5,000 cfm, fan power from nameplate at measured speed)
    """
    lp = profiles.get("DOE-90.1-2019", "MediumOffice")
    blind = variant.startswith("blind")
    use = lp.use_profile if blind else use_meas
    sp = lp.setpoints.model_dump() if blind else dict(control="air", heating_C=20.8, heating_setback_C=18.2,
                                                      cooling_C=22.9, cooling_setback_C=25.8)
    systems = dict(ventilation=dict(airflow_m3_h_m2=lp.ventilation_airflow_m3_h_m2, heat_recovery_efficiency=0.0),
                   heating=dict(type="heat_pump", source="water"), cooling=dict(type="chiller", sink="water"),
                   emitters=dict(heating="fan_coils", cooling="radiant"),
                   auxiliary=dict(heat_rejection_fraction=0.0))     # towers shared with NERSC, not on hvac_S
    if variant == "blind_all_air":
        systems["air"] = dict(type="all_air", supply_airflow_m3_h_m2=18.3, minimum_flow_fraction=0.3)
    if variant == "informed_all_air":
        systems["ventilation"] = dict(airflow_m3_h_m2=round(2 * 5000 * 1.699 / A, 2), heat_recovery_efficiency=0.0)
        systems["air"] = dict(type="all_air", supply_airflow_m3_h_m2=round(26798 * 1.699 / A, 2), supply_air_temperature_C=19.0,
                              minimum_flow_fraction=1.0, fan_operation="continuous", fan_W_per_m3_s=870.0)
    return fm.Project(
        name=f"b59_rtu12_{variant}", site=dict(latitude=LAT, longitude=LON, country="US", subdivision="CA"),
        weather=dict(epw_path=epw), run=dict(calendar_year=2019),
        opaque_constructions=[dict(name="curtain_wall_opaque", u_W_m2K=0.35, areal_heat_capacity_J_m2K=20000, solar_absorptance=0.5),
                              dict(name="roof_white", u_W_m2K=0.19, areal_heat_capacity_J_m2K=20000, solar_absorptance=0.2),
                              dict(name="raised_floor_slab", u_W_m2K=0.5, areal_heat_capacity_J_m2K=80000, solar_absorptance=0.6),
                              dict(name="slab_soffit", u_W_m2K=0.5, areal_heat_capacity_J_m2K=60000, solar_absorptance=0.6)],
        window_constructions=[dict(name="t24_2013_glazing", u_W_m2K=u_w, g_value=g, frame_fraction=0.15)],
        use_profiles=[use],
        zones=[dict(name="rtu12", net_floor_area_m2=A, volume_m3=A * 3.6, use_profile=use.name, setpoints=sp,
                    infiltration_ach=0.2, thermal_bridges_W_K=0, surfaces=surfaces(rot, wwr, ext_shade), systems=systems)])


def metrics(sim: pd.Series, obs: pd.Series) -> dict:
    d = pd.concat([sim.rename("s"), obs.rename("o")], axis=1).dropna()
    e = d.s - d.o
    n = len(d)
    return dict(n=n, sim_MWh=round(d.s.sum() / 1000, 1), obs_MWh=round(d.o.sum() / 1000, 1),
                NMBE_pct=round(100 * e.sum() / ((n - 1) * d.o.mean()), 1),
                CVRMSE_pct=round(100 * np.sqrt((e ** 2).sum() / (n - 1)) / d.o.mean(), 1), r=round(d.corr().iloc[0, 1], 2))


def main(data: Path, work: Path) -> pd.DataFrame:
    work.mkdir(parents=True, exist_ok=True)
    wh = weather_hourly(data)
    epw = work / "b59_2019_T2.epw"
    write_epw(epw, wh, "air_temp_set_2", "temperature sensor 2")
    _, meas, hv = measured(data)
    use = measured_use(data, meas)
    rows = []
    for v in ("blind", "blind_all_air", "informed", "informed_all_air"):
        hh = fennec.run(project(v, str(epw), use)).zones["rtu12"].loc[P0:P1]
        rows.append(dict(variant=v, target="hvac_S (cooling + fans)", **metrics(hh.E_cool_kWh + hh.E_fans_kWh, hv)))
        rows.append(dict(variant=v, target="mels_S", **metrics(hh.E_equip_kWh, meas.mels_S)))
        rows.append(dict(variant=v, target="lig_S", **metrics(hh.E_light_kWh, meas.lig_S)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print(main(Path(sys.argv[1]), Path(sys.argv[2])).to_string())
