#!/usr/bin/env python3
"""
On-request JSON data service for the 850 mb temperature charts: the data
side of the live WM-6 ensemble charts (see widget.html, which draws them in
the visitor's browser with Chart.js).

Replaces the every-3-hours cron job in 850-700-temp-chart/deploy/
(publish_charts.py), which fetched and rendered nine matplotlib PNGs eight
times a day whether or not anyone was looking. Now nothing runs until
someone opens the page: the first request for a city after its copy has
expired triggers one WindBorne download; everyone else in the meantime is
served from memory. No visitors, no work.

    GET /api/wm6/850?loc=<slug>   one city's forecast + climatology
                                  (default: the first city, Tri-Cities)
    GET /api/wm6/health           "ok" -- for a quick liveness check

The response has the city's label and coordinates, the WM-6 init time,
the forecast times (epoch seconds) with the ensemble mean and the
p01/p10/p25/p75/p90/p99 percentiles, and the 1991-2020 climatology at each
of those times (°C, rounded to 0.1), plus the list of cities for the
page's buttons.

Runs: WM-6 runs hourly, each ready around HH:50. Only the 00, 03, 06, ...
21z runs are served: the server asks WindBorne for the newest of those by
its initialization_time, so a 22z or 23z run is never shown. A city's copy
is kept until the next 3-hourly window opens (00:50, 03:50, ... 21:50 UTC),
so WindBorne is asked at most eight times a day per city, and only for
cities someone looks at. If the window's run isn't out yet at :50, the
previous 3-hourly run is served and the new one tried again every
RUN_RETRY_SECONDS until it is.
The response's Cache-Control max-age is the time left on that copy, so
nginx's proxy_cache and browsers reuse it for exactly as long. Concurrent
requests for one city share a single fetch (per-city lock). If WindBorne
fails and an older copy exists, the older copy is served with "stale": true
(and retried after 5 minutes) rather than an error.

Climatology is NCEP/NCAR Reanalysis 1's 1991-2020 6-hourly long-term mean
at the nearest 2.5° grid point, smoothed with the same annual + semiannual
+ diurnal + semidiurnal harmonic fit as 850-700-temp-chart/build_chart.py.
It never changes, so each city's raw series is read from
850-700-temp-chart/deploy/climatology/<slug>.json (already seeded on the
droplet by seed_climatology.py) or, failing that, fetched once from NOAA
PSL and kept in $STATE_DIRECTORY/climatology/.

Configuration, from the environment (deploy/850mb-live-charts.service
reads it from .env next to this file):
    WB_API_KEY          required -- https://app.windbornesystems.com/api_tokens
    CLIMATOLOGY_DIR     optional -- where the seeded <slug>.json files are
    LISTEN_HOST/PORT    default 127.0.0.1:8096 (nginx proxies to it)
    WB_BASE_URL, PSL_BASE_URL
                        only for testing against a stand-in server

Standard library only, so it runs on the droplet's system python3 with no
virtualenv.
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WB_BASE_URL = os.environ.get("WB_BASE_URL", "https://api.windbornesystems.com")
WB_PATH = "/forecasts/v1/wm-6/point_forecast/interpolated"
PSL_BASE_URL = os.environ.get(
    "PSL_BASE_URL",
    "https://psl.noaa.gov/thredds/dodsC/Datasets/ncep.reanalysis.derived/pressure/air.4Xday.ltm.1991-2020.nc")
CLIMATOLOGY_DIR = os.environ.get(
    "CLIMATOLOGY_DIR", os.path.join(os.path.dirname(HERE), "850-700-temp-chart", "deploy", "climatology"))
STATE_DIR = os.environ.get("STATE_DIRECTORY") or os.path.join(HERE, "state")

PRESSURE_LEVEL = 850
MAX_FORECAST_HOUR = 360          # WM-6 ensemble runs out to 15 days
REFRESH_EVERY_HOURS = 3          # copies expire at 00:50, 03:50, ... UTC
REFRESH_MINUTE = 50
STALE_RETRY_SECONDS = 300
RUN_RETRY_SECONDS = 300          # window's run not out yet: ask again this soon
UPSTREAM_TIMEOUT = 60
USER_AGENT = "ingalls-weather-850mb-live-charts/1.0"
CLIMO_PERIOD = "1991-2020"

# Same points as 850-700-temp-chart/deploy/publish_charts.py, so the
# climatology files seeded for that job are reused as-is.
LOCATIONS = [
    {"slug": "tricities", "station": "KPSC", "label": "Pasco, WA", "short": "Tri-Cities", "lat": 46.2647, "lon": -119.1189},
    {"slug": "hermiston", "station": "KHRI", "label": "Hermiston, OR", "short": "Hermiston", "lat": 45.82583, "lon": -119.26111},
    {"slug": "portland", "station": "KPDX", "label": "Portland, OR", "short": "Portland", "lat": 45.59578, "lon": -122.60917},
    {"slug": "seattle", "station": "KSEA", "label": "Seattle, WA", "short": "Seattle", "lat": 47.4502, "lon": -122.3088},
    {"slug": "spokane", "station": "KGEG", "label": "Spokane, WA", "short": "Spokane", "lat": 47.6199, "lon": -117.5339},
    {"slug": "eugene", "station": "KEUG", "label": "Eugene, OR", "short": "Eugene", "lat": 44.1246, "lon": -123.2120},
    {"slug": "bellingham", "station": "KBLI", "label": "Bellingham, WA", "short": "Bellingham", "lat": 48.7928, "lon": -122.5375},
    {"slug": "bend", "station": "Bend", "label": "Bend, OR", "short": "Bend", "lat": 44.0582, "lon": -121.3153},
    {"slug": "princegeorge", "station": "CYXS", "label": "Prince George, BC", "short": "Prince George", "lat": 53.8894, "lon": -122.6786},
]
BY_SLUG = {loc["slug"]: loc for loc in LOCATIONS}
PERCENTILES = ["p01", "p10", "p25", "p75", "p90", "p99"]

# Harmonic smoothing of the raw 6-hourly climatology, as in build_chart.py.
SEASONAL_HARMONICS = 2
DIURNAL_HARMONICS = 2

# NCEP/NCAR Reanalysis 1 grid and levels (fetch_climatology.py)
PSL_LEVELS = [1000, 925, 850, 700, 600, 500, 400, 300, 250, 200, 150, 100, 70, 50, 30, 20, 10]
PSL_STEPS = 1460  # 365 days x 4 a day, non-leap reference year
PSL_VALUE_RE = re.compile(r"\[(\d+)\]\[0\]\[0\],\s*(-?[\d.]+)")


def log(msg):
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}", flush=True)


class UpstreamError(Exception):
    pass


def http_get(url, params=None, headers=None):
    """GET url and return the body. Errors are raised as UpstreamError with
    the query string left out of the message."""
    full = url + ("?" + urllib.parse.urlencode(params) if params else "")
    # Python's default "Python-urllib/3.x" User-Agent is refused by some
    # APIs (HTTP 403), so name the client.
    req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise UpstreamError(f"{url} returned HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise UpstreamError(f"{url} unreachable ({type(e).__name__})") from None


# ---------- climatology ----------

def _design_row(t):
    w_season, w_day = 2 * math.pi / 365.25, 2 * math.pi
    row = [1.0]
    for k in range(1, SEASONAL_HARMONICS + 1):
        row += [math.cos(k * w_season * t), math.sin(k * w_season * t)]
    for k in range(1, DIURNAL_HARMONICS + 1):
        row += [math.cos(k * w_day * t), math.sin(k * w_day * t)]
    return row


def fit_harmonics(t_days, values):
    """Least-squares harmonic fit (normal equations, Gauss-Jordan): the
    standard-library twin of build_chart.py's fit_climatology_harmonics."""
    n = 1 + 2 * (SEASONAL_HARMONICS + DIURNAL_HARMONICS)
    ata = [[0.0] * n for _ in range(n)]
    aty = [0.0] * n
    for t, y in zip(t_days, values):
        row = _design_row(t)
        for i in range(n):
            aty[i] += row[i] * y
            for j in range(n):
                ata[i][j] += row[i] * row[j]
    # At 6-hourly sampling the semidiurnal sine is zero at every point, so
    # its column is empty. numpy's lstsq (build_chart.py) gives it a zero
    # coefficient; a tiny ridge term does the same here.
    for i in range(n):
        ata[i][i] += 1e-9 * len(values)
    m = [ata[i] + [aty[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        p = m[col][col]
        m[col] = [v / p for v in m[col]]
        for r in range(n):
            if r != col and m[r][col]:
                f = m[r][col]
                m[r] = [a - f * b for a, b in zip(m[r], m[col])]
    return [m[i][n] for i in range(n)]


def eval_harmonics(coeffs, dt):
    t = (dt.timetuple().tm_yday - 1) + dt.hour / 24 + dt.minute / 1440
    return sum(c * x for c, x in zip(coeffs, _design_row(t)))


def fetch_psl_series(lat, lon, level):
    """The 1460-point 6-hourly long-term mean at the nearest grid point
    (fetch_climatology.py's request), in °C."""
    lat_idx = max(0, min(72, round((lat - 90) / -2.5)))
    lon_idx = max(0, min(143, round((lon % 360) / 2.5)))
    lev_idx = min(range(len(PSL_LEVELS)), key=lambda i: abs(PSL_LEVELS[i] - level))
    url = (f"{PSL_BASE_URL}.ascii?air[0:1:{PSL_STEPS - 1}][{lev_idx}:1:{lev_idx}]"
           f"[{lat_idx}:1:{lat_idx}][{lon_idx}:1:{lon_idx}]")
    values = [float(v) - 273.15 for _, v in PSL_VALUE_RE.findall(http_get(url))]
    if len(values) != PSL_STEPS:
        raise UpstreamError(f"PSL returned {len(values)} climatology points, expected {PSL_STEPS}")
    return {"period": CLIMO_PERIOD, "level": PSL_LEVELS[lev_idx],
            "t_days": [i * 6 / 24 for i in range(PSL_STEPS)], "mean_c": [round(v, 3) for v in values]}


class Climatology:
    def __init__(self):
        self._coeffs = {}
        self._lock = threading.Lock()

    def coeffs(self, loc):
        with self._lock:
            if loc["slug"] in self._coeffs:
                return self._coeffs[loc["slug"]]
            data = None
            for d in (CLIMATOLOGY_DIR, os.path.join(STATE_DIR, "climatology")):
                path = os.path.join(d, f"{loc['slug']}.json")
                if os.path.exists(path):
                    with open(path) as f:
                        data = json.load(f)
                    break
            if data is None:
                log(f"climatology: fetching {loc['slug']} from NOAA PSL (one time)")
                data = fetch_psl_series(loc["lat"], loc["lon"], PRESSURE_LEVEL)
                out_dir = os.path.join(STATE_DIR, "climatology")
                os.makedirs(out_dir, exist_ok=True)
                tmp = os.path.join(out_dir, f".{loc['slug']}.json.tmp")
                with open(tmp, "w") as f:
                    json.dump(data, f)
                os.replace(tmp, os.path.join(out_dir, f"{loc['slug']}.json"))
            c = fit_harmonics(data["t_days"], data["mean_c"])
            self._coeffs[loc["slug"]] = c
            return c


# ---------- forecast cache ----------

def window_run(now):
    """The 3-hourly run (00, 03, ... 21z) whose window holds now: the 21z
run from 21:50 to 00:50, the 00z run from 00:50 to 03:50, and so on."""
    t = now - timedelta(minutes=REFRESH_MINUTE)
    return t.replace(hour=t.hour - t.hour % REFRESH_EVERY_HOURS, minute=0, second=0, microsecond=0)


def iso_z(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def next_refresh(now):
    """The next 00:50 / 03:50 / ... 21:50 UTC after now."""
    base = now.replace(minute=REFRESH_MINUTE, second=0, microsecond=0)
    base = base.replace(hour=base.hour - base.hour % REFRESH_EVERY_HOURS)
    while base <= now:
        base += timedelta(hours=REFRESH_EVERY_HOURS)
    return base


def r1(x):
    return None if x is None else round(x, 1)


class ForecastCache:
    def __init__(self, api_key):
        self.api_key = api_key
        self.climo = Climatology()
        self._entries = {}
        self._locks = {loc["slug"]: threading.Lock() for loc in LOCATIONS}

    @staticmethod
    def _remaining(entry):
        return (entry["expires"] - datetime.now(timezone.utc)).total_seconds()

    def _fetch_run(self, loc, now):
        """The window's 3-hourly run, or the one before it if that isn't out
        yet. Returns (payload, True if it is the window's own run)."""
        run = window_run(now)
        try:
            return self._fetch(loc, run), True
        except UpstreamError as e:
            log(f"{loc['slug']}: {iso_z(run)} run not available yet ({e}) -- trying {iso_z(run - timedelta(hours=REFRESH_EVERY_HOURS))}")
            return self._fetch(loc, run - timedelta(hours=REFRESH_EVERY_HOURS)), False

    def _fetch(self, loc, run):
        body = http_get(WB_BASE_URL + WB_PATH, {
            "coordinates": f"{loc['lat']},{loc['lon']}",
            "variable": "temperature",
            "level": PRESSURE_LEVEL,
            "include_distribution": "true",
            "max_forecast_hour": MAX_FORECAST_HOUR,
            "initialization_time": iso_z(run),
        }, {"Authorization": f"Bearer {self.api_key}"})
        try:
            data = json.loads(body)
            points = data["forecasts"][0]
            init = data["initialization_time"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise UpstreamError("WindBorne returned an unexpected response") from None
        got = datetime.fromisoformat(init.replace("Z", "+00:00"))
        if got != run:
            raise UpstreamError(f"asked for the {iso_z(run)} run, got {init}")
        if not points:
            raise UpstreamError("WindBorne returned no forecast points")

        coeffs = self.climo.coeffs(loc)
        out = {"t": [], "mean": [], "climo": []}
        out.update({k: [] for k in PERCENTILES})
        for p in points:
            dt = datetime.fromisoformat(p["time"].replace("Z", "+00:00"))
            dist = p.get("distribution") or {}
            out["t"].append(int(dt.timestamp()))
            out["mean"].append(r1(dist.get("mean", p.get("temperature"))))
            for k in PERCENTILES:
                out[k].append(r1(dist.get(k)))
            out["climo"].append(r1(eval_harmonics(coeffs, dt)))
        return {
            "loc": loc["slug"], "station": loc["station"], "label": loc["label"],
            "lat": loc["lat"], "lon": loc["lon"], "level": PRESSURE_LEVEL,
            "model": "WeatherMesh-6", "init": init, "climo_period": CLIMO_PERIOD,
            "series": out,
        }

    def get(self, slug):
        """Returns (payload dict, seconds the response may be cached)."""
        loc = BY_SLUG.get(slug or LOCATIONS[0]["slug"])
        if loc is None:
            raise ValueError("unknown location")
        entry = self._entries.get(loc["slug"])
        if entry and self._remaining(entry) > 0:
            return entry["payload"], self._remaining(entry)

        with self._locks[loc["slug"]]:
            entry = self._entries.get(loc["slug"])
            if entry and self._remaining(entry) > 0:
                return entry["payload"], self._remaining(entry)
            now = datetime.now(timezone.utc)
            try:
                payload, on_time = self._fetch_run(loc, now)
            except UpstreamError as e:
                if not entry:
                    raise
                log(f"{loc['slug']}: {e} -- serving the previous copy")
                payload = dict(entry["payload"], stale=True)
                entry = {"payload": payload, "expires": now + timedelta(seconds=STALE_RETRY_SECONDS)}
                self._entries[loc["slug"]] = entry
                return payload, STALE_RETRY_SECONDS
            payload["stale"] = False
            payload["fetched_at"] = now.isoformat(timespec="seconds")
            payload["locations"] = [{"slug": l["slug"], "short": l["short"]} for l in LOCATIONS]
            expires = next_refresh(now)
            if not on_time:
                expires = min(expires, now + timedelta(seconds=RUN_RETRY_SECONDS))
            entry = {"payload": payload, "expires": expires}
            self._entries[loc["slug"]] = entry
            log(f"{loc['slug']}: fetched init {payload['init']}, {len(payload['series']['t'])} times")
            return payload, self._remaining(entry)


def make_handler(cache):
    class Handler(BaseHTTPRequestHandler):
        server_version = "850mb-live-charts"

        def log_message(self, fmt, *args):  # quiet: nginx already logs requests
            pass

        def _send(self, status, body, max_age=0, content_type="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            if status == 200 and max_age > 0:
                self.send_header("Cache-Control", f"public, max-age={max(1, int(max_age))}")
            else:
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == "/api/wm6/health":
                return self._send(200, b"ok\n", content_type="text/plain")
            if parsed.path != "/api/wm6/850":
                return self._send(404, {"error": "not found"})
            slug = (urllib.parse.parse_qs(parsed.query).get("loc") or [None])[0]
            try:
                payload, max_age = cache.get(slug)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except UpstreamError as e:
                log(f"upstream failure: {e}")
                return self._send(502, {"error": "forecast data is temporarily unavailable"})
            except Exception as e:  # never leak a traceback to the client
                log(f"unexpected error: {type(e).__name__}: {e}")
                return self._send(500, {"error": "internal error"})
            return self._send(200, payload, max_age=max_age)

        do_HEAD = do_GET

    return Handler


def main():
    api_key = os.environ.get("WB_API_KEY")
    if not api_key:
        sys.exit("WB_API_KEY is not set")
    host = os.environ.get("LISTEN_HOST", "127.0.0.1")
    port = int(os.environ.get("LISTEN_PORT", "8096"))
    server = ThreadingHTTPServer((host, port), make_handler(ForecastCache(api_key)))
    server.daemon_threads = True
    log(f"listening on {host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
