"""
Pacific Northwest First Snowfall Date Map -- builder
Ingalls Weather

Gridded map of the Pacific Northwest (WA/OR/ID plus the visible parts of
BC, AB, MT, WY, UT, NV, and CA) shaded by the date by which half of
winters have had their first measurable snowfall (daily snowfall >= 0.1";
trace doesn't count) over the 1991-2020 normals period -- NOAA
Climate.gov's "first dates" definition -- spread onto a ~3 km terrain
grid. Same style, domain, gridding, borders, and labels as
../thanksgiving-snow-climatology-map/.

Per station (see compute_station_climo()):
  - A snow season runs July 1 - June 30; seasons 1991-92 .. 2020-21 are
    used. A season counts only if at most MAX_MISSING_SEP_JUN_DAYS days
    are missing between Sep 1 and the first snow (or Jun 30 if none).
  - "Snowless" seasons that nearby, same-or-lower stations contradict
    are dropped (buddy check for zero-filled COOP records).
  - The first-snow date is the date by which half the counted seasons
    have had snow, with snowless seasons counted as "never".
  - The station also gets the % of counted seasons with any measurable
    snow. Under RARE_SEASON_PCT (30%) those areas are shaded tan as
    "Rare". Between 30% and 50% the half-of-winters date never arrives,
    so the median first date of the snowy seasons is used instead.
  - Stations with fewer than --min-seasons counted seasons (default 20)
    are dropped.

Gridding is the same terrain-aware approach as the Thanksgiving map (see
grid_climatology()), run twice: once for the 50% first-snow day (as
days after July 1, slope clamped so higher never means *later* first
snow), once for the snowy-season percentage (slope clamped so higher
never means *less* often). The date grid is masked to "Rare" wherever the
percentage grid is under RARE_SEASON_PCT.

Labels follow the repo's default value-at-location convention (no dot,
name on a 50% black box centered on the point, bold value above it), with
values sampled from the nearest grid cell.

Reads output/first_snowfall.json, written by fetch_climatology.py -- run
that first (once; it only needs re-running after a season ends June 30).

USAGE
-----
    python fetch_climatology.py                # once (several minutes)
    python build_map.py
    python build_map.py --min-seasons 30

REQUIRES (already checked into /maps at repo root, shared across all
Ingalls Weather map projects):
    land_slim.json, states_lakes_slim.json, admin0_boundary_lines.json,
    admin1_boundary_lines.json, pnw_terrain_3km.npz (re-fetched from NCEI
    automatically if missing)

Logo is read from /assets/ingalls_weather_logo.png at repo root.
"""

import argparse
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Rectangle
from matplotlib.transforms import offset_copy
import numpy as np
import requests
from scipy.ndimage import gaussian_filter, zoom
from scipy.spatial import cKDTree

import cartopy.crs as ccrs
import shapely
from shapely.geometry import shape
from shapely.ops import unary_union
from PIL import Image

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
MAPS_DIR = REPO_ROOT / "maps"
ASSETS_DIR = REPO_ROOT / "assets"
THIS_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = THIS_DIR / "output"
DATA_FILE = OUTPUT_DIR / "first_snowfall.json"

LAND_FILE = MAPS_DIR / "land_slim.json"
STATES_LAKES_FILE = MAPS_DIR / "states_lakes_slim.json"
ADMIN1_LINES_FILE = MAPS_DIR / "admin1_boundary_lines.json"
ADMIN0_LINES_FILE = MAPS_DIR / "admin0_boundary_lines.json"
TERRAIN_FILE = MAPS_DIR / "pnw_terrain_3km.npz"
LOGO_FILE = ASSETS_DIR / "ingalls_weather_logo.png"

TARGET_COUNTRIES = {"United States of America", "Canada", "Mexico"}

POPPINS_REG_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf"
POPPINS_MED_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Medium.ttf"
POPPINS_SEMIBOLD_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-SemiBold.ttf"
POPPINS_BOLD_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"

# ---------------------------------------------------------------------------
# Figure geometry
# ---------------------------------------------------------------------------
FIG_WIDTH_IN, FIG_HEIGHT_IN = 10.0, 9.0
FIG_DPI = 200
AXES_RECT = [0.03, 0.135, 0.94, 0.735]  # [left, bottom, width, height], figure fraction
MAP_FRAME_INSET_PX = 22

# ---------------------------------------------------------------------------
# Map domain -- WA/OR/ID with a little padding on every side.
# ---------------------------------------------------------------------------
LON_MIN, LON_MAX = -125.0, -110.7
LAT_MIN, LAT_MAX = 41.45, 49.25
CENTER_LON, CENTER_LAT = -117.85, 45.5

# Grid bounds -- padded past the frame so the shading reaches the frame
# edge under the perspective projection's curved corners.
GRID_PAD_DEG = 1.0

# ---------------------------------------------------------------------------
# Borders -- same line-based approach as ../western-us-noaa-outlooks/
# build_map.py (see the long comment above GEOM_SIMPLIFY_TOLERANCE_DEG
# there): state/country borders come from the dedicated admin-1/admin-0
# *line* datasets rather than outlining state polygons, state lines that
# duplicate the US/Canada border are trimmed out (otherwise two diverging
# lines show along the WA/BC border through the San Juans), and each
# coastal state's offshore 3 nm state-waters line is dropped (otherwise a
# phantom line runs parallel to the WA/OR coast and through the Strait of
# Juan de Fuca).
# ---------------------------------------------------------------------------
GEOM_SIMPLIFY_TOLERANCE_DEG = 0.02
BORDER_DENSIFY_SEGMENT_DEG = 0.5
COORD_SNAP_GRID_DEG = 0.001
STATE_COUNTRY_DEDUP_BUFFER_DEG = 0.08
OFFSHORE_LINE_DISTANCE_DEG = 0.02

