"""Web app: box builder and API (skipped without the app extras)."""

from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from fennec.app import box as bx  # noqa: E402
from fennec.app.server import app  # noqa: E402

EPW = str(Path(__file__).parents[1] / "examples" / "weather" / "USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw")
WID = "lib:USA_IL_Chicago-OHare.Intl.AP.725300_TMY3"
BASE = dict(latitude=41.98, longitude=-87.92, country="US")


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_box_geometry():
    b = bx.BoxInput(**BASE, epw_path=EPW, length_m=40, width_m=10, floors=4, floor_height_m=3.0,
                    wwr={"N": 0.5, "E": 0.0, "S": 0.25, "W": 0.0}, rotation_deg=10)
    p = bx.build(b)
    z = p.zones[0]
    s = {x.name: x for x in z.surfaces}
    assert z.net_floor_area_m2 == 1600 and z.volume_m3 == 4800
    assert s["wall_N"].area_m2 == 40 * 12 and s["wall_N"].window_area_m2 == pytest.approx(240)
    assert s["wall_S"].window_area_m2 == pytest.approx(120) and not s["wall_E"].windows
    assert s["wall_N"].azimuth_deg == 10 and s["wall_W"].azimuth_deg == 280
    assert s["slabs_top"].area_m2 == 1200 and z.ground_exposed_perimeter_m == 100


def test_box_hours_and_warmup():
    b = bx.BoxInput(**BASE, epw_path=EPW, hours=dict(weekday_start=6, weekday_end=20))
    u = bx.build(b).use_profiles[0]
    assert u.heating.weekday[6] == 1 and u.heating.weekday[20] == 0 and u.heating.sunday == [0.0] * 24
    assert u.ventilation.weekday[6] == 0                    # warm-up hour: outdoor air closed
    assert u.ventilation.weekday[10] == 1


def test_box_rejects_bad_input():
    with pytest.raises(ValueError):
        bx.BoxInput(**BASE, epw_path=EPW, wwr={"N": 0.95, "E": 0, "S": 0, "W": 0})
    with pytest.raises(ValueError):
        bx.BoxInput(**BASE, epw_path=EPW, heating_C=24, cooling_C=22)


def test_options_and_profile(client):
    o = client.get("/api/options").json()
    assert WID in [w["id"] for w in o["weather"]] and "CEA-CH" in o["libraries"]
    assert client.get("/api/profile/CEA-CH/OFFICE").status_code == 200
    assert client.get("/api/profile/CEA-CH/NOPE").status_code == 404


def test_run_and_downloads(client):
    r = client.post("/api/run", json=dict(weather_id=WID, box=BASE))
    assert r.status_code == 200
    j = r.json()
    assert j["sizing"]["heating_kW"] > 0 and len(j["monthly"]["Q_H_kWh"]) == 12
    hb = j["heat_balance_kWh"]
    gains = hb["gain_internal"] + hb["gain_solar"] + hb["Q_H"] - hb["Q_C"]
    assert gains == pytest.approx(hb["loss_ventilation"] + hb["loss_windows"] + hb["loss_opaque"] + hb["storage"], abs=5)
    assert client.post("/api/hourly.csv", json=dict(weather_id=WID, box=BASE)).text.startswith("time,T_ext_C")
    pj = client.post("/api/project.json", json=dict(weather_id=WID, box=BASE)).json()
    assert pj["weather"]["epw_path"].endswith(".epw") and "/" not in pj["weather"]["epw_path"]


def test_run_errors(client):
    assert client.post("/api/run", json=dict(weather_id="../../etc/passwd", box=BASE)).status_code == 404
    assert client.post("/api/run", json=dict(weather_id="up:" + "a" * 40, box=BASE)).status_code == 404
    r = client.post("/api/run", json=dict(weather_id=WID, box=dict(BASE, floors=0)))
    assert r.status_code == 422


def test_upload(client):
    assert client.post("/api/weather", files={"file": ("x.epw", b"not a weather file")}).status_code == 422
    with open(EPW, "rb") as f:
        r = client.post("/api/weather", files={"file": ("chicago.epw", f)})
    assert r.status_code == 200 and r.json()["id"].startswith("up:") and r.json()["country"] == "US"


