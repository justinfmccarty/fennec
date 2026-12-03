"""Weather stations: the Climate.OneBuilding TMYx list (as used by boundary-conditions).

The index (``data/stations.csv.gz``, built by ``tools/import_onebuilding.py``)
holds one entry per station with its download URL. Files are fetched on first
use from climate.onebuilding.org, unzipped, checked and kept in
``FENNEC_STATION_DIR``. Only URLs from the index are ever requested.
"""

from __future__ import annotations

import csv
import gzip
import io
import math
import os
import tempfile
import threading
import urllib.request
import zipfile
from functools import lru_cache
from pathlib import Path

INDEX = Path(__file__).parent / "data" / "stations.csv.gz"
STATION_DIR = Path(os.environ.get("FENNEC_STATION_DIR", Path(tempfile.gettempdir()) / "fennec_stations"))
MAX_ZIP = 20 * 1024 * 1024
TIMEOUT_S = 60
SOURCE = "Climate.OneBuilding TMYx (climate.onebuilding.org)"
# the app opens on this station when its file is on the server (``fennec-app preload``)
DEFAULT_STATION = os.environ.get("FENNEC_DEFAULT_STATION", "CHE_ZH_Zurich.Fluntern.066600_TMYx.2009-2023")
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


@lru_cache(maxsize=1)
def index() -> dict[str, dict]:
    with gzip.open(INDEX, "rt", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["latitude"], r["longitude"] = float(r["latitude"]), float(r["longitude"])
        r["label"] = f"{r['name'].replace('.', ' ')}{', ' + r['state'] if r['state'] else ''} ({r['iso2'] or r['country']})"
    return {r["key"]: r for r in rows}


def public(r: dict, distance_km: float | None = None) -> dict:
    out = {k: r[k] for k in ("key", "label", "name", "country", "iso2", "state", "wmo", "period", "latitude",
                             "longitude", "elevation_m")}
    if distance_km is not None:
        out["distance_km"] = round(distance_km, 1)
    return out


def search(q: str, limit: int = 20) -> list[dict]:
    words = [w for w in q.lower().replace(",", " ").split() if w]
    if not words:
        return []
    hits = []
    for r in index().values():
        hay = f"{r['name']} {r['state']} {r['country']} {r['iso2']} {r['wmo']}".lower().replace(".", " ")
        if all(w in hay for w in words):
            # exact name-word matches first, then shorter names
            score = (0 if words[0] in r["name"].lower().replace(".", " ").split() else 1, len(r["name"]))
            hits.append((score, r))
    hits.sort(key=lambda x: x[0])
    return [public(r) for _, r in hits[:limit]]


def _km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def nearest(lat: float, lon: float, limit: int = 10) -> list[dict]:
    d = sorted(((_km(lat, lon, r["latitude"], r["longitude"]), r) for r in index().values()), key=lambda x: x[0])
    return [public(r, km) for km, r in d[:limit]]


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "FENNEC (ETH Zurich) weather fetch"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:     # noqa: S310 (URL from the index only)
        data = resp.read(MAX_ZIP + 1)
    if len(data) > MAX_ZIP:
        raise ValueError("station archive larger than 20 MB")
    return data


def epw_path(key: str, download=_download) -> Path:
    """Local EPW of a station, fetched on first use."""
    r = index().get(key)
    if r is None:
        raise KeyError(f"unknown station {key!r}")
    path = STATION_DIR / f"{key}.epw"
    if path.is_file():
        return path
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(key, threading.Lock())
    with lock:
        if path.is_file():
            return path
        raw = download(r["url"])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".epw") and "/" not in n.strip("/")]
            if not names:
                raise ValueError("no EPW file in the station archive")
            info = z.getinfo(names[0])
            if info.file_size > 10 * 1024 * 1024:
                raise ValueError("EPW in the archive is larger than 10 MB")
            epw = z.read(info)
        if not epw.startswith(b"LOCATION"):
            raise ValueError("the station archive does not hold a valid EPW file")
        STATION_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(epw)
        tmp.replace(path)
    return path


def cached(key: str) -> bool:
    return key in index() and (STATION_DIR / f"{key}.epw").is_file()