# ---------------------------------------------------------------------------
# Terrain -- ETOPO 2022 60 arc-second surface elevation from NOAA NCEI,
# block-averaged to 2 arc-minutes (~3 km). Same file/fetch as
# pnw-mslp-precip-map; cached in /maps.
# ---------------------------------------------------------------------------
TERRAIN_LON_MIN, TERRAIN_LON_MAX = -131.0, -106.0
TERRAIN_LAT_MIN, TERRAIN_LAT_MAX = 37.0, 58.0
ETOPO_OPENDAP_URL = ("https://www.ngdc.noaa.gov/thredds/dodsC/global/ETOPO2022/60s/"
                     "60s_surface_elev_netcdf/ETOPO_2022_v1_60s_N90W180_surface.nc")
ETOPO_CELLS_PER_DEG = 60
TERRAIN_BLOCK = 2

# ---------------------------------------------------------------------------
# Gridding parameters (see grid_climatology()).
# ---------------------------------------------------------------------------
GWR_NEIGHBORS = 30            # stations used in each cell's elevation regression
GWR_MIN_BANDWIDTH_KM = 40.0   # Gaussian distance weight's minimum length scale
GWR_BANDWIDTH_NEIGHBOR = 12   # ...or the distance to this many-th neighbor, if larger
# Slope caps, per gridded quantity (see grid_climatology()):
GWR_MAX_SLOPE_DAYS_PER_M = 0.12  # first snow comes at most 120 days earlier per 1,000 m of climb
GWR_MAX_SLOPE_PCT_PER_M = 0.08   # % of snowy seasons rises at most 80 pts per 1,000 m
GWR_EXTRAP_ABOVE_M = 400.0    # don't extrapolate further than this above the highest neighbor
GWR_EXTRAP_BELOW_M = 300.0    # ...or below the lowest
RESID_NEIGHBORS = 8
RESID_LENGTH_KM = 20.0        # residual-correction Gaussian length scale
RESID_NUGGET = 0.25           # pulls the residual back toward 0 away from stations
# Land cells farther than this from every qualifying station stay unshaded
# (plain muted land) instead of being extrapolated -- mostly matters in BC
# and AB, where ACIS's GHCN-fed Canadian coverage is thin.
MAX_STATION_DIST_KM = 80.0  # 60 on the Thanksgiving map; this station set leaves an Owyhee desert gap at 60
FINAL_SMOOTH_SIGMA = 0.8      # grid cells; just takes the edge off single-cell speckle
# Display-only bilinear upsampling of the ~3 km grid, so bin boundaries
# render as smooth curves instead of stair-stepped ~3 km cells. Labels
# still sample the un-upsampled grid.
DISPLAY_UPSAMPLE = 4

# ---------------------------------------------------------------------------
# Climatology settings
# ---------------------------------------------------------------------------
SNOW_THRESHOLD_IN = 0.1            # matches fetch_climatology.py's server-side reduction
MAX_MISSING_SEP_JUN_DAYS = 30      # a season with more missing Sep-Jun days doesn't count
DEFAULT_MIN_SEASONS = 20
# 1991-2020 normals period, as season start years: 1991-92 through
# 2020-21, so every fall first-snow date falls within 1991-2020.
NORMALS_FIRST_SEASON = 1991
NORMALS_LAST_SEASON = 2020
# Buddy check for false "snowless" seasons (see compute_station_climo).
BUDDY_RADIUS_KM = 50.0
BUDDY_MAX_ELEV_ABOVE_M = 100.0     # only neighbors no more than this much higher
BUDDY_MIN_COUNT = 3
BUDDY_SNOWY_FRAC = 0.8
# ...or when at least this many close neighbors (within BUDDY_CLOSE_RADIUS_KM,
# no more than BUDDY_CLOSE_MAX_ELEV_ABOVE_M higher) had snow, whatever the
# fraction: zero-filled neighbors (common at Corps dam and older COOP sites)
# otherwise outvote the stations that actually measured snow.
BUDDY_MIN_SNOWY = 2
BUDDY_CLOSE_RADIUS_KM = 25.0
BUDDY_CLOSE_MAX_ELEV_ABOVE_M = 30.0
# A station whose snowless winters (whole record) are contradicted by those
# close neighbors at least UNRELIABLE_FRAC of the time is dropped entirely.
UNRELIABLE_MIN_TESTED = 4
UNRELIABLE_FRAC = 0.5
# Co-located stations combined into one record (see compute_station_climo).
CLUSTER_RADIUS_KM = 15.0
CLUSTER_MAX_ELEV_DIFF_M = 60.0
MIN_SEASONS_COMBINED = 15          # winters needed by a combined record
RARE_SEASON_PCT = 30.0             # below this % of seasons with any snow -> "Rare"

# ---------------------------------------------------------------------------
# Color table -- fixed date bins, as days after July 1 (not rescaled per
# map). Runs early-to-late: magenta (first snow by late September) through
# violet and deep blue to pale ice blue (not until mid-January or later),
# the same palette as the Thanksgiving map so "snowier" reads the same way
# on both. Tan is "Rare" (snow in fewer than RARE_SEASON_PCT of winters),
# drawn from a separate mask rather than a date bin.
# ---------------------------------------------------------------------------
REF_SEASON_START = date(2001, 7, 1)  # any non-leap season, for day <-> date


def day_of(month, day):
    """Days after July 1 for a calendar date in a (non-leap) snow season."""
    y = REF_SEASON_START.year + (1 if month < 7 else 0)
    return (date(y, month, day) - REF_SEASON_START).days


DATE_EDGES = [(10, 1), (10, 15), (11, 1), (11, 15), (12, 1), (12, 15), (1, 1), (1, 15)]
DAY_BINS = [0] + [day_of(m, d) for m, d in DATE_EDGES] + [366]
DAY_COLORS = [
    "#d8418f",  # before Oct 1
    "#a1309b",  # Oct 1-15
    "#6a3399",  # Oct 15-Nov 1
    "#3d3f99",  # Nov 1-15
    "#2a5fa8",  # Nov 15-Dec 1
    "#3f86c2",  # Dec 1-15
    "#6aaad6",  # Dec 15-Jan 1
    "#9fcbe6",  # Jan 1-15
    "#cfe6f2",  # Jan 15 or later
]
RARE_COLOR = "#e2d8c6"
# Land with no qualifying station within MAX_STATION_DIST_KM: hatched gray,
# so it reads as "no data" rather than as a value or as unshaded land.
NODATA_FILL = "#d6d3cb"
NODATA_HATCH = "////"
NODATA_HATCH_COLOR = "#8f8b81"