def test_perimeter_core_geometry():
    b = bx.BoxInput(**BASE, epw_path=EPW, length_m=40, width_m=20, floors=2, zoning="perimeter_core",
                    perimeter_depth_m=5, infiltration_ach=0.2)
    p = bx.build(b)
    z = {x.name: x for x in p.zones}
    assert set(z) == {"perimeter_N", "perimeter_E", "perimeter_S", "perimeter_W", "core"}
    assert sum(x.net_floor_area_m2 for x in p.zones) == pytest.approx(40 * 20 * 2)
    assert z["core"].net_floor_area_m2 == pytest.approx(30 * 10 * 2)
    assert z["perimeter_N"].net_floor_area_m2 == pytest.approx(5 * 35 * 2)
    assert not any(s.boundary == "outdoors" and s.tilt_deg == 90 for s in z["core"].surfaces)
    assert z["core"].infiltration_ach == 0
    # infiltration on the whole volume is kept
    v = sum(x.infiltration_ach * x.volume_m3 for x in p.zones)
    assert v == pytest.approx(0.2 * 40 * 20 * 2 * b.floor_height_m, rel=1e-3)
    with pytest.raises(ValueError):
        bx.BoxInput(**BASE, epw_path=EPW, length_m=10, width_m=10, zoning="perimeter_core", perimeter_depth_m=5)


def test_perimeter_core_run(client):
    r = client.post("/api/run", json=dict(weather_id=WID, box=dict(BASE, zoning="perimeter_core", length_m=40, width_m=20)))
    assert r.status_code == 200
    j = r.json()
    assert len(j["zones"]) == 5
    north, south = (next(z for z in j["zones"] if z["name"] == n) for n in ("perimeter_N", "perimeter_S"))
    assert north["heating_kWh_m2"] > south["heating_kWh_m2"] and south["cooling_kWh_m2"] > north["cooling_kWh_m2"]


def test_station_search_and_nearest(client):
    hits = client.get("/api/stations", params={"q": "zurich"}).json()["stations"]
    assert hits and all(h["iso2"] == "CH" for h in hits[:3])
    near = client.get("/api/stations", params={"lat": 47.37, "lon": 8.54, "limit": 3}).json()["stations"]
    assert len(near) == 3 and near[0]["distance_km"] < 10
    assert client.post("/api/stations/NOT_A_STATION").status_code == 404


def test_station_fetch_from_archive(tmp_path, monkeypatch):
    import io
    import zipfile

    from fennec.app import stations
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.write(EPW, "CHE_ZH_Zurich.AP.066700_TMYx.2009-2023.epw")
        z.writestr("readme.txt", "x")
    monkeypatch.setattr(stations, "STATION_DIR", tmp_path)
    calls = []
    key = "CHE_ZH_Zurich.AP.066700_TMYx.2009-2023"
    p = stations.epw_path(key, download=lambda url: calls.append(url) or buf.getvalue())
    assert p.read_bytes().startswith(b"LOCATION") and calls[0].startswith("https://climate.onebuilding.org/")
    stations.epw_path(key, download=lambda url: pytest.fail("should use the cached file"))
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("x.txt", "no epw")
    with pytest.raises(ValueError):
        stations.epw_path("CHE_ZH_Zurich.Fluntern.066600_TMYx.2009-2023", download=lambda url: bad.getvalue())


def test_default_station_and_preload(tmp_path, monkeypatch, client):
    import shutil

    from fennec.app import server, stations
    monkeypatch.setattr(stations, "STATION_DIR", tmp_path)
    assert client.get("/api/options").json()["default_weather"].startswith("lib:")    # not cached: bundled file
    shutil.copy(EPW, tmp_path / f"{stations.DEFAULT_STATION}.epw")
    o = client.get("/api/options").json()
    assert o["default_weather"] == f"st:{stations.DEFAULT_STATION}" and o["weather"][0]["country"] == "CH"
    assert server.preload([stations.DEFAULT_STATION]) == 0                           # cached: no download
    assert server.preload(["NOT_A_STATION"]) == 1
