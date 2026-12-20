"""
Columbia Basin Snow Depth Map -- data fetchers
Ingalls Weather

Every source build_map.py blends, each fetched live and cached under data/
so a re-render (--cached) doesn't re-download anything:

  * NOHRSC SNODAS 1 km snow depth (NSIDC G02158 masked daily tar, 06z)
  * AWS Terrain Tiles (Terrarium PNG, zoom 10, ~110 m here) -- the DEM used
    for hillshade and for downscaling SNODAS to the terrain
  * CoCoRaHS daily reports (data.cocorahs.org CSV export) -- TotalSnowDepth
  * NWS cooperative observer (COOP) reports via the Iowa Environmental
    Mesonet's daily summaries (snowd)
  * NWS NOHRSC's national snow-depth observation list (COOP, CoCoRaHS,
    SNOTEL, MADIS and other networks it ingests) -- fills gaps the direct
    pulls above don't cover
  * NRCS SNOTEL hourly snow depth (AWDB REST API)
  * NWS Local Storm Reports (IEM, WFO Pendleton, Spokane and Seattle) -- snowfall,
    printed for context (they're new-snow amounts, not depth)
  * NOAA HRRR analysis snow depth (Herbie, AWS) -- a cross-check printed
    beside each label, not blended into the map

No API keys needed.
"""

import csv
import gzip
import io
import json
import math
import re
import tarfile
import time
import html as htmlmod
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests
from PIL import Image

THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = THIS_DIR / "data"

HEADERS = {"User-Agent": "IngallsWeather-snow-depth-map/1.0"}
TIMEOUT = 60

# Fetch box (a little bigger than the map, so edge stations still pull the
# analysis toward them and the downscaling window has context).
BOX = dict(lon_min=-122.4, lon_max=-115.8, lat_min=44.6, lat_max=48.25)


def in_box(lon, lat, pad=0.0):
    return (BOX["lon_min"] - pad <= lon <= BOX["lon_max"] + pad and
            BOX["lat_min"] - pad <= lat <= BOX["lat_max"] + pad)


def _get(url, tries=4, **kw):
    """GET with retries on connection/SSL errors and 5xx answers (backoff
    2, 4, 8 s). A 4xx is raised at once -- e.g. a SNODAS day not posted yet."""
    for attempt in range(tries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, **kw)
            if r.status_code < 500 or attempt == tries - 1:
                r.raise_for_status()
                return r
        except (requests.ConnectionError, requests.Timeout):
            if attempt == tries - 1:
                raise
        time.sleep(2 ** (attempt + 1))


def _try(label, fn, *args, default=None, **kw):
    """Run one point-report fetcher; if its source is down even after
    retries, warn and carry on without it rather than failing the map."""
    try:
        return fn(*args, **kw)
    except requests.RequestException as e:
        print(f"  WARNING: {label} unavailable, skipped ({type(e).__name__}: {str(e)[:120]})")
        return default


# ---------------------------------------------------------------------------
# SNODAS
# ---------------------------------------------------------------------------
SNODAS_URL = "https://noaadata.apps.nsidc.org/NOAA/G02158/masked/{d:%Y}/{d:%m_%b}/SNODAS_{d:%Y%m%d}.tar"