def fmt_day(days):
    """Days after July 1 -> 'Nov 12'."""
    d = REF_SEASON_START + timedelta(days=int(round(days)))
    return f"{d:%b} {d.day}"


# ---------------------------------------------------------------------------
# Labels -- the repo's default value-at-location convention (see CLAUDE.md /
# blue-mountains-downslope-map): no dot, name centered on the point on a
# 50% black box, bold value centered just above it. Kept to a short list of
# well-separated places so the larger labels don't collide.
#
# (name, label lon, label lat, sample points). The value shown is the mean
# of the nearest grid cell to each sample point; None means sample at the
# label point itself. "Tri-Cities" is one label at the centroid of
# Kennewick, Pasco and Richland, averaging all three.
# ---------------------------------------------------------------------------
LABELS = [
    ("Bellingham", -122.4787, 48.7519, None),
    ("Astoria", -123.8313, 46.1879, None),
    ("Seattle", -122.3321, 47.6062, None),
    ("Portland", -122.6784, 45.5152, None),
    ("Eugene", -123.0868, 44.0521, None),
    ("Medford", -122.8756, 42.3265, None),
    ("Bend", -121.3153, 44.0582, None),
    ("Wenatchee", -120.3103, 47.4235, None),
    # Yakima and Tri-Cities are nudged apart (labels only; values still
    # sampled at the cities) -- the wider date values overlap otherwise.
    ("Yakima", -120.7000, 46.6021, [(-120.5059, 46.6021)]),
    ("Tri-Cities", -118.9500, 46.1600, [(-119.1372, 46.2112),    # Kennewick
                                        (-119.1006, 46.2396),    # Pasco
                                        (-119.2845, 46.2856)]),  # Richland
    ("Omak", -119.5273, 48.4110, None),
    ("Spokane", -117.4260, 47.6588, None),
    ("Lewiston", -117.0177, 46.4165, None),
    ("Baker City", -117.8344, 44.7749, None),
    ("Burns", -119.0541, 43.5866, None),
    ("McCall", -116.0987, 44.9110, None),
    ("Boise", -116.2023, 43.6150, None),
    ("Salmon", -113.9213, 45.1758, None),
    ("Ketchum", -114.3637, 43.6807, None),
    ("Kalispell", -114.3129, 48.1958, None),
    ("Missoula", -113.9940, 46.8721, None),
    ("Butte", -112.5348, 46.0038, None),
    ("Great Falls", -111.3008, 47.5053, None),
    ("Twin Falls", -114.4609, 42.5629, None),
    ("Idaho Falls", -112.0362, 43.4917, None),
]
NAME_FONTSIZE = 12.5
VALUE_FONTSIZE = 20
VALUE_GAP_PT = 7.0  # name's half-height + a small gap, in points


