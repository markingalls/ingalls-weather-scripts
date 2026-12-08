#!/usr/bin/env python3
"""
On-request JSON data service for the Hermiston Tempest station -- the data
side of the live Current Conditions charts (see widget.html, which draws
them in the visitor's browser with Chart.js).

Replaces the three every-5-minutes matplotlib renders (tempest-temp-chart,
tempest-wind-chart, tempest-pressure-chart) and their hourly archive jobs:
nothing runs on a schedule any more. The first request for a day after its
cache has expired triggers one Tempest download; every other request in
the meantime is served from memory. No visitors, no work.

    GET /api/tempest/day              today's observations (station-local day)
    GET /api/tempest/day?date=YYYY-MM-DD
                                      a past day, up to ARCHIVE_DAYS back
    GET /api/tempest/health           "ok" -- for a quick liveness check

The response carries every series the three charts need (temperature, dew
point, wind speed/gust/direction, sea level pressure) in one payload, so a
page view costs one request, not three, and the Tempest API is called once
per day-window per cache period, not once per chart.

Caching: today's data is kept CACHE_SECONDS_TODAY (5 minutes); a finished
past day for ARCHIVE_CACHE_SECONDS (it no longer changes). The response's
Cache-Control max-age is the time left on that cache, so nginx's
proxy_cache (deploy/nginx-api.conf) and browsers reuse it for exactly as
long and no longer. Concurrent requests for the same day share one fetch
(per-day lock). If Tempest fails and an older copy exists, the older copy
is served with "stale": true rather than an error.

Configuration, from the environment (deploy/tempest-live-charts.service
reads it from .env next to this file):
    TEMPEST_API_KEY     required -- https://tempestwx.com/settings/tokens
    TEMPEST_STATION_ID  optional -- pin a station (default: the account's
                        first station with a Tempest "ST" device)
    LISTEN_HOST/PORT    default 127.0.0.1:8095 (nginx proxies to it)
    TEMPEST_BASE_URL, NWS_BASE_URL
                        only for testing against a stand-in server

Standard library only, so it runs on the droplet's system python3 with no
virtualenv. Same observation processing as the old fetch_tempest.py
scripts: Magnus-Tetens dew point, station-elevation barometric reduction
to sea level, m/s -> mph.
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
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

TEMPEST_BASE_URL = os.environ.get("TEMPEST_BASE_URL", "https://swd.weatherflow.com/swd/rest")
NWS_BASE_URL = os.environ.get("NWS_BASE_URL", "https://api.weather.gov")
NWS_HEADERS = {"User-Agent": "(ingallswx.com, contact@ingallswx.com)",
               "Accept": "application/geo+json"}

# Highland Hills station -- the NWS forecast high comes from this point.
FORECAST_LAT, FORECAST_LON = 45.83553, -119.271

CACHE_SECONDS_TODAY = 300
# A day that ended within this long ago is still cached like "today" --
# the hub can upload its last few minutes of a day late.
ARCHIVE_SETTLE_SECONDS = 2 * 3600
ARCHIVE_CACHE_SECONDS = 6 * 3600
ARCHIVE_DAYS = 7
FORECAST_CACHE_SECONDS = 1800
STATION_CACHE_SECONDS = 6 * 3600
UPSTREAM_TIMEOUT = 20

STATION_LABEL_OVERRIDES = {
    "Highland Hills": "Highland Hills (Hermiston)",
}

# obs_st field indices (WeatherFlow Tempest API, /observations/device)
I_EPOCH, I_WIND_AVG, I_WIND_GUST, I_WIND_DIR = 0, 2, 3, 4
I_STATION_PRESSURE, I_AIR_TEMP, I_RH = 6, 7, 8

MAGNUS_A, MAGNUS_B = 17.625, 243.04
LAPSE_RATE_K_PER_M, BAROMETRIC_EXPONENT = 0.0065, 5.257
MS_TO_MPH = 2.23694

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def log(msg):
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}", flush=True)


class UpstreamError(Exception):
    pass


def http_get_json(url, params=None, headers=None):
    """GET url and parse JSON. Errors are raised as UpstreamError with the
    query string left out, so the Tempest API key never reaches a log."""
    full = url + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(full, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise UpstreamError(f"{url} returned HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise UpstreamError(f"{url} unreachable ({type(e).__name__})") from None
    except ValueError:
        raise UpstreamError(f"{url} returned invalid JSON") from None


# ---------- observation processing (same math as the old fetch_tempest.py) ----------

def c_to_f(c):
    return c * 9 / 5 + 32


def dew_point_c(temp_c, rh):
    if rh is None or rh <= 0:
        return None
    gamma = math.log(rh / 100) + (MAGNUS_A * temp_c) / (MAGNUS_B + temp_c)
    return MAGNUS_B * gamma / (MAGNUS_A - gamma)


def sea_level_pressure_mb(station_mb, elevation_m, temp_c):
    lapse = LAPSE_RATE_K_PER_M * elevation_m
    return station_mb * (1 - lapse / (temp_c + lapse + 273.15)) ** (-BAROMETRIC_EXPONENT)


def r1(x):
    return None if x is None else round(x, 1)


def process_observations(rows, elevation_m):
    """obs_st rows -> parallel arrays. A row missing a field keeps its slot
    with null, so every array lines up with "t"."""
    out = {k: [] for k in ("t", "temp_f", "dew_f", "wind_mph", "gust_mph", "dir_deg", "slp_mb")}
    for row in rows or []:
        if not row or row[I_EPOCH] is None:
            continue
        temp_c, rh = row[I_AIR_TEMP], row[I_RH]
        wind, gust, wdir = row[I_WIND_AVG], row[I_WIND_GUST], row[I_WIND_DIR]
        stn_mb = row[I_STATION_PRESSURE]
        dp_c = dew_point_c(temp_c, rh) if temp_c is not None else None
        slp = (sea_level_pressure_mb(stn_mb, elevation_m, temp_c)
               if stn_mb is not None and temp_c is not None else None)
        out["t"].append(int(row[I_EPOCH]))
        out["temp_f"].append(r1(c_to_f(temp_c)) if temp_c is not None else None)
        out["dew_f"].append(r1(c_to_f(dp_c)) if dp_c is not None else None)
        out["wind_mph"].append(r1(wind * MS_TO_MPH) if wind is not None else None)
        out["gust_mph"].append(r1(gust * MS_TO_MPH) if gust is not None else None)
        out["dir_deg"].append(round(wdir) if wdir is not None else None)
        out["slp_mb"].append(r1(slp))
    return out


# ---------- upstream fetchers, each with its own small cache ----------

class Upstream:
    def __init__(self, api_key, station_id=None):
        self.api_key = api_key
        self.station_id = station_id
        self._station = None
        self._station_at = 0.0
        self._forecast = {}  # date iso -> (value, fetched_monotonic)
        self._lock = threading.Lock()

    def station(self):
        with self._lock:
            if self._station and time.monotonic() - self._station_at < STATION_CACHE_SECONDS:
                return self._station
        data = http_get_json(f"{TEMPEST_BASE_URL}/stations", {"api_key": self.api_key})
        for st in data.get("stations", []):
            if self.station_id is not None and st.get("station_id") != self.station_id:
                continue
            for dev in st.get("devices", []):
                if dev.get("device_type") == "ST":
                    name = st.get("public_name") or st.get("name")
                    info = {
                        "station_id": st["station_id"],
                        "device_id": dev["device_id"],
                        "timezone": st["timezone"],
                        "elevation_m": (st.get("station_meta") or {}).get("elevation") or 0,
                        "name": name,
                        "label": STATION_LABEL_OVERRIDES.get(name, name),
                    }
                    with self._lock:
                        self._station, self._station_at = info, time.monotonic()
                    return info
        raise UpstreamError("no Tempest (ST) device found for this API key/station id")

    def observations(self, device_id, start, end):
        data = http_get_json(f"{TEMPEST_BASE_URL}/observations/device/{device_id}",
                             {"api_key": self.api_key, "time_start": start, "time_end": end})
        return data.get("obs") or []

    def forecast_high(self, day):
        """Today's NWS daytime-period high, or None once that period has
        scrolled off (evening) or if NWS is unavailable -- the chart only
        uses it to give the y-axis headroom, so it's best-effort."""
        key = day.isoformat()
        with self._lock:
            hit = self._forecast.get(key)
            if hit and time.monotonic() - hit[1] < FORECAST_CACHE_SECONDS:
                return hit[0]
        try:
            props = http_get_json(f"{NWS_BASE_URL}/points/{FORECAST_LAT},{FORECAST_LON}",
                                  headers=NWS_HEADERS)["properties"]
            tz = ZoneInfo(props["timeZone"])
            periods = http_get_json(props["forecast"], headers=NWS_HEADERS)["properties"]["periods"]
            value = next((p["temperature"] for p in periods if p.get("isDaytime")
                          and datetime.fromisoformat(p["startTime"]).astimezone(tz).date() == day),
                         None)
        except (UpstreamError, KeyError, TypeError, ValueError) as e:
            log(f"forecast high unavailable: {e}")
            value = hit[0] if hit else None
        with self._lock:
            self._forecast = {key: (value, time.monotonic())}
        return value


