"""FENNEC web app: box building in, loads, energy and system sizes out.

    pip install "fennec[app]"
    fennec-app --host 127.0.0.1 --port 8000

Environment:
    FENNEC_WEATHER_DIR   folder of EPW files offered in the app (default: the repository's examples/weather)
    FENNEC_UPLOAD_DIR    where uploaded EPW files are kept (default: a temporary folder)
    FENNEC_STATION_DIR   where downloaded Climate.OneBuilding files are kept (default: a temporary folder)
    FENNEC_DEFAULT_STATION  station the app opens on when its file is cached (default: Zurich Fluntern)

    fennec-app preload [KEY ...]   download station files before teaching (default station if no KEY)
    FENNEC_MAX_UPLOAD_MB upload limit (default 6)
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, ValidationError

from .. import __version__, profiles
from ..design_conditions import from_epw
from ..run import METHOD, NOT_MODELLED, run
from ..weather import read_epw_raw
from . import stations
from .box import ASSUMPTIONS, ENVELOPE_PRESETS, MASS_CLASSES, BoxInput, build

STATIC = Path(__file__).parent / "static"
_REPO_WEATHER = Path(__file__).parents[2] / "examples" / "weather"
WEATHER_DIR = Path(os.environ.get("FENNEC_WEATHER_DIR", _REPO_WEATHER))
UPLOAD_DIR = Path(os.environ.get("FENNEC_UPLOAD_DIR", Path(tempfile.gettempdir()) / "fennec_uploads"))
MAX_UPLOAD = int(float(os.environ.get("FENNEC_MAX_UPLOAD_MB", "6")) * 1024 * 1024)

LIMITS = [
    "Heating in cold climates is overstated against EnergyPlus (DOE medium office, Denver: +79 % with outdoor air, "
    "VAV delivered heating +148 %); cooling there is 10-20 % low. Humid-climate cooling agrees within a few percent. "
    "Treat cold-climate heating as an upper estimate.",
    "One thermal mass node per zone; zones exchange no heat (perimeter/core zoning splits loads by orientation, "
    "it does not model heat flow between zones).",
]

# EPW country fields are free text; the common ISO 3166 alpha-3 codes and names map to alpha-2.
_COUNTRY = {"USA": "US", "CHE": "CH", "SWITZERLAND": "CH", "DEU": "DE", "GERMANY": "DE", "ITA": "IT", "ITALY": "IT",
            "FRA": "FR", "FRANCE": "FR", "AUT": "AT", "AUSTRIA": "AT", "GBR": "GB", "UK": "GB", "ESP": "ES",
            "SGP": "SG", "SINGAPORE": "SG", "CAN": "CA", "NLD": "NL", "BEL": "BE", "SWE": "SE", "NOR": "NO",
            "DNK": "DK", "FIN": "FI", "POL": "PL", "CZE": "CZ", "PRT": "PT", "JPN": "JP", "CHN": "CN", "IND": "IN",
            "AUS": "AU", "BRA": "BR", "MEX": "MX"}


def _country(raw: str) -> str | None:
    r = raw.strip().upper()
    if len(r) == 2 and r.isalpha():
        return r
    return _COUNTRY.get(r)


def _epw_meta(path: Path, wid: str, source: str) -> dict:
    loc, data = read_epw_raw(path)
    t = data["dry_bulb_C"]
    return dict(id=wid, source=source, city=loc.city, country_raw=loc.country, country=_country(loc.country),
                latitude=loc.latitude, longitude=loc.longitude, elevation_m=loc.elevation_m,
                mean_C=round(float(t.mean()), 1), min_C=round(float(t.min()), 1), max_C=round(float(t.max()), 1))


def _bundled() -> dict[str, Path]:
    if not WEATHER_DIR.is_dir():
        return {}
    return {f"lib:{p.stem}": p for p in sorted(WEATHER_DIR.glob("*.epw"))}


def _resolve(wid: str) -> Path:
    """Weather id -> file, only inside the two allowed folders."""
    if wid.startswith("lib:"):
        p = _bundled().get(wid)
    elif wid.startswith("up:") and wid[3:].isalnum() and len(wid) == 3 + 40:
        p = UPLOAD_DIR / f"{wid[3:]}.epw"
    elif wid.startswith("st:"):
        p = _station(wid[3:])
    else:
        p = None
    if p is None or not p.is_file():
        raise HTTPException(404, f"unknown weather file {wid!r}; upload it again")
    return p


def _station(key: str) -> Path:
    try:
        return stations.epw_path(key)
    except KeyError:
        raise HTTPException(404, f"unknown station {key!r}") from None
    except Exception as e:      # network or archive problems
        raise HTTPException(502, f"could not get the weather file from Climate.OneBuilding: {e}") from None


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    weather_id: str
    box: dict


# small result cache: the same inputs give the same results
_CACHE: OrderedDict[str, dict] = OrderedDict()
_LOCK = threading.Lock()


def _box(req: RunRequest) -> BoxInput:
    path = _resolve(req.weather_id)
    try:
        return BoxInput.model_validate({**req.box, "epw_path": str(path)})
    except ValidationError as e:
        raise HTTPException(422, _errors(e)) from None


def _errors(e: ValidationError) -> list[str]:
    return [f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" if err["loc"] else err["msg"] for err in e.errors()]


def _duration(series: np.ndarray, n: int = 120) -> list[float]:
    s = np.sort(series)[::-1]
    idx = np.unique(np.r_[np.linspace(0, len(s) - 1, n).astype(int), np.arange(min(24, len(s)))])
    return [[int(i), round(float(s[i]), 2)] for i in idx]


def results_payload(b: BoxInput) -> dict:
    project = build(b)
    res = run(project)
    s = res.summary()
    h = res.hourly
    a = res.floor_area_m2
    monthly = res.monthly.round(1)
    hb = res.heat_balance(freq="year").iloc[0]
    zinfo = next(iter(s["zones"].values()))
    dc = from_epw(project.weather.epw_path)
    sizing = None
    if res.sizing is not None:
        zs = list(res.sizing.zones.values())
        sizing = dict(heating_kW=round(sum(z.heating_W for z in zs) / 1000, 1),
                      cooling_kW=round(sum((z.cooling_W or 0) for z in zs) / 1000, 1),
                      heating_design_load_kW=round(sum(z.heating_design_load_W for z in zs) / 1000, 1),
                      heating_design_temperature_C=round(zs[0].heating_design_temperature_C, 1),
                      heating_limited_by=sorted({z.heating_limited_by for z in zs}),
                      unmet_hours_heating=int(max(z.unmet_hours_heating for z in zs)),
                      unmet_hours_cooling=int(max(z.unmet_hours_cooling for z in zs)))
    zone_rows = []
    for zone in project.zones:
        t, info = res.zones[zone.name], s["zones"][zone.name]
        za = zone.net_floor_area_m2
        zone_rows.append(dict(name=zone.name, area_m2=round(za, 1),
                              heating_kWh_m2=round(float(t["Q_H_sys_kWh"].sum()) / za, 1),
                              cooling_kWh_m2=round(float(t["Q_C_sys_kWh"].sum()) / za, 1),
                              heating_W_m2=round(info["capacity_W"]["heating"] / za, 1),
                              cooling_W_m2=round(info["capacity_W"]["cooling"] / za, 1),
                              unmet_hours_heating=info["unmet_hours_heating"],
                              unmet_hours_cooling=info["unmet_hours_cooling"],
                              overheating_hours=info["overheating_hours_operative"]))
    plant = {k: round(sum(i["plant_load_W"][k] for i in s["zones"].values()) / 1000, 1)
             for k in ("heating", "cooling", "dhw")}
    eff = {}
    for kind, q, e, f in (("heating", "Q_H_sys_kWh", "E_heat_kWh", "F_heat_kWh"), ("cooling", "Q_C_sys_kWh", "E_cool_kWh", "F_cool_kWh")):
        final = float(h[e].sum() + h[f].sum()) if f in h else float(h[e].sum())
        eff[kind] = float(h[q].sum()) / final if final > 0 else None
    over = sum(i["overheating_hours_operative"] for i in s["zones"].values())
    return {
        "version": __version__,
        "method": METHOD,
        "floor_area_m2": a,
        "kpi": {
            "heating_need_kWh_m2": round(s["heating_need_kWh_m2"], 1),
            "cooling_need_kWh_m2": round(s["cooling_need_kWh_m2"], 1),
            "latent_cooling_kWh_m2": round(s["latent_cooling_kWh_m2"], 1),
            "heating_plant_kWh_m2": round(s["heating_plant_kWh_m2"], 1),
            "cooling_plant_kWh_m2": round(s["cooling_plant_kWh_m2"], 1),
            "dhw_kWh_m2": round(s["dhw_kWh_m2"], 1),
            "electricity_kWh_m2": round(s["electricity_kWh_m2"], 1),
            "peak_heating_W_m2": round(1000 * float(h["Q_H_sys_kWh"].max()) / a, 1),
            "peak_cooling_W_m2": round(1000 * float(h["Q_C_sys_kWh"].max()) / a, 1),
            "peak_electricity_W_m2": round(1000 * s["peak_electricity_kW"] / a, 1),
            # the sizing limit applies per zone: report the worst zone
            "unmet_hours_heating": max(z["unmet_hours_heating"] for z in zone_rows),
            "unmet_hours_cooling": max(z["unmet_hours_cooling"] for z in zone_rows),
            "overheating_hours_operative": over if len(project.zones) == 1 else max(z["overheating_hours"] for z in zone_rows),
            "seasonal_heating_efficiency": eff["heating"],
            "seasonal_cooling_efficiency": eff["cooling"],
        },
        "electricity_kWh": {k: round(v, 0) for k, v in s["electricity_kWh"].items() if k != "total"},
        "final_energy_kWh": {k: round(v, 0) for k, v in s["final_energy_kWh"].items()},
        "monthly": {"month": list(range(1, 13)), **{c: monthly[c].tolist() for c in monthly.columns}},
        "heat_balance_kWh": {k.removesuffix("_kWh"): round(float(v), 0) for k, v in hb.items()},
        "duration_kW": {"heating": _duration(h["Q_H_sys_kWh"].to_numpy()),
                        "cooling": _duration(h["Q_C_sys_kWh"].to_numpy())},
        "sizing": sizing,
        "plant_load_kW": plant,
        "zones": zone_rows,
        "design_conditions": {"heating_99_6_C": round(dc.heating_99_6.dry_bulb_C, 1),
                              "cooling_0_4_C": round(dc.cooling_0_4.dry_bulb_C, 1)},
        "systems": {k: zinfo[k] for k in ("heating_system", "cooling_system", "air_system", "emitters")},
        "not_modelled": NOT_MODELLED,
        "limits": LIMITS,
        "assumptions": ASSUMPTIONS,
        "notes": sorted({n for i in s["zones"].values() for n in i["notes"]}),
    }


def _cached(b: BoxInput) -> dict:
    key = hashlib.sha1(b.model_dump_json().encode()).hexdigest()
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    out = results_payload(b)
    with _LOCK:
        _CACHE[key] = out
        while len(_CACHE) > 64:
            _CACHE.popitem(last=False)
    return out


app = FastAPI(title="FENNEC", version=__version__, docs_url="/api/docs", redoc_url=None)


@app.get("/api/options")
def options() -> dict:
    weather = []
    for wid, p in _bundled().items():
        try:
            weather.append(_epw_meta(p, wid, p.name))
        except Exception:      # a broken file in the folder should not break the app
            continue
    if stations.cached(stations.DEFAULT_STATION):
        try:
            weather.insert(0, station_fetch(stations.DEFAULT_STATION))
        except HTTPException:
            pass
    libs = {lib: types for lib, types in profiles.available().items()}
    return {
        "version": __version__,
        "method": METHOD,
        "weather": weather,
        "default_weather": f"st:{stations.DEFAULT_STATION}" if stations.cached(stations.DEFAULT_STATION) else
                           (weather[0]["id"] if weather else None),
        "libraries": libs,
        "envelope_presets": ENVELOPE_PRESETS,
        "mass_classes": {k: {"walls_roof": v[0], "slabs": v[1]} for k, v in MASS_CLASSES.items()},
        "defaults": json.loads(BoxInput(latitude=0, longitude=0, country="CH", epw_path="-").model_dump_json()),
        "assumptions": ASSUMPTIONS,
        "not_modelled": NOT_MODELLED,
        "limits": LIMITS,
    }


@app.get("/api/stations")
def station_search(q: str = "", lat: float | None = None, lon: float | None = None, limit: int = 15) -> dict:
    """Search the Climate.OneBuilding stations by name, or list the nearest to lat/lon."""
    limit = max(1, min(limit, 50))
    if lat is not None and lon is not None:
        return {"stations": stations.nearest(lat, lon, limit), "source": stations.SOURCE}
    return {"stations": stations.search(q, limit), "source": stations.SOURCE}


@app.post("/api/stations/{key}")
def station_fetch(key: str) -> dict:
    """Fetch a station's EPW (cached) and return it as a weather option."""
    path = _station(key)
    r = stations.index()[key]
    meta = _epw_meta(path, f"st:{key}", f"{stations.SOURCE}, TMYx {r['period']}")
    meta.update(city=r["label"], country=r["iso2"] or meta["country"],
                subdivision=r["state"] if r["iso2"] == "CH" and len(r["state"]) == 2 else None)
    return meta