# ---------------------------------------------------------------------------
# Station climatology
# ---------------------------------------------------------------------------
def compute_station_climo(stations, min_seasons):
    """Per-station 50% first-snowfall day (days after July 1; see below)
    and % of counted seasons with any snow, over the normals period.
    Returns stations with at least min_seasons counted seasons, plus the
    overall season-start-year span."""
    # Pass 1: every station's counted normals-period seasons.
    recs = []
    for uid, s in stations.items():
        # Screen on missing days before the first snow (from the daily
        # normals fetch) where available: only those can hide an earlier
        # first snow. Falls back to the whole Sep-Jun count otherwise.
        counted = {int(y): v for y, v in s["seasons"].items()
                   if NORMALS_FIRST_SEASON <= int(y) <= NORMALS_LAST_SEASON
                   and v.get("missing_to_first", v["missing_sep_jun"]) <= MAX_MISSING_SEP_JUN_DAYS}
        all_years = {int(y): v["first"] is not None for y, v in s["seasons"].items()
                     if v.get("missing_to_first", v["missing_sep_jun"]) <= MAX_MISSING_SEP_JUN_DAYS}
        if all_years:
            recs.append((uid, s, counted, all_years))
    if not recs:
        return [], 0, 0
    lon = np.radians([r[1]["lon"] for r in recs])
    lat = np.radians([r[1]["lat"] for r in recs])
    elev = np.array([r[1]["elev_ft"] * 0.3048 if r[1]["elev_ft"] is not None else np.nan for r in recs])

    n_dropped = 0
    n_unreliable = 0
    cleaned = {}          # rec index -> screened normals seasons
    for k, (uid, s, counted, all_years) in enumerate(recs):
        if not counted:
            continue
        # Buddy check on snowless seasons. Some COOP observers log 0 (not
        # M) for snowfall in years they aren't measuring it, which reads as
        # a snowless winter. Within one normals period a handful of those
        # swamp the real signal (Jerome, ID showed snow in 2 of 21 winters).
        # A "no snow" season is dropped when nearly every nearby station at
        # the same elevation or lower recorded snow that same season.
        d_km = 6371.0 * 2 * np.arcsin(np.sqrt(
            np.sin((lat - lat[k]) / 2) ** 2
            + np.cos(lat[k]) * np.cos(lat) * np.sin((lon - lon[k]) / 2) ** 2))
        buddy = (d_km <= BUDDY_RADIUS_KM) & (np.arange(len(recs)) != k)
        if np.isfinite(elev[k]):
            buddy &= ~(elev > elev[k] + BUDDY_MAX_ELEV_ABOVE_M)
        buddies = [recs[j][2] for j in np.flatnonzero(buddy)]
        close = (d_km <= BUDDY_CLOSE_RADIUS_KM) & (np.arange(len(recs)) != k)
        if np.isfinite(elev[k]):
            close &= ~(elev > elev[k] + BUDDY_CLOSE_MAX_ELEV_ABOVE_M)
        close_buddies = [recs[j][2] for j in np.flatnonzero(close)]
        # Station reliability: over the station's whole record, how often
        # is a "no snow" winter contradicted by close, same-or-lower
        # neighbors (at least half of those reporting had snow)? Stations
        # that don't really measure snowfall (several Corps dams, e.g.
        # Fern Ridge and Lookout Point near Eugene) are contradicted most
        # of the time; drop them outright rather than trust any of their
        # seasons.
        close_all = [recs[j][3] for j in np.flatnonzero(close)]
        tested = contradicted = 0
        for y, had_snow in all_years.items():
            if had_snow:
                continue
            nb = [b[y] for b in close_all if y in b]
            if nb:
                tested += 1
                contradicted += np.mean(nb) >= 0.5
        if tested >= UNRELIABLE_MIN_TESTED and contradicted / tested >= UNRELIABLE_FRAC:
            n_unreliable += 1
            continue
        kept = {}
        for y, v in counted.items():
            if not v["first"]:
                reports = [b[y]["first"] is not None for b in buddies if y in b]
                close_snowy = sum(b[y]["first"] is not None for b in close_buddies if y in b)
                if (close_snowy >= BUDDY_MIN_SNOWY
                        or (len(reports) >= BUDDY_MIN_COUNT and np.mean(reports) >= BUDDY_SNOWY_FRAC)):
                    n_dropped += 1
                    continue
            kept[y] = v
        if kept:
            cleaned[k] = kept

    # Combine co-located stations into one record (ThreadEx-style), so
    # short records -- e.g. a city's many CoCoRaHS gauges, or a COOP site
    # that moved -- can together reach min_seasons. Greedy: the station
    # with the most screened seasons anchors a cluster and takes every
    # unclaimed station within CLUSTER_RADIUS_KM and CLUSTER_MAX_ELEV_DIFF_M.
    # Each season then comes from the highest-ranked member that has it,
    # never from several at once (pooling gauges would inflate how often
    # "some gauge" saw snow).
    order = sorted(cleaned, key=lambda k: -len(cleaned[k]))
    claimed = set()
    clusters = []
    for k in order:
        if k in claimed:
            continue
        d_km = 6371.0 * 2 * np.arcsin(np.sqrt(
            np.sin((lat - lat[k]) / 2) ** 2
            + np.cos(lat[k]) * np.cos(lat) * np.sin((lon - lon[k]) / 2) ** 2))
        members = [k]
        claimed.add(k)
        for j in order:
            if j in claimed or d_km[j] > CLUSTER_RADIUS_KM:
                continue
            if np.isfinite(elev[k]) and np.isfinite(elev[j]) and abs(elev[j] - elev[k]) > CLUSTER_MAX_ELEV_DIFF_M:
                continue
            members.append(j)
            claimed.add(j)
        clusters.append(members)

    out = []
    span_lo, span_hi = 9999, 0
    n_merged = 0
    for members in clusters:
        counted = {}
        for j in members:
            for y, v in cleaned[j].items():
                counted.setdefault(y, v)
        # Combined records may qualify with fewer winters (MIN_SEASONS_COMBINED):
        # the merge exists to recover cities like Eugene, whose long-record
        # gauges are unusable for 1991-2006 and whose CoCoRaHS gauges start
        # around 2007.
        if len(counted) < (min(min_seasons, MIN_SEASONS_COMBINED) if len(members) > 1 else min_seasons):
            continue
        if len(members) > 1:
            n_merged += 1
        uid, s = recs[members[0]][0], recs[members[0]][1]
        days = [(date.fromisoformat(v["first"]) - date(y, 7, 1)).days
                for y, v in counted.items() if v["first"]]
        # NOAA "first dates" method: the date by which half of all counted
        # seasons have had measurable snow. Snowless seasons count as
        # "never" (sorted last), so they push the date later instead of
        # dropping out. Finite whenever snow_pct >= 50; otherwise Rare.
        ranked = sorted(days) + [math.inf] * (len(counted) - len(days))
        half_day = ranked[math.ceil(len(counted) / 2) - 1]
        span_lo, span_hi = min(span_lo, min(counted)), max(span_hi, max(counted))
        out.append({"uid": uid, "name": s["name"], "state": s["state"], "lon": s["lon"], "lat": s["lat"],
                    "elev_ft": s["elev_ft"], "n": len(counted), "n_snow": len(days),
                    "n_members": len(members),
                    "snow_pct": 100.0 * len(days) / len(counted),
                    # Snow in under half of seasons: the half-of-winters date
                    # never arrives, so between RARE_SEASON_PCT and 50% use
                    # the median first date of the snowy seasons instead.
                    # No snow at all: always Rare, so the 365 placeholder
                    # never reaches the date grid.
                    "first_day": (float(half_day) if math.isfinite(half_day)
                                  else float(np.median(days)) if days else 365.0)})
    print(f"Buddy check dropped {n_unreliable} unreliable stations and "
          f"{n_dropped} implausible snowless station-seasons; "
          f"{n_merged} qualifying records combine co-located stations")
    return out, span_lo, span_hi


