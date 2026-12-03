"""Build FENNEC's weather-station index from the Climate.OneBuilding list.

Source: the station list of the boundary-conditions app
(github.com/justinfmccarty/boundary-conditions, backend/app/data/climate_one_building.csv),
compiled from the Climate.OneBuilding regional location sheets (climate.onebuilding.org).
One entry per station: the most recent TMYx period (latest end year, then longest).

    python tools/import_onebuilding.py <climate_one_building.csv>
"""

import csv
import gzip
import re
import sys
from pathlib import Path

OUT = Path(__file__).parents[1] / "fennec" / "app" / "data" / "stations.csv.gz"
PERIOD = re.compile(r"(\d{4})-(\d{4})")
KEEP = ("key", "country", "iso2", "state", "name", "wmo", "period", "latitude", "longitude", "time_zone", "elevation_m", "url")


def iso2(alpha3: str) -> str:
    """ISO 3166 alpha-3 -> alpha-2 (pycountry, used at import time only); '' when unknown."""
    import pycountry
    c = pycountry.countries.get(alpha_3=alpha3.strip().upper())
    return c.alpha_2 if c else ""


def main(src: str) -> None:
    best: dict[tuple, tuple] = {}
    with open(src, encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            url = (r.get("URL") or "").strip()
            if not url.startswith("https://climate.onebuilding.org/") or not url.endswith(".zip"):
                continue
            key = url.rsplit("/", 1)[1][:-4]
            if not re.fullmatch(r"[A-Za-z0-9._+-]+", key):
                continue
            m = PERIOD.search(key)
            start, end = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
            try:
                lat, lon = float(r["Latitude (N+/S-)"]), float(r["Longitude (E+/W-)"])
            except (TypeError, ValueError):
                continue
            station = (r["Country"], r["State"], r["City/Station"], r["WMO"])
            rank = (end, end - start)
            row = dict(key=key, country=r["Country"], iso2=iso2(r["Country"]), state=r["State"] or "", name=r["City/Station"],
                       wmo=r["WMO"], period=f"{start}-{end}" if m else "", latitude=round(lat, 4),
                       longitude=round(lon, 4), time_zone=r["Time Zone (GMT +/-)"],
                       elevation_m=r["Elevation (m)"], url=url)
            if station not in best or rank > best[station][0]:
                best[station] = (rank, row)
    rows = sorted((v[1] for v in best.values()), key=lambda x: (x["country"], x["state"], x["name"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=KEEP)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} stations -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1])