# ---------- per-day response cache ----------

class DayCache:
    def __init__(self, upstream):
        self.upstream = upstream
        self._entries = {}  # date iso -> {"payload", "fetched", "ttl"}
        self._locks = {}
        self._guard = threading.Lock()

    def _lock_for(self, key):
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    @staticmethod
    def _remaining(entry):
        return entry["ttl"] - (time.monotonic() - entry["fetched"])

    def get(self, day_str):
        """Returns (payload dict, seconds the response may be cached)."""
        station = self.upstream.station()
        tz = ZoneInfo(station["timezone"])
        today = datetime.now(tz).date()
        day = today if day_str is None else date.fromisoformat(day_str)
        if not (today - timedelta(days=ARCHIVE_DAYS) <= day <= today):
            raise ValueError(f"date must be within the last {ARCHIVE_DAYS} days")
        key = day.isoformat()

        entry = self._entries.get(key)
        if entry and self._remaining(entry) > 0:
            return entry["payload"], self._remaining(entry)

        with self._lock_for(key):
            # Another request may have refreshed it while this one waited.
            entry = self._entries.get(key)
            if entry and self._remaining(entry) > 0:
                return entry["payload"], self._remaining(entry)

            start = datetime(day.year, day.month, day.day, tzinfo=tz)
            end = start + timedelta(days=1)
            settled = time.time() > end.timestamp() + ARCHIVE_SETTLE_SECONDS
            ttl = ARCHIVE_CACHE_SECONDS if settled else CACHE_SECONDS_TODAY
            try:
                rows = self.upstream.observations(station["device_id"],
                                                  int(start.timestamp()), int(end.timestamp()))
            except UpstreamError as e:
                if entry:
                    log(f"{key}: {e} -- serving the previous copy")
                    stale = dict(entry["payload"], stale=True)
                    # Retry upstream again in a minute, not a full period.
                    self._entries[key] = {"payload": stale, "fetched": time.monotonic(), "ttl": 60}
                    return stale, 60
                raise

            payload = {
                "station": {k: station[k] for k in ("label", "timezone", "elevation_m")},
                "date": key,
                "is_today": day == today,
                "day_start": int(start.timestamp()),
                "day_end": int(end.timestamp()),
                "forecast_high_f": self.upstream.forecast_high(day) if day == today else None,
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "stale": False,
                "obs": process_observations(rows, station["elevation_m"]),
            }
            self._entries[key] = {"payload": payload, "fetched": time.monotonic(), "ttl": ttl}
            # Drop days that have aged out of the archive window.
            oldest = (today - timedelta(days=ARCHIVE_DAYS)).isoformat()
            for k in [k for k in self._entries if k < oldest]:
                self._entries.pop(k, None)
            log(f"{key}: fetched {len(payload['obs']['t'])} obs, cached {ttl}s")
            return payload, ttl


