# Running the FENNEC web app on a Linux server (ETH)

The app is one Python process (FastAPI + uvicorn) behind the server's web
server (nginx or Apache) as a reverse proxy. A run takes about 0.5–1.5 s of
CPU; uvicorn workers run in parallel, so use one worker per CPU core you can
spare. The app stores nothing but uploaded weather files.

## 1. Install

```bash
sudo useradd --system --home /srv/fennec --shell /usr/sbin/nologin fennec
sudo mkdir -p /srv/fennec/{weather,uploads,stations} && sudo chown -R fennec: /srv/fennec
sudo -u fennec python3.12 -m venv /srv/fennec/venv
sudo -u fennec /srv/fennec/venv/bin/pip install "fennec[app] @ git+https://github.com/justinfmccarty/fennec"
# weather files offered in the app (any EPW files)
sudo -u fennec cp examples/weather/*.epw /srv/fennec/weather/
```

## 2. Service (systemd)

`/etc/systemd/system/fennec.service`:

```ini
[Unit]
Description=FENNEC web app
After=network.target

[Service]
User=fennec
Environment=FENNEC_WEATHER_DIR=/srv/fennec/weather
Environment=FENNEC_UPLOAD_DIR=/srv/fennec/uploads
Environment=FENNEC_STATION_DIR=/srv/fennec/stations
Environment=FENNEC_MAX_UPLOAD_MB=6
ExecStart=/srv/fennec/venv/bin/fennec-app --host 127.0.0.1 --port 8000 --workers 4
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/srv/fennec/uploads /srv/fennec/stations
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now fennec
curl -s http://127.0.0.1:8000/api/options | head -c 200
```

## 3. Reverse proxy (nginx)

At the site root or under a path (all links in the app are relative, so a
prefix such as `/fennec/` works):

```nginx
location /fennec/ {
    proxy_pass http://127.0.0.1:8000/;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 60s;
    client_max_body_size 8m;          # EPW uploads (app limit: FENNEC_MAX_UPLOAD_MB)
}
```

## 4. Weather stations

The station search covers the Climate.OneBuilding TMYx list (17,311 stations,
the list used by boundary-conditions; index built by `tools/import_onebuilding.py`).
The server downloads a station's ZIP from `https://climate.onebuilding.org/` the
first time someone picks it and keeps the EPW in `FENNEC_STATION_DIR`. The
server therefore needs outbound HTTPS to `climate.onebuilding.org` (ask ETH ID if
the host's firewall blocks it). Only URLs from the index are ever requested.
The app opens on Zurich Fluntern (`FENNEC_DEFAULT_STATION`) when that file is
cached; preload it, and any others a course needs, once after installing:

```bash
sudo -u fennec env FENNEC_STATION_DIR=/srv/fennec/stations /srv/fennec/venv/bin/fennec-app preload
sudo -u fennec env FENNEC_STATION_DIR=/srv/fennec/stations /srv/fennec/venv/bin/fennec-app preload \
    CHE_BL_Basel.Binningen.066010_TMYx.2009-2023 CHE_TI_Lugano.067700_TMYx.2009-2023
```

Keys are as in the index (search in the app, or `zcat stations.csv.gz | grep -i basel`).
Without network, copy `<key>.epw` files into the folder by hand.

## 5. Housekeeping

- Uploaded EPW files are named by their SHA-1 and reused; remove old ones with a
  cron job, e.g. `find /srv/fennec/uploads -name '*.epw' -mtime +30 -delete`.
- Update: `pip install -U` in the venv, then `systemctl restart fennec`.
- The API is documented at `<app>/api/docs`.
- The app has no user accounts and keeps no results; put it behind ETH login
  (e.g. Shibboleth on the proxy) if access should be limited.