@app.get("/api/profile/{library}/{use_type}")
def profile(library: str, use_type: str) -> dict:
    try:
        lp = profiles.get(library, use_type)
    except KeyError as e:
        raise HTTPException(404, str(e)) from None
    u = lp.use_profile
    return {"name": u.name, "source": u.source, "occupant_density_m2_per_person": u.occupant_density_m2_per_person,
            "lighting_W_m2": u.lighting_W_m2, "equipment_W_m2": u.equipment_W_m2,
            "ventilation_m3_h_m2": lp.ventilation_airflow_m3_h_m2, "dhw_L_per_person_day": lp.dhw_L_per_person_day,
            "setpoints": lp.setpoints.model_dump(),
            "schedules": {k: getattr(u, k).model_dump() for k in ("occupancy", "heating", "ventilation")}}


@app.post("/api/weather")
async def upload_weather(file: UploadFile = File(...)) -> dict:
    raw = await file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, f"weather file larger than {MAX_UPLOAD // (1024 * 1024)} MB")
    if not raw.startswith(b"LOCATION"):
        raise HTTPException(422, "not an EPW file (first line must start with LOCATION)")
    digest = hashlib.sha1(raw).hexdigest()
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / f"{digest}.epw"
    if not path.exists():
        tmp = path.with_suffix(".part")
        tmp.write_bytes(raw)
        try:
            _, data = read_epw_raw(tmp)
            if len(data) not in (8760, 8784):
                raise ValueError(f"{len(data)} hourly rows (need 8760 or 8784)")
        except Exception as e:
            tmp.unlink(missing_ok=True)
            raise HTTPException(422, f"could not read the EPW file: {e}") from None
        tmp.replace(path)
    return _epw_meta(path, f"up:{digest}", file.filename or "upload.epw")