# ---------------------------------------------------------------------------
# Terrain
# ---------------------------------------------------------------------------
def fetch_terrain():
    """Pull ETOPO 2022 60 arc-second surface elevation from NCEI's OPeNDAP
    server (ASCII response -- no netCDF4 dependency), block-average to
    TERRAIN_BLOCK arc-minutes, and cache to TERRAIN_FILE. Same as
    pnw-mslp-precip-map's fetch_terrain()."""
    i0 = round((TERRAIN_LAT_MIN + 90) * ETOPO_CELLS_PER_DEG)
    i1 = round((TERRAIN_LAT_MAX + 90) * ETOPO_CELLS_PER_DEG) - 1
    j0 = round((TERRAIN_LON_MIN + 180) * ETOPO_CELLS_PER_DEG)
    j1 = round((TERRAIN_LON_MAX + 180) * ETOPO_CELLS_PER_DEG) - 1
    url = f"{ETOPO_OPENDAP_URL}.ascii?z%5B{i0}:1:{i1}%5D%5B{j0}:1:{j1}%5D"
    print(f"Fetching ETOPO 2022 terrain ({i1 - i0 + 1}x{j1 - j0 + 1} cells) from NCEI ...")
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    _, body = resp.text.split("-" * 20, 1)
    rows = [line.split(",", 1)[1] for line in body.splitlines() if line.startswith("[")]
    elev = np.array([np.fromstring(r, sep=",") for r in rows], dtype=np.float32)
    lat = (np.arange(i0, i1 + 1) + 0.5) / ETOPO_CELLS_PER_DEG - 90
    lon = (np.arange(j0, j1 + 1) + 0.5) / ETOPO_CELLS_PER_DEG - 180
    b = TERRAIN_BLOCK
    ny, nx = (elev.shape[0] // b) * b, (elev.shape[1] // b) * b
    elev = elev[:ny, :nx].reshape(ny // b, b, nx // b, b).mean(axis=(1, 3))
    lat = lat[:ny].reshape(-1, b).mean(axis=1)
    lon = lon[:nx].reshape(-1, b).mean(axis=1)
    np.savez_compressed(TERRAIN_FILE, lat=lat, lon=lon, elev_m=np.round(elev).astype(np.int16))
    print(f"Cached terrain to {TERRAIN_FILE}")
    return lat, lon, elev


def load_terrain():
    if not TERRAIN_FILE.exists():
        return fetch_terrain()
    npz = np.load(TERRAIN_FILE)
    return npz["lat"], npz["lon"], npz["elev_m"].astype(np.float32)


# ---------------------------------------------------------------------------
# Gridding
# ---------------------------------------------------------------------------
def to_km(lon, lat):
    """Simple equirectangular km coordinates -- plenty accurate for
    neighbor distances at this domain's size."""
    return np.column_stack([np.asarray(lon) * 111.32 * np.cos(np.radians(CENTER_LAT)),
                            np.asarray(lat) * 110.57])


def local_elevation_fit(tree, st_xy, st_z, st_p, q_xy, q_z, slope_lo, slope_hi):
    """Evaluate, at each query point, a Gaussian-distance-weighted linear
    regression of the station value on station elevation over its
    GWR_NEIGHBORS nearest stations. The slope is clamped to [slope_lo,
    slope_hi] (so the value can only move in the physically sensible
    direction with elevation; a handful of stations can otherwise fit a
    wild slope), and the query elevation is clamped to
    within GWR_EXTRAP_BELOW_M / GWR_EXTRAP_ABOVE_M of the neighbors'
    elevation range, so a high peak far above every nearby station doesn't
    get an unbounded extrapolation."""
    dist, idx = tree.query(q_xy, k=GWR_NEIGHBORS)
    bw = np.maximum(dist[:, GWR_BANDWIDTH_NEIGHBOR - 1], GWR_MIN_BANDWIDTH_KM)[:, None]
    w = np.exp(-(dist / bw) ** 2)
    z, p = st_z[idx], st_p[idx]
    wsum = w.sum(axis=1)
    zbar = (w * z).sum(axis=1) / wsum
    pbar = (w * p).sum(axis=1) / wsum
    dz = z - zbar[:, None]
    var = (w * dz * dz).sum(axis=1) / wsum
    cov = (w * dz * (p - pbar[:, None])).sum(axis=1) / wsum
    slope = np.where(var > 50.0 ** 2, cov / np.maximum(var, 1e-6), 0.0)
    slope = np.clip(slope, slope_lo, slope_hi)
    qz = np.clip(q_z, z.min(axis=1) - GWR_EXTRAP_BELOW_M, z.max(axis=1) + GWR_EXTRAP_ABOVE_M)
    return pbar + slope * (qz - zbar)


def grid_climatology(stns, key, glon, glat, gelev, slope_lo, slope_hi, clip_lo, clip_hi):
    """Station values (stns[i][key]) -> grid. Elevation regression (trend)
    plus a short-range residual correction -- same method as the
    Thanksgiving map: at each ~3 km cell, a distance-weighted regression of
    the value on elevation over the nearest stations, evaluated at the
    cell's own ETOPO elevation, then each station's residual from that fit
    spread back out with short-range weights so the grid honors the
    stations. Returns the grid (same shape as gelev), clipped."""
    st_xy = to_km([s["lon"] for s in stns], [s["lat"] for s in stns])
    st_z = np.array([s["elev_m"] for s in stns])
    st_p = np.array([s[key] for s in stns])
    tree = cKDTree(st_xy)

    q_xy = to_km(glon.ravel(), glat.ravel())
    trend = local_elevation_fit(tree, st_xy, st_z, st_p, q_xy, gelev.ravel(), slope_lo, slope_hi)

    # Residuals at the stations themselves, then spread with short-range
    # Gaussian weights; the nugget term pulls the correction toward zero
    # once a cell is well away from every station.
    st_trend = local_elevation_fit(tree, st_xy, st_z, st_p, st_xy, st_z, slope_lo, slope_hi)
    resid = st_p - st_trend
    dist, idx = tree.query(q_xy, k=RESID_NEIGHBORS)
    w = np.exp(-(dist / RESID_LENGTH_KM) ** 2)
    corr = (w * resid[idx]).sum(axis=1) / (w.sum(axis=1) + RESID_NUGGET)

    grid = (trend + corr).reshape(gelev.shape)
    grid = gaussian_filter(grid, sigma=FINAL_SMOOTH_SIGMA)
    return np.clip(grid, clip_lo, clip_hi)


# ---------------------------------------------------------------------------
# Basemap layers (see the Borders comment block above)
# ---------------------------------------------------------------------------
def load_land():
    with open(LAND_FILE) as f:
        data = json.load(f)
    return [shapely.set_precision(shape(feat["geometry"]), grid_size=COORD_SNAP_GRID_DEG)
            .simplify(GEOM_SIMPLIFY_TOLERANCE_DEG, preserve_topology=True)
            .segmentize(BORDER_DENSIFY_SEGMENT_DEG)
            for feat in data["features"] if feat.get("geometry")]


def load_lakes():
    with open(STATES_LAKES_FILE) as f:
        data = json.load(f)
    return [shapely.set_precision(shape(feat["geometry"]), grid_size=COORD_SNAP_GRID_DEG)
            .segmentize(BORDER_DENSIFY_SEGMENT_DEG)
            for feat in data["features"] if "Lake" in feat["properties"].get("featurecla", "")]


def load_boundary_lines(path, country_filter):
    with open(path) as f:
        data = json.load(f)
    return [shape(feat["geometry"]).segmentize(BORDER_DENSIFY_SEGMENT_DEG)
            for feat in data["features"] if country_filter(feat["properties"])]


def load_country_lines():
    return load_boundary_lines(
        ADMIN0_LINES_FILE,
        lambda props: props.get("adm0_left") in TARGET_COUNTRIES and props.get("adm0_right") in TARGET_COUNTRIES)


def load_state_lines(country_lines):
    """State/province lines with the stretch duplicating the US/Canada
    border trimmed out and offshore state-waters lines dropped -- same as
    ../western-us-noaa-outlooks/build_map.py's load_state_lines()."""
    lines = load_boundary_lines(ADMIN1_LINES_FILE, lambda props: props.get("adm0_name") in TARGET_COUNTRIES)
    country_buffer = unary_union(country_lines).buffer(STATE_COUNTRY_DEDUP_BUFFER_DEG)
    trimmed = [g for g in (line.difference(country_buffer) for line in lines) if not g.is_empty]
    with open(LAND_FILE) as f:
        land_data = json.load(f)
    land_union = unary_union([shape(feat["geometry"]) for feat in land_data["features"] if feat.get("geometry")])
    return [g for g in trimmed if g.distance(land_union) <= OFFSHORE_LINE_DISTANCE_DEG]


def build_map(min_seasons, output_path):
    poppins_reg = fm.FontProperties(fname=POPPINS_REG_PATH)
    poppins_med = fm.FontProperties(fname=POPPINS_MED_PATH)
    poppins_semibold = fm.FontProperties(fname=POPPINS_SEMIBOLD_PATH)
    poppins_bold = fm.FontProperties(fname=POPPINS_BOLD_PATH)

    if not DATA_FILE.exists():
        sys.exit(f"{DATA_FILE} not found -- run fetch_climatology.py first.")
    with open(DATA_FILE) as f:
        data = json.load(f)

    stns, span_lo, span_hi = compute_station_climo(data["stations"], min_seasons)
    if not stns:
        sys.exit("No stations met the minimum-seasons requirement.")
    snowy = [s for s in stns if s["snow_pct"] >= RARE_SEASON_PCT]
    days = np.array([s["first_day"] for s in snowy])
    print(f"{len(stns)} stations with >= {min_seasons} counted seasons ({span_lo}-{span_hi + 1}); "
          f"{len(stns) - len(snowy)} Rare (<{RARE_SEASON_PCT:.0f}% of seasons with snow)")
    print(f"50% first snowfall date, non-Rare stations: earliest {fmt_day(days.min())}, "
          f"median {fmt_day(np.median(days))}, latest {fmt_day(days.max())}")

    # ---- Terrain grid over the (padded) domain ----
    tlat, tlon, telev = load_terrain()
    lat_sel = (tlat >= LAT_MIN - GRID_PAD_DEG) & (tlat <= LAT_MAX + GRID_PAD_DEG)
    lon_sel = (tlon >= LON_MIN - GRID_PAD_DEG) & (tlon <= LON_MAX + GRID_PAD_DEG)
    glat_1d, glon_1d = tlat[lat_sel], tlon[lon_sel]
    gelev = np.maximum(telev[np.ix_(lat_sel, lon_sel)], 0.0)
    glon, glat = np.meshgrid(glon_1d, glat_1d)

    # Station elevation: ACIS metadata (ft) where present, else terrain.
    for s in stns:
        if s["elev_ft"] is not None:
            s["elev_m"] = s["elev_ft"] * 0.3048
        else:
            j, i = np.abs(glon_1d - s["lon"]).argmin(), np.abs(glat_1d - s["lat"]).argmin()
            s["elev_m"] = float(gelev[i, j])

    print(f"Gridding onto {glon.shape[1]}x{glon.shape[0]} terrain cells ...")
    # The date grid is built from non-Rare stations only: a Rare station's
    # "average" comes from a handful of snowy seasons (or none at all) and
    # would drag its neighbors' dates late. The percentage grid uses every
    # station, and is what decides where the map says Rare.
    # Clipped at the earliest station average: peaks above every station
    # otherwise extrapolate to mid-August, earlier than anything measured.
    day_grid = grid_climatology(snowy, "first_day", glon, glat, gelev,
                                -GWR_MAX_SLOPE_DAYS_PER_M, 0.0, float(days.min()), 365.0)
    pct_grid = grid_climatology(stns, "snow_pct", glon, glat, gelev,
                                0.0, GWR_MAX_SLOPE_PCT_PER_M, 0.0, 100.0)
    # Encode Rare as a value past the last date bin so one BoundaryNorm
    # colors both.
    RARE_VALUE = 400.0
    grid = np.where(pct_grid < RARE_SEASON_PCT, RARE_VALUE, day_grid)

    print("Loading basemap layers...")
    land_geoms = load_land()
    lake_geoms = load_lakes()
    land_union = unary_union(land_geoms)
    country_lines = load_country_lines()
    state_lines = load_state_lines(country_lines)

    # Shade land within MAX_STATION_DIST_KM of a qualifying station; the
    # rest of the land is drawn as hatched "no data".
    st_tree = cKDTree(to_km([s["lon"] for s in stns], [s["lat"] for s in stns]))

    def shade_mask(lon2d, lat2d):
        near = st_tree.query(to_km(lon2d.ravel(), lat2d.ravel()))[0].reshape(lon2d.shape) <= MAX_STATION_DIST_KM
        return near & shapely.contains_xy(land_union, lon2d, lat2d)

    inside = shade_mask(glon, glat)
    # Display grid: bilinear upsample, then mask at the finer resolution so
    # the shading meets the coastline cleanly.
    dlon_1d = np.linspace(glon_1d[0], glon_1d[-1], len(glon_1d) * DISPLAY_UPSAMPLE)
    dlat_1d = np.linspace(glat_1d[0], glat_1d[-1], len(glat_1d) * DISPLAY_UPSAMPLE)
    zf = (len(dlat_1d) / grid.shape[0], len(dlon_1d) / grid.shape[1])
    # Upsample the two continuous grids, then re-apply the Rare mask, so
    # the bilinear step never blends a date with the Rare sentinel.
    dgrid = np.where(zoom(pct_grid, zf, order=1) < RARE_SEASON_PCT, RARE_VALUE, zoom(day_grid, zf, order=1))
    dlon, dlat = np.meshgrid(dlon_1d, dlat_1d)
    shaded_d = shade_mask(dlon, dlat)
    grid_masked = np.ma.masked_where(~shaded_d, dgrid)
    nodata_d = shapely.contains_xy(land_union, dlon, dlat) & ~shaded_d
    in_frame = inside & (glon >= LON_MIN) & (glon <= LON_MAX) & (glat >= LAT_MIN) & (glat <= LAT_MAX)
    vis = grid[in_frame & (grid < RARE_VALUE)]
    print(f"Shaded date range in frame: {fmt_day(vis.min())} - {fmt_day(vis.max())}; "
          f"{100 * (grid[in_frame] >= RARE_VALUE).mean():.0f}% of shaded cells Rare")

    # ---- Label values: nearest grid cell, averaged over sample points ----
    def sample(g, lon, lat):
        return float(g[np.abs(glat_1d - lat).argmin(), np.abs(glon_1d - lon).argmin()])
    label_text = {}
    print("Label readout (nearest grid cell, averaged where a label covers several):")
    for name, lon_c, lat_c, samples in LABELS:
        pts = samples or [(lon_c, lat_c)]
        day = float(np.mean([sample(day_grid, lo, la) for lo, la in pts]))
        pct = float(np.mean([sample(pct_grid, lo, la) for lo, la in pts]))
        label_text[name] = "Rare" if pct < RARE_SEASON_PCT else fmt_day(day)
        print(f"  {name}: {label_text[name]} (avg {fmt_day(day)}, snow in {pct:.0f}% of seasons)")

    pc = ccrs.PlateCarree()
    proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                    satellite_height=4_000_000)

    fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN), dpi=FIG_DPI)
    fig.patch.set_facecolor("#f7f6f2")

    ax = fig.add_axes(AXES_RECT, projection=proj)
    ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=pc)
    ax.patch.set_facecolor("white")

    ax.add_geometries(land_geoms, crs=pc, facecolor="#e3e1da", edgecolor="none", linewidth=0, zorder=1)

    # Shaded grid -- pcolormesh (forward-projects each cell, so no gaps at
    # the frame's curved corners; see dew-point-storm-map's note), with
    # the fixed bins as a BoundaryNorm.
    cmap = ListedColormap(DAY_COLORS + [RARE_COLOR])
    norm = BoundaryNorm(DAY_BINS + [RARE_VALUE + 1], cmap.N)
    ax.pcolormesh(dlon_1d, dlat_1d, grid_masked, transform=pc, cmap=cmap, norm=norm,
                  shading="nearest", zorder=1.2, rasterized=True)

    # No-data land -- hatched gray, as a single filled contour of the
    # no-data mask (contourf carries hatching; pcolormesh doesn't).
    if nodata_d.any():
        plt.rcParams["hatch.color"] = NODATA_HATCH_COLOR
        plt.rcParams["hatch.linewidth"] = 0.6
        ax.contourf(dlon_1d, dlat_1d, nodata_d.astype(float), levels=[0.5, 1.5], colors=[NODATA_FILL],
                    hatches=[NODATA_HATCH], transform=pc, zorder=1.25)

    ax.add_geometries(lake_geoms, crs=pc, facecolor="white", edgecolor="#4a6b7a", linewidth=0.5, zorder=1.8)
    ax.add_geometries(land_geoms, crs=pc, facecolor="none", edgecolor="#4a6b7a", linewidth=0.8, zorder=1.9)
    ax.add_geometries(state_lines, crs=pc, facecolor="none", edgecolor="#5a4632", linewidth=0.9, zorder=2)
    ax.add_geometries(country_lines, crs=pc, facecolor="none", edgecolor="#3a2f21", linewidth=1.1, zorder=2.5)

    # Labels -- name centered on the point on a 50% black box, value (bold,
    # larger, no box) centered just above it. Repo default convention; see
    # blue-mountains-downslope-map. Rare areas show "Rare" as the value.
    geodetic_transform = pc._as_mpl_transform(ax)
    name_stroke = [pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))]
    value_stroke = [pe.withStroke(linewidth=2.2, foreground=(0, 0, 0, 0.9))]
    for name, lon_c, lat_c, _ in LABELS:
        t = ax.text(lon_c, lat_c, f" {name} ", fontsize=NAME_FONTSIZE, fontproperties=poppins_semibold,
                    color="white", ha="center", va="center", zorder=101, transform=geodetic_transform,
                    # Box pad is uniform, so keep it tiny (short box) and get the side
                    # padding from the space on each end of the name instead.
                    bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                              alpha=0.50, edgecolor="none"))
        t.set_path_effects(name_stroke)
        val_tr = offset_copy(geodetic_transform, fig=fig, x=0, y=VALUE_GAP_PT, units="points")
        v = ax.text(lon_c, lat_c, label_text[name], fontsize=VALUE_FONTSIZE, fontproperties=poppins_bold,
                    color="white", ha="center", va="bottom", zorder=102, transform=val_tr)
        v.set_path_effects(value_stroke)

    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.6)

    # Colorbar -- below the map, centered on the rendered map frame, one
    # evenly-sized block per date bin (half-month steps), dates labeled at
    # the block boundaries, then a separated tan "Rare" block at the end.
    fig.canvas.draw()
    frame_px = ax.get_window_extent()
    frame_left = frame_px.x0 / (FIG_WIDTH_IN * FIG_DPI)
    frame_right = frame_px.x1 / (FIG_WIDTH_IN * FIG_DPI)
    cbar_width, cbar_height = (frame_right - frame_left) * 0.66, 0.018
    cbar_left = (frame_left + frame_right) / 2 - cbar_width / 2
    cbar_bottom = 0.072

    n_bins = len(DAY_COLORS)
    rare_gap = 0.35  # gap before each of the Rare / No data blocks, in block widths
    nodata_w = 1.4   # "No data" is a longer label than one block
    total = n_bins + rare_gap + 1 + rare_gap + nodata_w
    date_w = cbar_width * n_bins / total
    cax = fig.add_axes([cbar_left, cbar_bottom, date_w, cbar_height])
    cax.imshow(np.arange(n_bins).reshape(1, -1), aspect="auto", cmap=ListedColormap(DAY_COLORS),
               norm=BoundaryNorm(np.arange(n_bins + 1) - 0.5, n_bins), extent=[0, n_bins, 0, 1])
    for x in range(1, n_bins):
        cax.axvline(x, color="#f7f6f2", linewidth=0.8)
    cax.set_yticks([])
    cax.set_xlim(0, n_bins)
    cax.set_xticks(range(1, n_bins))
    cax.set_xticklabels([f"{date(2001, m, d):%b} {d}" for m, d in DATE_EDGES])
    rax = fig.add_axes([cbar_left + cbar_width * (n_bins + rare_gap) / total, cbar_bottom,
                        cbar_width / total, cbar_height])
    rax.set_facecolor(RARE_COLOR)
    rax.set_yticks([])
    rax.set_xticks([0.5])
    rax.set_xlim(0, 1)
    rax.set_xticklabels(["Rare"])
    nax = fig.add_axes([cbar_left + cbar_width * (n_bins + rare_gap + 1 + rare_gap) / total, cbar_bottom,
                        cbar_width * nodata_w / total, cbar_height])
    nax.add_patch(Rectangle((0, 0), 1, 1, transform=nax.transAxes, facecolor=NODATA_FILL,
                            hatch=NODATA_HATCH, edgecolor=NODATA_HATCH_COLOR, linewidth=0))
    nax.set_yticks([])
    nax.set_xticks([0.5])
    nax.set_xlim(0, 1)
    nax.set_xticklabels(["No data"])
    for a in (cax, rax, nax):
        for spine in a.spines.values():
            spine.set_edgecolor("#8a887e")
            spine.set_linewidth(0.6)
        a.tick_params(labelsize=8.5, color="#8a887e", labelcolor="#2b2a26")
        for label in a.get_xticklabels():
            label.set_fontproperties(poppins_reg)
    fig.text(cbar_left + cbar_width + 0.01, cbar_bottom + cbar_height / 2,
             f"Rare: snow in <{RARE_SEASON_PCT:.0f}% of winters\n"
             f"No data: no station within {MAX_STATION_DIST_KM:.0f} km",
             fontsize=7.5, fontproperties=poppins_reg, color="#5a584f", ha="left", va="center")

    # Title & subtitle above the map
    fig.text(0.03, 0.978, "Pacific Northwest First Snowfall Date", fontsize=19,
             fontproperties=poppins_reg, color="#2b2a26", ha="left", va="top")
    fig.text(0.03, 0.938, f"Date by Which Half of Winters Have Had Measurable Snow (≥{SNOW_THRESHOLD_IN:.1f}\"), "
             f"{NORMALS_FIRST_SEASON}–{NORMALS_LAST_SEASON}",
             fontsize=12.5, fontproperties=poppins_med,
             color="#3a3835", ha="left", va="top")
    fig.text(0.03, 0.905,
             f"Gridded from {len(stns)} station records with ≥{min_seasons} of "
             f"{NORMALS_LAST_SEASON - NORMALS_FIRST_SEASON + 1} winters "
             f"(≥{min(min_seasons, MIN_SEASONS_COMBINED)} for combined nearby stations) + terrain",
             fontsize=10.5, fontproperties=poppins_reg, color="#5a584f", ha="left", va="top")

    fig.text(0.5, 0.012, "NOAA NCEI / RCC-ACIS daily station data, ETOPO 2022 terrain — Ingalls Weather",
             fontsize=9, fontproperties=poppins_reg, color="#8a887e", ha="center", va="bottom")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, facecolor=fig.get_facecolor(), dpi=FIG_DPI)
    plt.close(fig)
    print(f"Saved base map to {output_path}")

    # ---- Composite logo, top-right, snug inside the frame ----
    if LOGO_FILE.exists():
        base = Image.open(output_path).convert("RGB")
        bw, bh = base.size
        arr = np.array(base)
        y = bh // 2
        black_cols = [x for x in range(bw) if (arr[y, x] < 40).all()]
        x = bw // 2
        black_rows = [yy for yy in range(bh) if (arr[yy, x] < 40).all()]
        frame_right = max(black_cols) if black_cols else bw - 20
        frame_top = min(black_rows) if black_rows else 20

        logo = Image.open(LOGO_FILE).convert("RGB")
        target_w = int(bw * 0.08)
        target_h = int(logo.height * target_w / logo.width)
        logo_resized = logo.resize((target_w, target_h), Image.LANCZOS)

        pos = (frame_right - MAP_FRAME_INSET_PX - target_w, frame_top + MAP_FRAME_INSET_PX)
        base.paste(logo_resized, pos)
        base.save(output_path)
        print(f"Composited logo at {pos}")
    else:
        print(f"NOTE: logo not found at {LOGO_FILE}, skipping (map saved without logo).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build an Ingalls Weather Pacific Northwest first snowfall date map.")
    parser.add_argument("--min-seasons", type=int, default=DEFAULT_MIN_SEASONS,
                        help=f"Minimum counted seasons for a station to count (default {DEFAULT_MIN_SEASONS}).")
    parser.add_argument("--out", type=Path, default=None,
                        help="Output PNG path (default: output/first_snowfall.png).")
    args = parser.parse_args()

    build_map(args.min_seasons, args.out or (OUTPUT_DIR / "first_snowfall.png"))