def fetch_snodas(day=None):
    """Newest SNODAS snow depth on or before `day` (UTC date). Returns
    (lat1d, lon1d, depth_in, valid_utc) cropped to BOX; native 30-arc-second
    (~1 km) grid, cell centers, rows north-to-south."""
    day = day or datetime.now(timezone.utc).date()
    for back in range(5):
        d = day - timedelta(days=back)
        url = SNODAS_URL.format(d=d)
        try:
            raw = _get(url).content
        except requests.HTTPError:
            continue
        tf = tarfile.open(fileobj=io.BytesIO(raw))
        names = tf.getnames()
        dat = next(n for n in names if "ssmv11036tS" in n and n.endswith(".dat.gz"))
        hdr = next(n for n in names if "ssmv11036tS" in n and n.endswith(".txt.gz"))
        header = gzip.decompress(tf.extractfile(hdr).read()).decode()
        meta = {k.strip(): v.strip() for k, v in
                (line.split(":", 1) for line in header.splitlines() if ":" in line)}
        nrows, ncols = int(meta["Number of rows"]), int(meta["Number of columns"])
        xmin = float(meta["Minimum x-axis coordinate"])
        ymax = float(meta["Maximum y-axis coordinate"])
        res = float(meta["X-axis resolution"])
        scale = float(meta["Data units"].split("/")[1])  # "Meters / 1000.000000"
        nodata = float(meta["No data value"])
        arr = np.frombuffer(gzip.decompress(tf.extractfile(dat).read()), dtype=">i2")
        arr = arr.reshape(nrows, ncols).astype(np.float32)
        lats = ymax - res * (np.arange(nrows) + 0.5)
        lons = xmin + res * (np.arange(ncols) + 0.5)
        ri = np.where((lats >= BOX["lat_min"]) & (lats <= BOX["lat_max"]))[0]
        ci = np.where((lons >= BOX["lon_min"]) & (lons <= BOX["lon_max"]))[0]
        sub = arr[ri.min():ri.max() + 1, ci.min():ci.max() + 1]
        sub = np.where(sub == nodata, np.nan, sub / scale * 39.3701)  # m -> in
        m = re.search(r"TTNATS(\d{10})", dat)
        # SNODAS file stamps say "05" but the snapshot is the 06z analysis.
        valid = datetime(d.year, d.month, d.day, 6, tzinfo=timezone.utc)
        print(f"SNODAS {d:%Y-%m-%d} 06z ({m.group(1) if m else ''}): {sub.shape[1]}x{sub.shape[0]} cells, "
              f"max {np.nanmax(sub):.1f}\"")
        return lats[ri.min():ri.max() + 1], lons[ci.min():ci.max() + 1], sub, valid
    raise SystemExit("No SNODAS file found in the last 5 days.")