# ---------- HTTP ----------

def make_handler(cache):
    class Handler(BaseHTTPRequestHandler):
        server_version = "tempest-live-charts"

        def log_message(self, fmt, *args):  # quiet: nginx already logs requests
            pass

        def _send(self, status, body, max_age=0, content_type="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            # Public weather data, no credentials -- any origin may read it.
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
            if parsed.path == "/api/tempest/health":
                return self._send(200, b"ok\n", content_type="text/plain")
            if parsed.path != "/api/tempest/day":
                return self._send(404, {"error": "not found"})
            query = urllib.parse.parse_qs(parsed.query)
            day_str = (query.get("date") or [None])[0]
            if day_str is not None and not DATE_RE.match(day_str):
                return self._send(400, {"error": "date must be YYYY-MM-DD"})
            try:
                payload, max_age = cache.get(day_str)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except UpstreamError as e:
                log(f"upstream failure: {e}")
                return self._send(502, {"error": "station data is temporarily unavailable"})
            except Exception as e:  # never leak a traceback to the client
                log(f"unexpected error: {type(e).__name__}: {e}")
                return self._send(500, {"error": "internal error"})
            return self._send(200, payload, max_age=max_age)

        do_HEAD = do_GET

    return Handler


def main():
    api_key = os.environ.get("TEMPEST_API_KEY")
    if not api_key:
        sys.exit("TEMPEST_API_KEY is not set")
    station_id = os.environ.get("TEMPEST_STATION_ID")
    host = os.environ.get("LISTEN_HOST", "127.0.0.1")
    port = int(os.environ.get("LISTEN_PORT", "8095"))

    cache = DayCache(Upstream(api_key, int(station_id) if station_id else None))
    server = ThreadingHTTPServer((host, port), make_handler(cache))
    server.daemon_threads = True
    log(f"listening on {host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
