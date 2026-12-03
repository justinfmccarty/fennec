# stations.csv.gz

Weather-station index of the FENNEC web app: 17,311 Climate.OneBuilding TMYx
stations, one entry per station (most recent period), with download URLs.

- Source: Climate.OneBuilding (https://climate.onebuilding.org), open data, via the
  station list of boundary-conditions (github.com/justinfmccarty/boundary-conditions,
  `backend/app/data/climate_one_building.csv`).
- Built by `tools/import_onebuilding.py` (adds ISO 3166 alpha-2 codes with pycountry).
- The EPW files themselves are not shipped; the app downloads them from
  climate.onebuilding.org on first use. Credit Climate.OneBuilding when you publish
  results based on them.
