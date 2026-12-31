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
    GET /api/tempest/day?live=1       today, cached only until the next minute
                                      (the full-screen dashboard)
    GET /api/tempest/aqi              today's PurpleAir AQI, max and min (only
                                      when configured; the page asks for it only
                                      while its AQI side is showing)
    GET /api/tempest/rain             daily rain (mm) from the archive's first
                                      day through today (Precipitation charts)
    GET /api/tempest/health           "ok" -- for a quick liveness check

The response carries every series the three charts need (temperature, dew
point, wind speed/gust/direction, sea level pressure), plus for today a
"current" block of metric dashboard readings (feels like, humidity, pressure
trend, rain today / month / water year, solar/UV and today's peak,
lightning today / month), in one payload, so a
page view costs one request, not three, and the Tempest API is called once
per day-window per cache period, not once per chart.
Every Tempest request spans one day at most: longer requests come back as
5-minute averages, not 1-minute readings. The month-to-date rain total
and water-year rain and lightning totals fetch each earlier day of the
water year once, in the background, and keep finished days in
$STATE_DIRECTORY/daily_rain.csv (systemd's StateDirectory=), a permanent
daily archive back to the station's install date (or TEMPEST_ARCHIVE_START).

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
    TEMPEST_ARCHIVE_START  optional YYYY-MM-DD -- first day of the daily
                        rain archive (default: the day the station was
                        created on Tempest)
    PURPLEAIR_API_KEY, PURPLEAIR_SENSOR_INDEX
                        optional -- with both set, today's "current" block
                        gets an "aqi" reading (the dashboard's flip side
                        of the Lightning tile). PURPLEAIR_READ_KEY for a
                        private sensor.
    LISTEN_HOST/PORT    default 127.0.0.1:8095 (nginx proxies to it)
    TEMPEST_BASE_URL, NWS_BASE_URL, PURPLEAIR_BASE_URL
                        only for testing against a stand-in server

Standard library only, so it runs on the droplet's system python3 with no
virtualenv. Same observation processing as the old fetch_tempest.py
scripts: Magnus-Tetens dew point, station-elevation barometric reduction
to sea level, m/s -> mph.
"""
import csv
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
PURPLEAIR_BASE_URL = os.environ.get("PURPLEAIR_BASE_URL", "https://api.purpleair.com/v1")
AQI_CACHE_SECONDS = 15 * 60  # PurpleAir bills points per request and row
AQI_RETRY_SECONDS = 5 * 60   # after a failure (e.g. out of points) or no data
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
DAILY_FILL_WAIT_SECONDS = 8
DAILY_FILL_PAUSE_SECONDS = 0.2
# Rain Check can revise a day's rain for a while; after this it's final.
FINAL_AFTER_SECONDS = 2 * 86400

STATION_LABEL_OVERRIDES = {
    "Highland Hills": "Highland Hills (Hermiston)",
}

# obs_st field indices (WeatherFlow Tempest API, /observations/device)
I_EPOCH, I_WIND_LULL, I_WIND_AVG, I_WIND_GUST, I_WIND_DIR = 0, 1, 2, 3, 4
I_STATION_PRESSURE, I_AIR_TEMP, I_RH = 6, 7, 8
I_LUX, I_UV, I_SOLAR, I_RAIN_MM = 9, 10, 11, 12
I_STRIKE_KM, I_STRIKES = 14, 15
I_DAY_RAIN, I_RAIN_FINAL_MM, I_DAY_RAIN_FINAL = 18, 19, 20

# The dashboard's pressure trend and lightning count look back this far.
# Early in the day that reaches before midnight, so those hours come from a
# second request: Tempest answers any request spanning more than 24 hours
# with 5-minute averages instead of every-minute readings.
CURRENT_LOOKBACK_SECONDS = 3 * 3600
LOOKBACK_FETCH_SECONDS = CURRENT_LOOKBACK_SECONDS + 1800
PRESSURE_TREND_MB = 1.0  # change over 3 h that counts as rising/falling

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


def r2(x):
    return None if x is None else round(x, 2)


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


def field(row, i):
    return row[i] if row is not None and len(row) > i else None


def feels_like_c(temp_c, rh, wind_ms):
    """NWS wind chill (<= 50 F, wind > 3 mph) or heat index (>= 80 F)."""
    t_f, mph = c_to_f(temp_c), (wind_ms or 0) * MS_TO_MPH
    if t_f <= 50 and mph > 3:
        f = 35.74 + 0.6215 * t_f - 35.75 * mph ** 0.16 + 0.4275 * t_f * mph ** 0.16
    elif t_f >= 80 and rh is not None:
        f = (-42.379 + 2.04901523 * t_f + 10.14333127 * rh - 0.22475541 * t_f * rh
             - 0.00683783 * t_f ** 2 - 0.05481717 * rh ** 2 + 0.00122874 * t_f ** 2 * rh
             + 0.00085282 * t_f * rh ** 2 - 0.00000199 * t_f ** 2 * rh ** 2)
    else:
        f = t_f
    return (f - 32) * 5 / 9


def build_current(rows, day_start, elevation_m):
    """Dashboard readings (metric) from obs_st rows covering at least the
    last 3 hours. Tempest's own station summary, when available, is laid
    over this in DayCache.get."""
    rows = [r for r in rows or [] if r and r[I_EPOCH] is not None]
    if not rows:
        return None
    last = rows[-1]
    now = last[I_EPOCH]

    def latest(i):
        for r in reversed(rows):
            if field(r, i) is not None:
                return field(r, i)
        return None

    temp_c, rh = latest(I_AIR_TEMP), latest(I_RH)
    wind = field(last, I_WIND_AVG)

    def slp(r):
        stn, t = field(r, I_STATION_PRESSURE), field(r, I_AIR_TEMP)
        return sea_level_pressure_mb(stn, elevation_m, t) if stn is not None and t is not None else None

    slp_now = next((slp(r) for r in reversed(rows) if slp(r) is not None), None)
    # Reading closest to (at or before) 3 h ago, if one is within 30 min of it.
    then = [r for r in rows if now - CURRENT_LOOKBACK_SECONDS - 1800 <= r[I_EPOCH] <= now - CURRENT_LOOKBACK_SECONDS
            and slp(r) is not None]
    change = slp_now - slp(then[-1]) if then and slp_now is not None else None
    trend = (None if change is None else "rising" if change >= PRESSURE_TREND_MB
             else "falling" if change <= -PRESSURE_TREND_MB else "steady")

    today_rows = [r for r in rows if r[I_EPOCH] >= day_start]
    rain_today = field(last, I_DAY_RAIN_FINAL)
    if rain_today is None:
        rain_today = field(last, I_DAY_RAIN)
    if rain_today is None:
        rain_today = sum(field(r, I_RAIN_MM) or 0 for r in today_rows)
    rain_1h = sum(field(r, I_RAIN_MM) or 0 for r in rows if r[I_EPOCH] > now - 3600)
    strikes_today = int(sum(field(r, I_STRIKES) or 0 for r in today_rows))
    solar = [(field(r, I_SOLAR), r[I_EPOCH]) for r in today_rows if field(r, I_SOLAR) is not None]
    solar_peak = max(solar, key=lambda p: p[0]) if solar else None
    strikes = [r for r in rows if (field(r, I_STRIKES) or 0) > 0]
    strikes_3h = sum(field(r, I_STRIKES) for r in strikes if r[I_EPOCH] > now - CURRENT_LOOKBACK_SECONDS)
    last_strike = strikes[-1] if strikes else None
    return {
        "epoch": int(now),
        "temp_c": r1(temp_c),
        "feels_c": r1(feels_like_c(temp_c, rh, wind)) if temp_c is not None else None,
        "dew_c": r1(dew_point_c(temp_c, rh)) if temp_c is not None else None,
        "rh": round(rh) if rh is not None else None,
        "wind_ms": r2(wind),
        "gust_ms": r2(field(last, I_WIND_GUST)),
        "lull_ms": r2(field(last, I_WIND_LULL)),
        "dir_deg": field(last, I_WIND_DIR),
        "slp_mb": r1(slp_now),
        "slp_change_3h_mb": r1(change),
        "pressure_trend": trend,
        "rain_today_mm": round(rain_today, 2),
        "rain_1h_mm": round(rain_1h, 2),
        "rain_rate_mmh": round((field(last, I_RAIN_MM) or 0) * 60, 2),
        "solar_wm2": field(last, I_SOLAR),
        "solar_peak_wm2": solar_peak[0] if solar_peak else None,
        "solar_peak_epoch": int(solar_peak[1]) if solar_peak else None,
        "strikes_today": strikes_today,
        "uv": field(last, I_UV),
        "lux": field(last, I_LUX),
        "strikes_3h": strikes_3h,
        "last_strike_epoch": int(last_strike[I_EPOCH]) if last_strike else None,
        "last_strike_km": field(last_strike, I_STRIKE_KM) if last_strike else None,
    }


# Tempest station-summary fields that replace the ones worked out above
# (they include Rain Check and lightning older than the 3-hour window).
STATION_SUMMARY_FIELDS = {
    "feels_like": "feels_c",
    "lightning_strike_count_last_3hr": "strikes_3h",
    "lightning_strike_last_epoch": "last_strike_epoch",
    "lightning_strike_last_distance": "last_strike_km",
}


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
                        "created_epoch": st.get("created_epoch"),
                    }
                    with self._lock:
                        self._station, self._station_at = info, time.monotonic()
                    return info
        raise UpstreamError("no Tempest (ST) device found for this API key/station id")

    def observations(self, device_id, start, end):
        """obs_st rows for [start, end]. Tempest answers a request spanning
        more than 24 hours with 5-minute averages, so a longer span (the
        25-hour day when DST ends) is fetched in 24-hour pieces."""
        rows = []
        while True:
            piece_end = min(end, start + 86400)
            data = http_get_json(f"{TEMPEST_BASE_URL}/observations/device/{device_id}",
                                 {"api_key": self.api_key, "time_start": start, "time_end": piece_end})
            seen = {r[I_EPOCH] for r in rows if r}
            rows += [r for r in data.get("obs") or [] if r and r[I_EPOCH] not in seen]
            if piece_end >= end:
                return rows
            start = piece_end

    def station_summary(self, station_id):
        """Tempest's own latest derived values for the station (metric).
        Best-effort: the dashboard falls back to values worked out from
        the device observations."""
        try:
            data = http_get_json(f"{TEMPEST_BASE_URL}/observations/station/{station_id}",
                                 {"api_key": self.api_key})
            return (data.get("obs") or [None])[0] or {}
        except UpstreamError as e:
            log(f"station summary unavailable: {e}")
            return {}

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


# ---------- PurpleAir air quality (optional) ----------

# US EPA PM2.5 AQI breakpoints (May 2024 revision): (pm lo, pm hi, aqi lo, aqi hi)
PM25_AQI = [(0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
            (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)]


def pm25_to_aqi(pm):
    if pm is None:
        return None
    pm = math.floor(max(0.0, pm) * 10) / 10  # EPA truncates to 0.1 ug/m3
    for c_lo, c_hi, i_lo, i_hi in PM25_AQI:
        if pm <= c_hi:
            return round((i_hi - i_lo) / (c_hi - c_lo) * (pm - c_lo) + i_lo)
    return 500


def epa_corrected_pm25(pa, rh):
    """US-wide EPA correction for PurpleAir PM2.5 (cf_1), extended for smoke
    (Barkjohn et al. 2021/2022, as on the AirNow Fire and Smoke Map)."""
    if pa is None:
        return None
    if rh is None:
        return max(0.0, pa)
    if pa < 30:
        v = 0.524 * pa - 0.0862 * rh + 5.75
    elif pa < 50:
        f = pa / 20 - 3 / 2
        v = (0.786 * f + 0.524 * (1 - f)) * pa - 0.0862 * rh + 5.75
    elif pa < 210:
        v = 0.786 * pa - 0.0862 * rh + 5.75
    elif pa < 260:
        f = pa / 50 - 21 / 5
        v = ((0.69 * f + 0.786 * (1 - f)) * pa - 0.0862 * rh * (1 - f)
             + 2.966 * f + 5.75 * (1 - f) + 8.84e-4 * pa ** 2 * f)
    else:
        v = 2.966 + 0.69 * pa + 8.84e-4 * pa ** 2
    return max(0.0, v)


def purpleair_pm(a, b, rh):
    """Corrected PM2.5 from the two laser channels, or None when they
    disagree too much to trust (EPA's QA: both >5 ug/m3 and >70% apart)."""
    chans = [x for x in (a, b) if x is not None]
    if not chans:
        return None
    if len(chans) == 2 and abs(a - b) > 5 and abs(a - b) / ((a + b) / 2) > 0.7:
        return None
    return epa_corrected_pm25(sum(chans) / len(chans), rh)


PURPLEAIR_FIELDS = "pm2.5_cf_1_a,pm2.5_cf_1_b,humidity"


class AirQuality:
    """PurpleAir sensor -> US EPA AQI (PM2.5, EPA-corrected): the latest
    reading plus today's highest and lowest from 10-minute averages. Today's
    history is fetched once and then only the newest rows, so a refresh
    costs a handful of PurpleAir points. Best-effort: on failure the last
    good reading is kept. Only /api/tempest/aqi calls it, which the page
    asks for only while the AQI side is on screen, so nothing is fetched
    from PurpleAir while nobody is looking at it."""

    def __init__(self, api_key, sensor_index, read_key=None):
        self.headers = {"X-API-Key": api_key}
        self.sensor = int(sensor_index)
        self.read_key = read_key
        self._lock = threading.Lock()
        self._day = None
        self._hist = {}  # epoch -> aqi (10-minute averages, today)
        self._cur = None  # (aqi, pm, epoch)
        self._next = 0.0  # monotonic time of the next allowed PurpleAir request
        self._last = None

    def _params(self, extra):
        p = dict(extra)
        if self.read_key:
            p["read_key"] = self.read_key
        return p

    def _rows(self, data):
        names = data.get("fields") or []
        return [dict(zip(names, row)) for row in data.get("data") or []]

    def remaining(self):
        """Seconds the latest result may still be served from cache."""
        return max(1.0, self._next - time.monotonic())

    def get(self, day, day_start):
        with self._lock:
            if time.monotonic() < self._next and self._day == day:
                return self._last
            try:
                if self._day != day:
                    self._day, self._hist, self._cur, self._last = day, {}, None, None
                now = int(time.time())
                since = max(day_start, max(self._hist) if self._hist else day_start)
                hist = http_get_json(f"{PURPLEAIR_BASE_URL}/sensors/{self.sensor}/history",
                                     self._params({"start_timestamp": since, "end_timestamp": now,
                                                   "average": 10, "fields": PURPLEAIR_FIELDS}),
                                     headers=self.headers)
                for r in self._rows(hist):
                    ts = r.get("time_stamp")
                    pm = purpleair_pm(r.get("pm2.5_cf_1_a"), r.get("pm2.5_cf_1_b"), r.get("humidity"))
                    if ts is not None and ts >= day_start and pm is not None:
                        self._hist[int(ts)] = pm25_to_aqi(pm)
                s = http_get_json(f"{PURPLEAIR_BASE_URL}/sensors/{self.sensor}",
                                  self._params({"fields": PURPLEAIR_FIELDS + ",last_seen"}),
                                  headers=self.headers).get("sensor") or {}
                pm = purpleair_pm(s.get("pm2.5_cf_1_a"), s.get("pm2.5_cf_1_b"), s.get("humidity"))
                seen = s.get("last_seen")
                if pm is not None and seen and seen >= day_start and now - seen < 3600:
                    self._cur = (pm25_to_aqi(pm), round(pm, 1), int(seen))
            except UpstreamError as e:
                log(f"air quality unavailable: {e}")
                self._next = time.monotonic() + AQI_RETRY_SECONDS
                return self._last

            points = sorted(self._hist.items())
            if self._cur:
                points.append((self._cur[2], self._cur[0]))
            if not points:
                out = None
            else:
                hi = max(points, key=lambda p: p[1])
                lo = min(points, key=lambda p: p[1])
                cur = self._cur or (points[-1][1], None, points[-1][0])
                out = {"aqi": cur[0], "pm25": cur[1], "epoch": cur[2],
                       "max": hi[1], "max_epoch": hi[0], "min": lo[1], "min_epoch": lo[0]}
            self._last = out
            self._next = time.monotonic() + (AQI_CACHE_SECONDS if out else AQI_RETRY_SECONDS)
            return out


# ---------- per-day response cache ----------

def build_daily(rows, start, end, elevation_m):
    """A finished day's almanac (metric): highs and lows with their times,
    wind, pressure range, rain, sun and lightning, from its obs_st rows."""
    rows = [r for r in rows or [] if r and r[I_EPOCH] is not None and start <= r[I_EPOCH] < end]
    if not rows:
        return None

    def ext(values, pick):
        """(value, epoch) of the max/min of [(value, epoch)], earliest on a tie."""
        values = [p for p in values if p[0] is not None]
        if not values:
            return None, None
        best = pick(p[0] for p in values)
        return best, next(t for v, t in values if v == best)

    temps = [(field(r, I_AIR_TEMP), r[I_EPOCH]) for r in rows]
    dews = [(dew_point_c(field(r, I_AIR_TEMP), field(r, I_RH)), r[I_EPOCH]) for r in rows
            if field(r, I_AIR_TEMP) is not None and field(r, I_RH) is not None]
    rhs = [(field(r, I_RH), r[I_EPOCH]) for r in rows]
    slps = [((sea_level_pressure_mb(field(r, I_STATION_PRESSURE), elevation_m, field(r, I_AIR_TEMP))
              if field(r, I_STATION_PRESSURE) is not None and field(r, I_AIR_TEMP) is not None else None),
             r[I_EPOCH]) for r in rows]
    winds = [(field(r, I_WIND_AVG), r[I_EPOCH]) for r in rows]
    gusts = [(field(r, I_WIND_GUST), r[I_EPOCH]) for r in rows]
    rates = [((field(r, I_RAIN_MM) or 0) * 60, r[I_EPOCH]) for r in rows]
    solar = [(field(r, I_SOLAR), r[I_EPOCH]) for r in rows]
    uvs = [(field(r, I_UV), r[I_EPOCH]) for r in rows]
    strikes = [r for r in rows if (field(r, I_STRIKES) or 0) > 0]
    near = [(field(r, I_STRIKE_KM), r[I_EPOCH]) for r in strikes]

    t_hi, t_hi_at = ext(temps, max)
    t_lo, t_lo_at = ext(temps, min)
    d_hi, _ = ext(dews, max)
    d_lo, _ = ext(dews, min)
    rh_hi, _ = ext(rhs, max)
    rh_lo, _ = ext(rhs, min)
    p_hi, p_hi_at = ext(slps, max)
    p_lo, p_lo_at = ext(slps, min)
    w_hi, w_hi_at = ext(winds, max)
    g_hi, g_hi_at = ext(gusts, max)
    rate_hi, rate_hi_at = ext(rates, max)
    s_hi, s_hi_at = ext(solar, max)
    uv_hi, uv_hi_at = ext(uvs, max)
    k_lo, k_lo_at = ext(near, min)
    tvals = [v for v, _ in temps if v is not None]
    wvals = [v for v, _ in winds if v is not None]
    pvals = [p for p in slps if p[0] is not None]
    # Prevailing direction: the speed-weighted mean of the wind's "from" bearings.
    sx = sum((field(r, I_WIND_AVG) or 0) * math.sin(math.radians(field(r, I_WIND_DIR))) for r in rows
             if field(r, I_WIND_DIR) is not None)
    sy = sum((field(r, I_WIND_AVG) or 0) * math.cos(math.radians(field(r, I_WIND_DIR))) for r in rows
             if field(r, I_WIND_DIR) is not None)
    totals = day_totals(rows, start, end)
    return {
        "temp_hi_c": r1(t_hi), "temp_hi_epoch": t_hi_at,
        "temp_lo_c": r1(t_lo), "temp_lo_epoch": t_lo_at,
        "temp_avg_c": r1(sum(tvals) / len(tvals)) if tvals else None,
        "dew_hi_c": r1(d_hi), "dew_lo_c": r1(d_lo),
        "rh_hi": round(rh_hi) if rh_hi is not None else None,
        "rh_lo": round(rh_lo) if rh_lo is not None else None,
        "wind_avg_ms": r2(sum(wvals) / len(wvals)) if wvals else None,
        "wind_max_ms": r2(w_hi), "wind_max_epoch": w_hi_at,
        "gust_max_ms": r2(g_hi), "gust_max_epoch": g_hi_at,
        "wind_dir_deg": round(math.degrees(math.atan2(sx, sy)) % 360) if (sx or sy) else None,
        "slp_hi_mb": r1(p_hi), "slp_hi_epoch": p_hi_at,
        "slp_lo_mb": r1(p_lo), "slp_lo_epoch": p_lo_at,
        "slp_change_mb": r1(pvals[-1][0] - pvals[0][0]) if len(pvals) > 1 else None,
        "slp_end_mb": r1(pvals[-1][0]) if pvals else None,
        "rain_mm": totals[0] if totals else None,
        "rain_rate_max_mmh": r2(rate_hi) if rate_hi else 0, "rain_rate_max_epoch": rate_hi_at if rate_hi else None,
        "solar_peak_wm2": s_hi, "solar_peak_epoch": s_hi_at if s_hi else None,
        # 1-minute readings: W/m2 x 60 s, in kWh/m2
        "insolation_kwhm2": round(sum(v for v, _ in solar if v is not None) * 60 / 3.6e6, 2),
        "uv_max": uv_hi, "uv_max_epoch": uv_hi_at if uv_hi else None,
        "strikes": totals[1] if totals else 0,
        "closest_strike_km": k_lo, "closest_strike_epoch": k_lo_at,
        "last_strike_epoch": int(strikes[-1][I_EPOCH]) if strikes else None,
    }


def day_totals(rows, start, end):
    """A finished day's (rain mm, lightning strikes) from its obs_st rows.
    Rain is the sum of the per-minute amounts, Rain Check's corrected ones
    (field 19) where the day has them -- not the last row's running day
    total, which a row just past midnight has already started over."""
    rows = [r for r in rows or [] if r and r[I_EPOCH] is not None and start <= r[I_EPOCH] < end]
    if not rows:
        return None
    final = [field(r, I_RAIN_FINAL_MM) for r in rows]
    if any(v is not None for v in final):
        rain = sum(v or 0 for v in final)
    else:
        rain = sum(field(r, I_RAIN_MM) or 0 for r in rows)
    return [round(rain, 3), int(sum(field(r, I_STRIKES) or 0 for r in rows))]


def water_year_start(day):
    """October 1 that starts the water year containing day (WY 2027 is
    2026-10-01 .. 2027-09-30)."""
    return date(day.year if day.month >= 10 else day.year - 1, 10, 1)


class DailyTotals:
    """Rain and lightning totals for every earlier day since the station
    started (the archive), for the dashboard's month and water-year lines
    and the Precipitation charts. Each past day is fetched once (one day
    per request, newest first, so this month and water year come first) in
    a background thread, so a page view never waits on years of downloads;
    a total stays null until every day it covers is in. A day is
    re-fetched while Rain Check may still revise it (CACHE_SECONDS_TODAY
    while it settles, then hourly); after FINAL_AFTER_SECONDS it's final,
    kept for good, and saved to STATE_FILE, a small CSV (date, rain_mm,
    strikes; about 7 KB a year), so a restart doesn't download it again.
    A day the station has no readings for is saved with empty values."""

    def __init__(self, upstream, state_file=None):
        self.upstream = upstream
        self.state_file = state_file
        self._days = {}  # date -> ([rain mm, strikes] or None, expires monotonic)
        self._guard = threading.Lock()
        self._filling = False
        self._thread = None
        self._load()

    def _load(self):
        if not self.state_file:
            return
        # daily_totals.json is the older, water-year-only file
        legacy = os.path.join(os.path.dirname(self.state_file), "daily_totals.json")
        if os.path.exists(legacy):
            try:
                with open(legacy) as f:
                    for k, v in json.load(f).items():
                        self._days[date.fromisoformat(k)] = (v, math.inf)
            except (OSError, ValueError) as e:
                log(f"daily totals: could not read {legacy}: {e}")
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, newline="") as f:
                    for row in csv.DictReader(f):
                        rain, strikes = row.get("rain_mm") or "", row.get("strikes") or ""
                        self._days[date.fromisoformat(row["date"])] = (
                            [float(rain), int(strikes or 0)] if rain != "" else None, math.inf)
            except (OSError, ValueError, KeyError) as e:
                log(f"daily totals: could not read {self.state_file}: {e}")
        if self._days:
            log(f"daily totals: loaded {len(self._days)} day(s)")

    def _save(self):
        if not self.state_file:
            return
        with self._guard:
            final = sorted((d, v[0]) for d, v in self._days.items() if v[1] == math.inf)
        try:
            tmp = self.state_file + ".tmp"
            with open(tmp, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["date", "rain_mm", "strikes"])
                for d, v in final:
                    w.writerow([d.isoformat(), "" if v is None else round(v[0], 3), "" if v is None else v[1]])
            os.replace(tmp, self.state_file)
        except OSError as e:
            log(f"daily totals: could not save: {e}")

    def record(self, day, totals, end_ts):
        age = time.time() - end_ts
        ttl = (math.inf if age > FINAL_AFTER_SECONDS
               else ARCHIVE_CACHE_SECONDS / 6 if age > ARCHIVE_SETTLE_SECONDS else CACHE_SECONDS_TODAY)
        with self._guard:
            self._days[day] = (totals, time.monotonic() + ttl)

    def wanted(self, today, archive_start):
        """Every day the archive keeps: from the station's start (or this
        water year's start, if earlier) through yesterday."""
        first = min(archive_start or today, water_year_start(today))
        return [first + timedelta(days=i) for i in range((today - first).days)]

    def ensure_fill(self, today, tz, device_id, archive_start):
        """Start the background download of any day still missing or due a
        re-check, newest first. Returns the fill thread (or None)."""
        now = time.monotonic()
        with self._guard:
            for d in [d for d in self._days if d >= today]:
                self._days.pop(d, None)
            todo = [d for d in reversed(self.wanted(today, archive_start))
                    if d not in self._days or self._days[d][1] <= now]
            if todo and not self._filling:
                self._filling = True
                self._thread = threading.Thread(target=self._fill, args=(todo, tz, device_id), daemon=True)
                self._thread.start()
            return self._thread

    def series(self, today, archive_start):
        """(first day, [rain mm or None per day through yesterday], days not
        yet downloaded) for the Precipitation charts."""
        days = self.wanted(today, archive_start)
        with self._guard:
            vals = [self._days.get(d) for d in days]
        rain = [None if v is None or v[0] is None else round(v[0][0], 2) for v in vals]
        return (days[0] if days else today), rain, sum(1 for v in vals if v is None)

    def totals(self, today, tz, device_id, archive_start=None):
        """{"month": [rain, strikes] | None, "wy": [rain, strikes] | None}
        over the days before today."""
        wy_start = water_year_start(today)
        days = [wy_start + timedelta(days=i) for i in range((today - wy_start).days)]
        month_days = [d for d in days if d.month == today.month and d.year == today.year]
        thread = self.ensure_fill(today, tz, device_id, archive_start)
        # Give a first fill a few seconds (it starts with this month), so the
        # first view after a restart usually has the month total.
        deadline = time.monotonic() + DAILY_FILL_WAIT_SECONDS
        while thread and thread.is_alive() and time.monotonic() < deadline:
            with self._guard:
                if all(d in self._days for d in month_days):
                    break
            time.sleep(0.1)

        return {"month": self._sum(month_days), "wy": self._sum(days)}

    def _sum(self, span):
        with self._guard:
            vals = [self._days.get(d) for d in span]
        if any(v is None for v in vals):
            return None
        return [round(sum(v[0][0] for v in vals if v[0]), 2),
                sum(v[0][1] for v in vals if v[0])]

    def through(self, day):
        """{"month": ..., "wy": ...} from the start of day's month / water
        year through day itself (for a past day's almanac)."""
        wy_start = water_year_start(day)
        days = [wy_start + timedelta(days=i) for i in range((day - wy_start).days + 1)]
        return {"month": self._sum([d for d in days if d.month == day.month]), "wy": self._sum(days)}

    def _fill(self, days, tz, device_id):
        try:
            for n, day in enumerate(days):
                start = datetime(day.year, day.month, day.day, tzinfo=tz)
                end = start + timedelta(days=1)
                try:
                    rows = self.upstream.observations(device_id, int(start.timestamp()),
                                                      int(end.timestamp()))
                except UpstreamError as e:
                    log(f"daily totals {day}: {e}")
                    continue
                self.record(day, day_totals(rows, start.timestamp(), end.timestamp()), end.timestamp())
                if n % 30 == 29:
                    self._save()
                time.sleep(DAILY_FILL_PAUSE_SECONDS)  # go easy on the Tempest API
                if n % 200 == 199:
                    log(f"daily totals: {n + 1} of {len(days)} day(s) fetched")
            self._save()
            log(f"daily totals: fetched {len(days)} day(s)")
        finally:
            with self._guard:
                self._filling = False


class DayCache:
    def __init__(self, upstream, air=None):
        self.upstream = upstream
        self.air = air
        state_dir = (os.environ.get("STATE_DIRECTORY") or os.environ.get("TEMPEST_STATE_DIR") or "").split(":")[0]
        self.daily = DailyTotals(upstream, os.path.join(state_dir, "daily_rain.csv") if state_dir else None)
        self._entries = {}  # date iso -> {"payload", "fetched", "ttl"}
        self._locks = {}
        self._guard = threading.Lock()

    @staticmethod
    def archive_start(station, tz):
        """First day of the rain archive: TEMPEST_ARCHIVE_START (YYYY-MM-DD)
        if set, otherwise the day the station was created on Tempest."""
        env = os.environ.get("TEMPEST_ARCHIVE_START")
        if env:
            try:
                return date.fromisoformat(env)
            except ValueError:
                log(f"TEMPEST_ARCHIVE_START={env!r} is not YYYY-MM-DD; ignored")
        created = station.get("created_epoch")
        return datetime.fromtimestamp(created, tz).date() if created else None

    def rain(self):
        """Daily rain (mm) from the archive's first day through today, for
        the Precipitation charts. Returns (payload, seconds it may be cached)."""
        station = self.upstream.station()
        tz = ZoneInfo(station["timezone"])
        today = datetime.now(tz).date()
        start = self.archive_start(station, tz)
        self.daily.ensure_fill(today, tz, station["device_id"], start)
        today_mm, max_age = None, CACHE_SECONDS_TODAY
        try:
            payload, max_age = self.get(None)
            today_mm = (payload.get("current") or {}).get("rain_today_mm")
        except UpstreamError as e:
            log(f"rain: today unavailable: {e}")
            max_age = 60
        first, rain, pending = self.daily.series(today, start)
        return {
            "station": {k: station[k] for k in ("label", "timezone")},
            "start": first.isoformat(),
            "today": today.isoformat(),
            "rain_mm": rain + [None if today_mm is None else round(today_mm, 2)],
            "pending": pending,  # days still downloading (null until they're in)
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }, (min(max_age, 30) if pending else max_age)

    def _lock_for(self, key):
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    @staticmethod
    def _remaining(entry):
        return entry["ttl"] - (time.monotonic() - entry["fetched"])

    def get(self, day_str, live=False):
        """Returns (payload dict, seconds the response may be cached).

        live=True (today only) is the full-screen dashboard's once-a-minute
        mode: its copy expires at the top of each minute instead of after
        5 minutes, so every viewer shares at most one fetch per minute."""
        station = self.upstream.station()
        tz = ZoneInfo(station["timezone"])
        today = datetime.now(tz).date()
        day = today if day_str is None else date.fromisoformat(day_str)
        if not (today - timedelta(days=ARCHIVE_DAYS) <= day <= today):
            raise ValueError(f"date must be within the last {ARCHIVE_DAYS} days")
        live = live and day == today
        key = day.isoformat() + ("|live" if live else "")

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
            if live:
                ttl = max(1.0, 60 - time.time() % 60)  # until the next HH:MM:00
            is_today = day == today
            day_start = int(start.timestamp())
            try:
                # One day at most per request, so the readings are 1-minute.
                rows = self.upstream.observations(station["device_id"],
                                                  day_start, int(end.timestamp()))
                lookback = []
                if is_today and time.time() - day_start < LOOKBACK_FETCH_SECONDS:
                    lookback = self.upstream.observations(
                        station["device_id"], int(time.time()) - LOOKBACK_FETCH_SECONDS, day_start - 1)
            except UpstreamError as e:
                if entry:
                    log(f"{key}: {e} -- serving the previous copy")
                    stale = dict(entry["payload"], stale=True)
                    # Retry upstream again in a minute, not a full period.
                    retry = max(1.0, 60 - time.time() % 60) if live else 60
                    self._entries[key] = {"payload": stale, "fetched": time.monotonic(), "ttl": retry}
                    return stale, retry
                raise

            current = None
            if is_today:
                before = [r for r in lookback or [] if r and r[I_EPOCH] is not None and r[I_EPOCH] < day_start]
                current = build_current(before + (rows or []), day_start, station["elevation_m"])
                summary = self.upstream.station_summary(station["station_id"]) if current else {}
                for src, dst in STATION_SUMMARY_FIELDS.items():
                    if summary.get(src) is not None:
                        current[dst] = summary[src]
                # Our own 3-hour change decides the trend (so the two agree);
                # Tempest's word is used only when there's no 3-hour reading.
                if current and current["pressure_trend"] is None and summary.get("pressure_trend"):
                    current["pressure_trend"] = summary["pressure_trend"]
                rain = summary.get("precip_accum_local_day_final", summary.get("precip_accum_local_day"))
                if current and rain is not None:
                    current["rain_today_mm"] = rain
                if current:
                    earlier = self.daily.totals(day, tz, station["device_id"], self.archive_start(station, tz))
                    for span in ("month", "wy"):
                        e = earlier[span]
                        current[f"rain_{span}_mm"] = None if e is None else round(e[0] + (current["rain_today_mm"] or 0), 2)
                        current[f"strikes_{span}"] = None if e is None else e[1] + current["strikes_today"]
                    current["water_year"] = water_year_start(day).year + 1
                    if self.air:  # the dashboard then offers the AQI side (/api/tempest/aqi)
                        current["aqi_available"] = True
            day_rows = [r for r in rows or [] if r and r[I_EPOCH] is not None and r[I_EPOCH] >= day_start]
            daily = None
            if not is_today:
                self.daily.record(day, day_totals(day_rows, day_start, end.timestamp()), end.timestamp())
                daily = build_daily(day_rows, day_start, end.timestamp(), station["elevation_m"])
                if daily:
                    self.daily.totals(today, tz, station["device_id"], self.archive_start(station, tz))  # make sure the rest is loading
                    through = self.daily.through(day)
                    daily["rain_month_mm"] = through["month"][0] if through["month"] else None
                    daily["rain_wy_mm"] = through["wy"][0] if through["wy"] else None
                    daily["strikes_month"] = through["month"][1] if through["month"] else None
                    daily["water_year"] = water_year_start(day).year + 1
            payload = {
                "station": {k: station[k] for k in ("label", "timezone", "elevation_m")},
                "date": day.isoformat(),
                "is_today": is_today,
                "day_start": int(start.timestamp()),
                "day_end": int(end.timestamp()),
                "forecast_high_f": self.upstream.forecast_high(day) if day == today else None,
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "stale": False,
                "current": current,
                "daily": daily,
                "obs": process_observations(day_rows, station["elevation_m"]),
            }
            totals_of = current or daily
            if totals_of and (totals_of.get("rain_month_mm") is None or totals_of.get("rain_wy_mm") is None):
                ttl = min(ttl, 30)  # earlier days are still loading
            self._entries[key] = {"payload": payload, "fetched": time.monotonic(), "ttl": ttl}
            # Drop days that have aged out of the archive window.
            oldest = (today - timedelta(days=ARCHIVE_DAYS)).isoformat()
            for k in [k for k in self._entries if k[:10] < oldest]:
                self._entries.pop(k, None)
            log(f"{key}: fetched {len(payload['obs']['t'])} obs, cached {ttl:.0f}s")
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
            if parsed.path == "/api/tempest/aqi":
                return self._aqi()
            if parsed.path == "/api/tempest/rain":
                try:
                    payload, max_age = cache.rain()
                except UpstreamError as e:
                    log(f"rain: {e}")
                    return self._send(502, {"error": "station data is temporarily unavailable"})
                except Exception as e:
                    log(f"rain unexpected error: {type(e).__name__}: {e}")
                    return self._send(500, {"error": "internal error"})
                return self._send(200, payload, max_age=max_age)
            if parsed.path != "/api/tempest/day":
                return self._send(404, {"error": "not found"})
            query = urllib.parse.parse_qs(parsed.query)
            day_str = (query.get("date") or [None])[0]
            if day_str is not None and not DATE_RE.match(day_str):
                return self._send(400, {"error": "date must be YYYY-MM-DD"})
            live = (query.get("live") or [""])[0] == "1"
            try:
                payload, max_age = cache.get(day_str, live=live)
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except UpstreamError as e:
                log(f"upstream failure: {e}")
                return self._send(502, {"error": "station data is temporarily unavailable"})
            except Exception as e:  # never leak a traceback to the client
                log(f"unexpected error: {type(e).__name__}: {e}")
                return self._send(500, {"error": "internal error"})
            return self._send(200, payload, max_age=max_age)

        def _aqi(self):
            """Today's air quality, fetched from PurpleAir only on request."""
            if not cache.air:
                return self._send(404, {"error": "air quality is not configured"})
            try:
                station = cache.upstream.station()
                tz = ZoneInfo(station["timezone"])
                now = datetime.now(tz)
                start = datetime(now.year, now.month, now.day, tzinfo=tz)
                aqi = cache.air.get(now.date(), int(start.timestamp()))
            except UpstreamError as e:
                log(f"aqi: {e}")
                return self._send(502, {"error": "air quality is temporarily unavailable"})
            except Exception as e:
                log(f"aqi unexpected error: {type(e).__name__}: {e}")
                return self._send(500, {"error": "internal error"})
            payload = {"aqi": aqi, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            # never cached past midnight, when the day's max and min start over
            midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tz)
            left = max(1.0, midnight.timestamp() - time.time())
            return self._send(200, payload, max_age=min(cache.air.remaining(), left))

        do_HEAD = do_GET

    return Handler


def main():
    api_key = os.environ.get("TEMPEST_API_KEY")
    if not api_key:
        sys.exit("TEMPEST_API_KEY is not set")
    station_id = os.environ.get("TEMPEST_STATION_ID")
    host = os.environ.get("LISTEN_HOST", "127.0.0.1")
    port = int(os.environ.get("LISTEN_PORT", "8095"))

    air = None
    pa_key, pa_sensor = os.environ.get("PURPLEAIR_API_KEY"), os.environ.get("PURPLEAIR_SENSOR_INDEX")
    if pa_key and pa_sensor:
        air = AirQuality(pa_key, pa_sensor, os.environ.get("PURPLEAIR_READ_KEY") or None)
        log(f"air quality: PurpleAir sensor {pa_sensor}")
    cache = DayCache(Upstream(api_key, int(station_id) if station_id else None), air)
    server = ThreadingHTTPServer((host, port), make_handler(cache))
    server.daemon_threads = True
    log(f"listening on {host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