@app.post("/api/run")
def run_box(req: RunRequest) -> dict:
    b = _box(req)
    try:
        return _cached(b)
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, _errors(e) if isinstance(e, ValidationError) else [str(e)]) from None


@app.post("/api/project.json")
def project_json(req: RunRequest) -> Response:
    """The full FENNEC input model of the box (for Python or for editing)."""
    b = _box(req)
    p = build(b).model_dump(mode="json")
    p["weather"]["epw_path"] = Path(p["weather"]["epw_path"]).name
    return JSONResponse(p, headers={"Content-Disposition": f'attachment; filename="{b.name}.json"'})


@app.post("/api/hourly.csv")
def hourly_csv(req: RunRequest) -> Response:
    b = _box(req)
    res = run(build(b))
    buf = io.StringIO()
    res.hourly.round(3).to_csv(buf)
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{b.name}_hourly.csv"'})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def preload(keys: list[str]) -> int:
    """Download station EPW files into FENNEC_STATION_DIR; returns the number of failures."""
    failed = 0
    for key in keys or [stations.DEFAULT_STATION]:
        try:
            print(f"{key}: {stations.epw_path(key)}")
        except Exception as e:
            failed += 1
            print(f"{key}: FAILED ({e})")
    return failed


def main(argv: list[str] | None = None) -> None:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["preload"]:
        sys.exit(1 if preload(argv[1:]) else 0)
    ap = argparse.ArgumentParser(description="FENNEC web app (or: fennec-app preload [STATION_KEY ...])")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--workers", type=int, default=1)
    a = ap.parse_args(argv)
    import uvicorn
    uvicorn.run("fennec.app.server:app", host=a.host, port=a.port, workers=a.workers, proxy_headers=True)


if __name__ == "__main__":
    main()
