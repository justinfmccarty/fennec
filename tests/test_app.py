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