# ---------------------------------------------------------------------------
# Terrain -- AWS Terrain Tiles (Terrarium encoding), mosaicked and resampled
# onto a regular lat/lon grid.
# ---------------------------------------------------------------------------
TERRAIN_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def _tile_xy(lon, lat, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def fetch_terrain(lon1d, lat1d, zoom=10):
    """Elevation (m) on the regular grid lon1d x lat1d (lat ascending)."""
    from scipy.ndimage import map_coordinates
    x0, y0 = _tile_xy(lon1d.min(), lat1d.max(), zoom)
    x1, y1 = _tile_xy(lon1d.max(), lat1d.min(), zoom)
    tx = range(int(x0), int(x1) + 1)
    ty = range(int(y0), int(y1) + 1)
    mosaic = np.zeros((len(ty) * 256, len(tx) * 256), dtype=np.float32)
    print(f"Terrain: {len(tx) * len(ty)} Terrarium tiles at zoom {zoom}...")
    for j, y in enumerate(ty):
        for i, x in enumerate(tx):
            img = np.asarray(Image.open(io.BytesIO(_get(TERRAIN_URL.format(z=zoom, x=x, y=y)).content))
                             .convert("RGB")).astype(np.float32)
            elev = img[..., 0] * 256 + img[..., 1] + img[..., 2] / 256 - 32768
            mosaic[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = elev
    glon, glat = np.meshgrid(lon1d, lat1d)
    n = 2 ** zoom
    px = ((glon + 180) / 360 * n - tx.start) * 256 - 0.5
    py = ((1 - np.arcsinh(np.tan(np.radians(glat))) / np.pi) / 2 * n - ty.start) * 256 - 0.5
    return map_coordinates(mosaic, [py, px], order=1, mode="nearest")


# ---------------------------------------------------------------------------
# Point observations. Each obs: dict(id, name, lat, lon, elev_ft, depth_in,
# time_utc (ISO), source in {"CoCoRaHS", "NWS", "SNOTEL"}, network).
# ---------------------------------------------------------------------------
COCORAHS_URL = ("https://data.cocorahs.org/export/exportreports.aspx?ReportType=Daily&dtf=1&Format=CSV"
                "&State={state}&ReportDateType=reportdate&Date={d:%m/%d/%Y}&TimesInGMT=True")


def _depth_value(s):
    s = (s or "").strip().upper()
    if s in ("", "NA", "M", "NAN"):
        return None
    if s == "T":
        return 0.05
    try:
        return float(s)
    except ValueError:
        return None


def fetch_cocorahs(day, states=("OR", "ID", "WA")):
    """Latest CoCoRaHS total snow depth per station, from today's and
    yesterday's daily reports (observations at ~07:00 local)."""
    latest = {}
    for back in (1, 0):  # yesterday first, today overwrites
        d = day - timedelta(days=back)
        for st in states:
            try:
                text = _get(COCORAHS_URL.format(state=st, d=d)).text
            except requests.RequestException as e:
                print(f"  CoCoRaHS {st} {d}: {e}")
                continue
            for r in csv.DictReader(io.StringIO(text), skipinitialspace=True):
                try:
                    lat, lon = float(r["Latitude"]), float(r["Longitude"])
                except (KeyError, ValueError):
                    continue
                depth = _depth_value(r.get("TotalSnowDepth"))
                if depth is None or not in_box(lon, lat):
                    continue
                t = datetime.strptime(f"{r['ObservationDate'].strip()} {r['ObservationTime'].strip()}",
                                      "%Y-%m-%d %I:%M %p").replace(tzinfo=timezone.utc)
                latest[r["StationNumber"].strip()] = dict(
                    id=r["StationNumber"].strip(), name=r["StationName"].strip(), lat=lat, lon=lon,
                    elev_ft=None, depth_in=depth, time_utc=t.isoformat(), source="CoCoRaHS",
                    network="CoCoRaHS")
    print(f"  CoCoRaHS: {len(latest)} snow-depth reports")
    return list(latest.values())


def fetch_iem_coop(day):
    """NWS COOP snow depth (IEM daily summaries), today else yesterday."""
    out = {}
    for net in ("OR_COOP", "ID_COOP", "WA_COOP"):
        meta = {f["id"]: f for f in _get(f"https://mesonet.agron.iastate.edu/geojson/network/{net}.geojson")
                .json()["features"]}
        for back in (1, 0):
            d = day - timedelta(days=back)
            rows = _get(f"https://mesonet.agron.iastate.edu/api/1/daily.json?network={net}&date={d:%Y-%m-%d}")\
                .json()["data"]
            for r in rows:
                f = meta.get(r["station"])
                if r.get("snowd") is None or f is None:
                    continue
                lon, lat = f["geometry"]["coordinates"][:2]
                if not in_box(lon, lat):
                    continue
                elev_m = f["properties"].get("elevation")
                # COOP observations are typically taken ~07:00 local (15z).
                t = datetime(d.year, d.month, d.day, 15, tzinfo=timezone.utc)
                out[r["station"]] = dict(id=r["station"], name=r["name"].title(), lat=lat, lon=lon,
                                         elev_ft=elev_m * 3.28084 if elev_m is not None else None,
                                         depth_in=float(r["snowd"]), time_utc=t.isoformat(),
                                         source="NWS", network="NWS COOP")
    print(f"  NWS COOP (IEM): {len(out)} snow-depth reports")
    return list(out.values())


NOHRSC_URL = ("https://www.nohrsc.noaa.gov/nsa/reports.html?region=National&var=snowdepth"
              "&dy={d:%Y}&dm={d.month}&dd={d.day}&units=e&sort=value&filter=0")
NOHRSC_ROW = re.compile(r'title="\(([-\d.]+) N, ([-\d.]+) W\)".*?station=([^"&]+)".*?<td>([^<]*)</td>'
                        r'<td>([^<]*)</td><td>([^<]*)</td><td class="desc">([^<]*)</td>')
COCORAHS_ID = re.compile(r"^[A-Z]{2}-[A-Z]{2}-\d+$")


def fetch_nohrsc(day, snotel_shef=()):
    """NWS NOHRSC's snow-depth observation list (all networks it ingests)."""
    out = []
    for back in (0, 1):
        d = day - timedelta(days=back)
        try:
            text = _get(NOHRSC_URL.format(d=d)).text
        except requests.RequestException as e:
            print(f"  NOHRSC {d}: {e}")
            continue
        for m in NOHRSC_ROW.finditer(text):
            lat, lon = float(m[1]), float(m[2])
            if not in_box(lon, lat):
                continue
            sid = m[3]
            if COCORAHS_ID.match(sid):
                src = "CoCoRaHS"
            elif sid in snotel_shef:
                src = "SNOTEL"
            else:
                src = "NWS"
            t = datetime.strptime(m[4].strip(), "%Y-%m-%d %H").replace(tzinfo=timezone.utc)
            out.append(dict(id=sid, name=htmlmod.unescape(m[7]).strip().title(), lat=lat, lon=lon,
                            elev_ft=float(m[6]), depth_in=float(m[5]), time_utc=t.isoformat(),
                            source=src, network=f"NOHRSC ({src})"))
        if out:
            break
    print(f"  NOHRSC obs list: {len(out)} snow-depth reports")
    return out


AWDB = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1"


def fetch_snotel(now):
    """Latest hourly SNOTEL snow depth in the last 24 h. Returns (obs,
    set of SHEF ids of every SNOTEL station in the box)."""
    stations = _get(f"{AWDB}/stations", params=dict(
        stationTriplets="*:OR:SNTL,*:ID:SNTL,*:WA:SNTL", returnForecastPointMetadata="false",
        returnReservoirMetadata="false", returnStationElements="false")).json()
    stations = {s["stationTriplet"]: s for s in stations if in_box(s["longitude"], s["latitude"])}
    out = []
    trip = list(stations)
    begin = (now - timedelta(hours=26)).strftime("%Y-%m-%d %H:00")
    end = (now + timedelta(hours=1)).strftime("%Y-%m-%d %H:00")
    for k in range(0, len(trip), 8):
        r = _get(f"{AWDB}/data", params=dict(stationTriplets=",".join(trip[k:k + 8]), elements="SNWD",
                                             duration="HOURLY", beginDate=begin, endDate=end))
        for s in r.json():
            meta = stations[s["stationTriplet"]]
            vals = [v for e in s.get("data", []) for v in e.get("values", []) if v.get("value") is not None]
            if not vals:
                continue
            v = vals[-1]
            # AWDB hourly times are local standard time (dataTimeZone hours from UTC).
            t = datetime.strptime(v["date"], "%Y-%m-%d %H:%M") - timedelta(hours=meta.get("dataTimeZone", -8))
            out.append(dict(id=meta.get("shefId") or s["stationTriplet"], name=meta["name"], lat=meta["latitude"],
                            lon=meta["longitude"], elev_ft=meta["elevation"], depth_in=float(v["value"]),
                            time_utc=t.replace(tzinfo=timezone.utc).isoformat(), source="SNOTEL",
                            network="NRCS SNOTEL"))
    print(f"  SNOTEL (AWDB hourly): {len(out)} snow-depth reports")
    # Every SNOTEL SHEF id in the box, reporting or not, so the NOHRSC list's
    # copies of SNOTEL sites are labeled SNOTEL rather than NWS.
    return out, {s["shefId"] for s in stations.values() if s.get("shefId")}


def fetch_lsrs(now, hours=72):
    sts = (now - timedelta(hours=hours)).strftime("%Y%m%d%H%M")
    ets = now.strftime("%Y%m%d%H%M")
    d = _get(f"https://mesonet.agron.iastate.edu/geojson/lsr.geojson?wfos=PDT,OTX,SEW&sts={sts}&ets={ets}").json()
    out = []
    for f in d["features"]:
        p = f["properties"]
        if "SNOW" not in (p.get("typetext") or "").upper():
            continue
        if not in_box(p["lon"], p["lat"]):
            continue
        out.append(dict(valid=p["valid"], type=p["typetext"], magnitude=p["magnitude"],
                        city=p["city"], state=p["state"], lat=p["lat"], lon=p["lon"],
                        source=p["source"], remark=p.get("remark") or ""))
    print(f"  NWS LSRs (PDT/OTX/SEW, {hours} h): {len(out)} snow reports")
    return out


def fetch_hrrr_snod(now):
    """HRRR analysis (f00) snow depth, newest cycle. Returns (lat, lon, in, valid)."""
    try:
        from herbie import Herbie
    except ImportError:
        return None
    cyc = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    for back in range(1, 6):
        t = cyc - timedelta(hours=back)
        H = Herbie(t, model="hrrr", product="sfc", fxx=0, verbose=False)
        if H.grib is None:
            continue
        ds = H.xarray(":SNOD:surface:")
        lat = ds.latitude.values
        lon = np.where(ds.longitude.values > 180, ds.longitude.values - 360, ds.longitude.values)
        m = (lon > BOX["lon_min"]) & (lon < BOX["lon_max"]) & (lat > BOX["lat_min"]) & (lat < BOX["lat_max"])
        rows, cols = np.where(m.any(1))[0], np.where(m.any(0))[0]
        sl = (slice(rows.min(), rows.max() + 1), slice(cols.min(), cols.max() + 1))
        print(f"  HRRR {t:%Y-%m-%d %H}z analysis snow depth")
        return lat[sl], lon[sl], ds["sde"].values[sl] * 39.3701, t.replace(tzinfo=timezone.utc)
    return None


# ---------------------------------------------------------------------------
# Merge the point networks into one deduplicated list.
# ---------------------------------------------------------------------------
def _km(a, b):
    dy = (a["lat"] - b["lat"]) * 111.2
    dx = (a["lon"] - b["lon"]) * 111.2 * math.cos(math.radians(a["lat"]))
    return math.hypot(dx, dy)


def merge_obs(*groups):
    """Earlier groups win. A later report is dropped when it shares an ID
    with a kept one, or sits within 1 km of one from the same source."""
    kept = []
    ids = set()
    for g in groups:
        for o in g:
            if o["id"] in ids:
                continue
            if any(k["source"] == o["source"] and _km(k, o) < 1.0 for k in kept):
                continue
            kept.append(o)
            ids.add(o["id"])
    return kept


def fetch_all(now=None):
    now = now or datetime.now(timezone.utc)
    day = now.date()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    lat, lon, depth, valid = fetch_snodas(day)
    np.savez_compressed(DATA_DIR / "snodas.npz", lat=lat, lon=lon, depth_in=depth,
                        valid=valid.isoformat())

    print("Fetching point reports...")
    snotel, snotel_shef = _try("SNOTEL", fetch_snotel, now, default=([], set()))
    cocorahs = _try("CoCoRaHS", fetch_cocorahs, day, default=[])
    coop = _try("NWS COOP (IEM)", fetch_iem_coop, day, default=[])
    nohrsc = _try("NOHRSC obs list", fetch_nohrsc, day, snotel_shef=snotel_shef, default=[])
    # Too old to say anything about today's snowpack.
    cutoff = valid - timedelta(hours=30)
    obs = [o for o in merge_obs(snotel, cocorahs, coop, nohrsc)
           if datetime.fromisoformat(o["time_utc"]) >= cutoff]
    lsrs = _try("NWS LSRs", fetch_lsrs, now, default=[])
    with open(DATA_DIR / "obs.json", "w") as f:
        json.dump(dict(fetched_utc=now.isoformat(), obs=obs, lsrs=lsrs), f, indent=1)
    print(f"  {len(obs)} merged reports after dedupe")

    hrrr = fetch_hrrr_snod(now)
    if hrrr is not None:
        np.savez_compressed(DATA_DIR / "hrrr.npz", lat=hrrr[0], lon=hrrr[1], depth_in=hrrr[2],
                            valid=hrrr[3].isoformat())


if __name__ == "__main__":
    fetch_all()
