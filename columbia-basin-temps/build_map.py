"""
Columbia Basin Temperature Map -- canonical map builder
Ingalls Weather

Styled map of 2m temperatures -- or peak fire weather risk -- over the
Columbia Basin (same domain as ../droplet/columbia-basin-alerts-map/build_map.py:
North Bend, WA down to the Baker City, OR corridor), supporting four
forecast sources and four metrics:

  --source wm6-3km    WindBorne WeatherMesh-6, 3 km, fetched directly from
                       the WindBorne API (requires WB_API_KEY).
  --source hrrr        NOAA HRRR CONUS, 3 km, full native grid, via Herbie
                        (AWS Open Data / NOMADS -- no key needed).
  --source ecmwf-ifs    ECMWF IFS, 0.25 deg, full native grid, via Herbie
                        (ECMWF Open Data -- no key needed).
  --source ecmwf-aifs   ECMWF AIFS, 0.25 deg, full native grid, via Herbie
                        (ECMWF Open Data -- no key needed).

  --metric high   max hourly 2m temp, 8am-8pm local time (the daytime
                  window that reliably contains the daily peak)
  --metric low    min hourly 2m temp, 2am-9am local time (the pre-dawn
                  window that reliably contains the daily trough)
  --metric time   2m temp at one specific local hour, via --hour H (0-23)
  --metric fire   peak SPC-style fire weather risk (Elevated/Critical/
                  Extreme) over all 24 local hours -- wm6-3km only, see
                  FIRE_CATEGORIES and compute_fire_category_grid()
  --metric min_rh lowest 2m relative humidity over all 24 local hours --
                  wm6-3km only, same continuous colormap/colorbar style as
                  high/low/time (just %RH instead of temperature), see
                  RH_COLOR_TABLE and compute_min_rh_grid()

USAGE
-----
    python build_map.py                                    # WM-6 3km high, coming Sunday
    python build_map.py --source hrrr --metric low --date 2026-07-12
    python build_map.py --source ecmwf-ifs --metric time --hour 17 --date 2026-07-12
    python build_map.py --source ecmwf-aifs --date 2026-07-12
    python build_map.py --metric fire --date 2026-07-12
    python build_map.py --metric min_rh --date 2026-07-12

wm6-3km requires WB_API_KEY (see https://app.windbornesystems.com/api_tokens)
in the environment. hrrr/ecmwf-ifs/ecmwf-aifs need no API key -- Herbie
pulls each model's own free GRIB2 distribution directly (NOAA's for HRRR,
ECMWF's Open Data program for IFS/AIFS) via byte-range requests, so only
the temperature_2m record is downloaded from each file, not the whole
multi-GB archive. IFS publishes 3-hourly steps and AIFS 6-hourly, coarser
than wm6-3km/hrrr's hourly steps, so --metric time snaps to the nearest
step Herbie can actually fetch -- see snap_fxx_list().

--metric fire / --metric min_rh only support --source wm6-3km for now: they
need dewpoint_2m (and fire also wind_u_10m/wind_v_10m), which Herbie's
hrrr/ecmwf-ifs/ecmwf-aifs paths don't fetch (only temperature_2m).

To render from a previously-saved grid instead of fetching live (useful for
testing, or to avoid re-fetching), pass --file path/to/snapshot.npz -- see
fetch_wm6_3km() / fetch_hrrr() / fetch_ecmwf() / fetch_wm6_3km_24h() for
the npz layout.

REQUIRES (already checked into /maps at repo root, shared across all
Ingalls Weather map projects):
    admin1_boundary_lines.json, admin0_boundary_lines.json
  Sourced from raw.githubusercontent.com/martynafford/natural-earth-geojson
  (10m), clipped down to US/Canada/Mexico. These are Natural Earth's
  dedicated line datasets (not polygon outlines) because adjacent
  state/province polygons are simplified independently -- drawing their
  outlines directly produces two slightly different paths for the same
  real-world border. The line datasets store each border once, so
  neighboring regions share identical vertices.

    land_slim.json -- drawn outline-only (no fill) on top of the
  temperature raster so the Puget Sound coastline reads clearly without
  hiding the temperature color over water.

    washington_roads.geojson, oregon_roads.geojson, idaho_roads_north.geojson
  -- motorway + trunk highways, same source/styling as
  ../droplet/columbia-basin-alerts-map/build_map.py.

Logo is read from /assets/ingalls_weather_logo.png at repo root.
"""

import argparse
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

# cfgrib's xr.merge (used when Herbie loads a GRIB2 subset) warns about a
# future xarray default that doesn't affect a single-variable subset like
# ours -- harmless noise on every hrrr/ecmwf-ifs/ecmwf-aifs fetch.
warnings.filterwarnings("ignore", message="In a future version of xarray.*compat", category=FutureWarning)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.colors import Normalize, LinearSegmentedColormap, to_rgb
from matplotlib.patches import Patch
from matplotlib.transforms import offset_copy
import numpy as np
import requests
import jwt
import zarr
from scipy.interpolate import griddata
from herbie import Herbie

import cartopy.crs as ccrs
from shapely.geometry import shape
from PIL import Image

# ---------------------------------------------------------------------------
# Paths (relative to this script's location: columbia-basin-temps/)
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
MAPS_DIR = REPO_ROOT / "maps"
ASSETS_DIR = REPO_ROOT / "assets"
THIS_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = THIS_DIR / "output"

# Land outline + admin lines + roads are identical from one run to the
# next -- only the temperature raster underneath actually changes -- but
# drawing them (motorway/trunk alone: ~30,000 road line segments) was
# measured at ~18s of this project's ~22s render. Rendered once into a
# cached *transparent* RGBA raster and imshow-ed back on top of the live
# temperature layer on every subsequent run, instead of re-adding
# thousands of vector geometries -- see _get_basemap_overlay(). This
# project has a single fixed region/extent (unlike the REGIONS-dict
# projects that also use this technique), so there's just one cache
# entry, not one per region. Not committed to git (regenerable build
# output, like the rendered PNGs); see _basemap_cache_key() for the
# self-healing invalidation story.
BASEMAP_CACHE_DIR = THIS_DIR / "basemap_cache"

ADMIN1_LINES_FILE = MAPS_DIR / "admin1_boundary_lines.json"
ADMIN0_LINES_FILE = MAPS_DIR / "admin0_boundary_lines.json"
LAND_FILE = MAPS_DIR / "land_slim.json"
ROAD_FILES = ["washington_roads.geojson", "oregon_roads.geojson", "idaho_roads_north.geojson"]
LOGO_FILE = ASSETS_DIR / "ingalls_weather_logo.png"

MOTORWAY_TYPES = {"motorway", "motorway_link"}
TRUNK_TYPES = {"trunk", "trunk_link"}
MOTORWAY_COLOR = "#8FB8E0"  # pastel blue
TRUNK_COLOR = "#F2B880"     # pastel orange

POPPINS_REG_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf"
POPPINS_MED_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Medium.ttf"
POPPINS_SEMIBOLD_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-SemiBold.ttf"
POPPINS_BOLD_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"

# ---------------------------------------------------------------------------
# Data sources
# ---------------------------------------------------------------------------
WB_BASE = "https://api.windbornesystems.com/forecasts/v1/wm-6-3km"
SOURCE_LABELS = {
    "wm6-3km": "WeatherMesh-6 3 km",
    "rtma": "NOAA RTMA 2.5 km analysis",
    "hrrr": "NOAA HRRR 3 km",
    "ecmwf-ifs": "ECMWF IFS 0.25°",
    "ecmwf-aifs": "ECMWF AIFS 0.25°",
}
SOURCES = ["wm6-3km", "hrrr", "ecmwf-ifs", "ecmwf-aifs", "rtma"]
METRICS = ["high", "low", "time", "fire", "min_rh"]

LOCAL_TZ = ZoneInfo("America/Los_Angeles")
# Local-hour windows used to reduce a day's hourly temps to a single high or
# low without needing every one of the 24 hourly grids (wm6-3km's hourly
# fetches are ~90 MB each). "high" reliably contains the daily peak; "low"
# reliably contains the pre-dawn trough. A true overnight low spanning
# midnight isn't captured -- see the README.
HIGH_WINDOW = (8, 20)
LOW_WINDOW = (2, 9)

# --metric fire -- SPC's Fire Weather Outlook criteria: sustained 10m wind,
# 2m relative humidity (from temperature_2m/dewpoint_2m via the Magnus
# formula), and 2m temperature must all cross their thresholds at once in
# some hour of the day. (SPC's own criteria also require this to hold for
# >= 3 consecutive hours; this script doesn't enforce that minimum duration.)
# RH thresholds are regional (SPC publishes a critical-RH-by-region map);
# this domain sits in the Columbia Basin's own "<=20%" critical band per
# that map, so RH thresholds below are fixed to that region rather than
# sampled per-pixel -- the western fringe of this map's domain (Portland/
# Salem/Puget Sound, west of the Cascades) is technically in a more humid
# (<=25%/<=30%) SPC region, so fire risk there may be modestly
# under-reported. (level, wind_mph_min, rh_pct_max, temp_f_min):
FIRE_CATEGORIES = [
    (1, 15, 25, 55),  # Elevated
    (2, 20, 20, 60),  # Critical
    (3, 30, 13, 70),  # Extreme ("Extremely Critical" in SPC's own wording)
]
FIRE_CATEGORY_NAMES = {0: "None", 1: "Elevated", 2: "Critical", 3: "Extreme"}
FIRE_CATEGORY_COLORS = {1: "#E8C468", 2: "#FF3B30", 3: "#E066FF"}
MPS_TO_MPH = 2.236936

# --metric min_rh -- fixed 0-100% RH color scale (not rescaled per map, same
# principle as TEMP_COLOR_TABLE): dry reads red/orange, wet reads blue,
# through yellow/green in between. (pct, [R, G, B]) control points.
RH_COLOR_TABLE = [
    (0, [120, 20, 20]),
    (10, [178, 34, 34]),
    (20, [217, 91, 36]),
    (30, [242, 152, 54]),
    (40, [244, 196, 83]),
    (50, [230, 219, 116]),
    (60, [175, 209, 117]),
    (70, [104, 189, 138]),
    (80, [58, 158, 173]),
    (90, [44, 113, 181]),
    (100, [43, 72, 156]),
]
RH_PCT_MIN = RH_COLOR_TABLE[0][0]
RH_PCT_MAX = RH_COLOR_TABLE[-1][0]


def build_rh_colormap():
    span = RH_PCT_MAX - RH_PCT_MIN
    stops = [((p - RH_PCT_MIN) / span, [c / 255 for c in rgb]) for p, rgb in RH_COLOR_TABLE]
    return LinearSegmentedColormap.from_list("ingalls_rh", stops, N=256)

# hrrr/ecmwf-ifs/ecmwf-aifs are fetched at full native resolution, straight
# from each model's own free distribution, via Herbie (byte-range GRIB2
# subsetting -- only the temperature_2m record is pulled from each file,
# not the whole multi-GB archive):
#   hrrr        NOAA HRRR CONUS, hourly steps, from AWS Open Data / NOMADS
#   ecmwf-ifs   ECMWF IFS 0.25 deg, 3-hourly steps, from ECMWF Open Data
#   ecmwf-aifs  ECMWF AIFS 0.25 deg, 6-hourly steps, from ECMWF Open Data
# The coarser IFS/AIFS step sizes mean requested local hours are snapped to
# the nearest available step -- see snap_fxx_list().
ECMWF_MODEL_NAMES = {"ecmwf-ifs": "ifs", "ecmwf-aifs": "aifs"}
ECMWF_STEP_HOURS = {"ecmwf-ifs": 3, "ecmwf-aifs": 6}

# ---------------------------------------------------------------------------
# Figure geometry. AXES_RECT leaves extra room below the map (compared to a
# full-bleed map area) for the off-map colorbar + attribution.
# MAP_FRAME_INSET_PX positions the logo snug inside the map frame's
# lower-right corner.
# ---------------------------------------------------------------------------
FIG_WIDTH_IN, FIG_HEIGHT_IN = 10, 8.9
FIG_DPI = 200
AXES_RECT = [0.035, 0.15, 0.93, 0.75]  # [left, bottom, width, height], figure fraction
MAP_FRAME_INSET_PX = 22

# ---------------------------------------------------------------------------
# Map domain -- same extent as ../droplet/columbia-basin-alerts-map/build_map.py
# (North Bend, WA down to the Baker City, OR corridor).
# ---------------------------------------------------------------------------
LON_MIN, LON_MAX = -123.3, -116.2
LAT_MIN, LAT_MAX = 44.4, 48.0
CENTER_LON, CENTER_LAT = -119.75, 46.2

# Degrees beyond the plotted extent to keep when cropping wm6-3km's fetched
# (curvilinear) grid, so the regular (and itself padded, see
# RESAMPLE_PAD_DEG below) grid has real data to interpolate from all the
# way to its own edges.
FETCH_PAD_DEG = 2.0

# The source grid is curvilinear (the model's native projection warped into
# lat/lon), which leaves rendering gaps at the corners of a NearsidePerspective
# frame -- both for pcolormesh (a reprojected QuadMesh) and, it turns out,
# imshow too, unless the resampled raster itself extends past the plotted
# extent. cartopy warps imshow's raster into the map projection by inverse-
# projecting each screen pixel back to lon/lat and sampling the source array;
# right at the requested extent's edge that inverse lookup can land a hair
# outside the source array's bounds and get masked out. Resampling onto a
# regular grid that's padded beyond LON_MIN/MAX/LAT_MIN/MAX (then still
# cropping the *view* to the unpadded extent via ax.set_extent) gives that
# lookup a margin to sample from, so no corner goes unfilled.
RESAMPLE_NX, RESAMPLE_NY = 500, 400
RESAMPLE_PAD_DEG = 1.5

# ---------------------------------------------------------------------------
# Square layout -- the default for the temperature maps (high/low/time/rtma).
# Same canvas and frame as ../i84-snow-depth-map/, zoomed to the Cascades
# crest and east. --wide, and fire/min_rh, keep the geometry above.
# Applied by use_square_layout(), which rebinds the module-level constants.
# ---------------------------------------------------------------------------
SQUARE_LAYOUT = {
    "FIG_HEIGHT_IN": 10,
    "AXES_RECT": [0.03, 0.135, 0.94, 0.765],  # left edge lines up with the title
    "LON_MIN": -122.25, "LON_MAX": -116.2,
    "LAT_MIN": 44.55, "LAT_MAX": 47.95,
    "CENTER_LON": -119.225, "CENTER_LAT": 46.25,
    "BASEMAP_CACHE_TAG": "overlay_square",
}
BASEMAP_CACHE_TAG = "overlay"
# TEMP_LABELS closer than this to the frame (or outside it) are left off.
LABEL_EDGE_DEG = 0.15

# Same city list (and left/right sides) as ../droplet/columbia-basin-alerts-map/build_map.py,
# extended with additional cities across the widened domain.
CITIES = [
    ("Spokane", -117.4260, 47.6588, "right"),
    ("Seattle", -122.3321, 47.6062, "right"),
    ("Wenatchee", -120.3103, 47.4235, "right"),
    ("Tacoma", -122.4443, 47.2529, "right"),
    ("Moses Lake", -119.2781, 47.1301, "left"),
    ("Ritzville", -118.3766, 47.1289, "right"),
    ("Ellensburg", -120.5478, 46.9965, "left"),
    ("Othello", -119.1717, 46.8273, "left"),
    ("Pullman", -117.1817, 46.7298, "left"),
    ("Yakima", -120.5059, 46.6021, "right"),
    ("Packwood", -121.6733, 46.6088, "right"),
    ("Dayton", -117.9762, 46.3212, "right"),
    ("Prosser", -119.7686, 46.2532, "left"),
    ("Kennewick", -119.1372, 46.2112, "right"),
    ("Walla Walla", -118.3430, 46.0646, "right"),
    ("Goldendale", -120.8215, 45.8210, "left"),
    ("Boardman", -119.7006, 45.8393, "left"),
    ("Hermiston", -119.2895, 45.8404, "right"),
    ("Pendleton", -118.7879, 45.6721, "right"),
    ("The Dalles", -121.1787, 45.5946, "left"),
    ("La Grande", -118.0877, 45.3246, "right"),
    ("Condon", -120.1837, 45.2373, "left"),
    ("Portland", -122.6784, 45.5152, "left"),
    ("Salem", -123.0351, 44.9429, "right"),
    ("Longview", -122.9382, 46.1382, "right"),
    ("Olympia", -122.9007, 47.0379, "right"),
    ("Maupin", -121.0793, 45.1748, "left"),
    ("Centralia", -122.9542, 46.7162, "right"),
    ("Davenport", -118.1489, 47.6543, "left"),
    ("Heppner", -119.5528, 45.3554, "right"),
    ("Lewiston", -117.0177, 46.4165, "right"),
    ("Baker City", -117.8344, 44.7749, "right"),
    ("Madras", -121.1290, 44.6338, "right"),
    ("Enterprise", -117.2782, 45.4271, "right"),
]

# Labels on the temperature maps (high/low/time/rtma), in the repo's default
# style (CLAUDE.md, "Default map labeling"): (name, lon, lat, nudge in points,
# sample points). None samples at the label point. A shorter list than CITIES
# because these labels are bigger.
TRI_CITIES = [(-119.1372, 46.2112), (-119.1006, 46.2396), (-119.2845, 46.2857)]
TEMP_LABELS = [
    ("Spokane", -117.4260, 47.6588, 0, None),
    ("Seattle", -122.3321, 47.6062, 0, None),
    ("Wenatchee", -120.3103, 47.4235, 0, None),
    ("Moses Lake", -119.2781, 47.1301, 0, None),
    ("Ritzville", -118.3766, 47.1289, 0, None),
    ("Olympia", -122.9007, 47.0379, 0, None),
    ("Ellensburg", -120.5478, 46.9965, 0, None),
    ("Pullman", -117.1817, 46.7298, 0, None),
    ("Packwood", -121.6733, 46.6088, 0, None),
    ("Yakima", -120.5059, 46.6021, 0, None),
    ("Othello", -119.1717, 46.8273, -10, None),
    ("Sunnyside", -120.0087, 46.3237, 0, None),
    ("Tri-Cities", -119.1741, 46.2455, 0, TRI_CITIES),
    ("Walla Walla", -118.3430, 46.0646, 0, None),
    ("Hermiston", -119.2895, 45.8404, 6, None),
    ("Pendleton", -118.7879, 45.6721, -10, None),
    ("The Dalles", -121.1787, 45.5946, 0, None),
    ("Portland", -122.6784, 45.5152, 0, None),
    ("Enterprise", -117.2782, 45.4271, 0, None),
    ("La Grande", -118.0877, 45.3246, 0, None),
    ("Condon", -120.1837, 45.2373, 0, None),
    ("Salem", -123.0351, 44.9429, 0, None),
    ("Baker City", -117.8344, 44.7749, 0, None),
    ("Madras", -121.1290, 44.6338, 0, None),
]

# ---------------------------------------------------------------------------
# Temperature color table -- a fixed Kelvin-to-RGB enhancement curve (not
# rescaled per map) so the same color always means the same absolute
# temperature across every map this script renders. (K, [R, G, B]) control
# points; the source table's alpha channel is constant (fully opaque) and
# is dropped here.
# ---------------------------------------------------------------------------
TEMP_COLOR_TABLE = [
    (205.53962824635747, [20, 1, 11]),
    (220.54105933801642, [72, 2, 42]),
    (223.30970412365585, [114, 5, 69]),
    (226.07834890929527, [156, 7, 95]),
    (228.8469936949347, [190, 31, 133]),
    (231.61563848057412, [216, 33, 184]),
    (234.38428326621354, [224, 94, 226]),
    (237.15292805185297, [208, 143, 208]),
    (239.9215728374924, [198, 174, 206]),
    (242.71111221757047, [177, 149, 200]),
    (245.48274194527255, [153, 122, 186]),
    (248.25437167297463, [120, 90, 160]),
    (251.02600140067673, [95, 67, 136]),
    (253.7976311283788, [75, 44, 128]),
    (256.5692608560809, [52, 34, 130]),
    (259.2740222360249, [44, 54, 150]),
    (262.11252031148507, [62, 73, 174]),
    (264.88415003918715, [79, 90, 198]),
    (267.13811875987665, [90, 128, 206]),
    (269.1251668409579, [100, 165, 214]),
    (271.1122149220392, [94, 194, 212]),
    (273.0992630031204, [40, 142, 160]),
    (275.0863110842017, [24, 105, 120]),
    (279.0604072463642, [28, 108, 79]),
    (283.03450340852675, [39, 132, 85]),
    (286.97216346781227, [60, 150, 83]),
    (289.741977590991, [112, 172, 91]),
    (292.5117917141697, [159, 190, 91]),
    (295.2816058373485, [208, 200, 84]),
    (298.0514199605272, [204, 172, 70]),
    (300.8212340837059, [212, 146, 61]),
    (303.5910482068847, [218, 121, 35]),
    (306.3608623300634, [208, 90, 31]),
    (309.13067645324213, [216, 59, 32]),
    (311.9004905764209, [182, 32, 7]),
    (314.6703046995996, [142, 36, 19]),
    (317.44011882277835, [102, 23, 10]),
    (320.20993294595706, [142, 15, 54]),
    (322.9797470691358, [194, 50, 94]),
    (325.74956119231456, [216, 120, 149]),
    (332.71070543555834, [204, 16, 171]),
]
TEMP_KMIN = TEMP_COLOR_TABLE[0][0]
TEMP_KMAX = TEMP_COLOR_TABLE[-1][0]


def build_temp_colormap():
    span = TEMP_KMAX - TEMP_KMIN
    stops = [((k - TEMP_KMIN) / span, [c / 255 for c in rgb]) for k, rgb in TEMP_COLOR_TABLE]
    return LinearSegmentedColormap.from_list("ingalls_temp", stops, N=256)


def f_to_k(f):
    return (f - 32) * 5 / 9 + 273.15


def k_to_f(k):
    return (k - 273.15) * 9 / 5 + 32


def f_to_c(f):
    return (f - 32) * 5 / 9


def c_to_f(c):
    return c * 9 / 5 + 32


RESAMPLE_LON_MIN, RESAMPLE_LON_MAX = LON_MIN - RESAMPLE_PAD_DEG, LON_MAX + RESAMPLE_PAD_DEG
RESAMPLE_LAT_MIN, RESAMPLE_LAT_MAX = LAT_MIN - RESAMPLE_PAD_DEG, LAT_MAX + RESAMPLE_PAD_DEG


def resample_to_regular_grid(lat, lon, values, method="linear"):
    """Interpolate a (lat, lon, values) grid -- curvilinear (wm6-3km, hrrr)
    or already-regular but on different axes (ecmwf-ifs/aifs) -- onto a
    single common regular lat/lon grid padded past the map's plotted extent
    (see RESAMPLE_PAD_DEG), so every source renders through the same
    downstream code regardless of its native projection. Returns
    values_2d, indexed [lat, lon] ascending. Use method="nearest" for
    categorical data (e.g. fire weather risk level) where blending
    adjacent categories via linear interpolation would invent
    in-between values that were never actually assigned."""
    reg_lon = np.linspace(RESAMPLE_LON_MIN, RESAMPLE_LON_MAX, RESAMPLE_NX)
    reg_lat = np.linspace(RESAMPLE_LAT_MIN, RESAMPLE_LAT_MAX, RESAMPLE_NY)
    reg_lon_grid, reg_lat_grid = np.meshgrid(reg_lon, reg_lat)
    points = np.column_stack([np.ravel(lon), np.ravel(lat)])
    regridded = griddata(points, np.ravel(values), (reg_lon_grid, reg_lat_grid), method=method)
    nan_mask = np.isnan(regridded)
    if nan_mask.any():
        regridded[nan_mask] = griddata(points, np.ravel(values),
                                        (reg_lon_grid[nan_mask], reg_lat_grid[nan_mask]), method="nearest")
    return regridded


def sample_native(lat, lon, values, lon_pt, lat_pt):
    """Nearest native grid point to a place -- no interpolation."""
    d = (lat - lat_pt) ** 2 + ((lon - lon_pt) * np.cos(np.radians(lat_pt))) ** 2
    return values[np.unravel_index(d.argmin(), d.shape)]


def sample_grid_value(value_grid, lon_pt, lat_pt):
    """Nearest value in the regular RESAMPLE_NX x RESAMPLE_NY grid to a point."""
    col = round((lon_pt - RESAMPLE_LON_MIN) / (RESAMPLE_LON_MAX - RESAMPLE_LON_MIN) * (RESAMPLE_NX - 1))
    row = round((lat_pt - RESAMPLE_LAT_MIN) / (RESAMPLE_LAT_MAX - RESAMPLE_LAT_MIN) * (RESAMPLE_NY - 1))
    col = min(max(col, 0), RESAMPLE_NX - 1)
    row = min(max(row, 0), RESAMPLE_NY - 1)
    return value_grid[row, col]


def metric_local_hour_window(metric, hour):
    """Local-hour (start, end) inclusive window to reduce over for a given
    metric. For "time", start == end (a single hour)."""
    if metric == "high":
        return HIGH_WINDOW
    if metric == "low":
        return LOW_WINDOW
    return hour, hour


# ---------------------------------------------------------------------------
# wm6-3km (WindBorne API)
# ---------------------------------------------------------------------------
def sign_jwt(api_key):
    return jwt.encode({"iat": int(time.time())}, api_key, algorithm="HS256")


def wb_get(path, api_key, **params):
    token = sign_jwt(api_key)
    resp = requests.get(f"{WB_BASE}/{path}", headers={"Authorization": f"Bearer {token}"},
                         params=params, timeout=30)
    resp.raise_for_status()
    return resp.json()


def local_window_valid_times(date, start_hour, end_hour):
    """UTC valid times for each local hour in [start_hour, end_hour] on `date`."""
    times = []
    for h in range(start_hour, end_hour + 1):
        local_dt = datetime(date.year, date.month, date.day, h, tzinfo=LOCAL_TZ)
        times.append(local_dt.astimezone(ZoneInfo("UTC")))
    return times


def fetch_wm6_3km(date, metric, hour, api_key):
    """Fetch hourly temperature_2m grids spanning the local-hour window the
    requested metric needs, crop to the map bbox, and reduce. Returns
    (lat_2d, lon_2d, temp_k_2d, {"kind": "init", "value": init_time})."""
    start_hour, end_hour = metric_local_hour_window(metric, hour)

    run_info = wb_get("run_information", api_key)
    forecast_zero = datetime.fromisoformat(run_info["forecast_zero"].replace("Z", "+00:00"))
    init_time = run_info["initialization_time"]
    available_hours = {a["forecast_hour"] for a in run_info["available"]}

    valid_times = local_window_valid_times(date, start_hour, end_hour)
    lat = lon = None
    reduced_temp_k = None
    r0 = r1 = c0 = c1 = None

    for valid_time in valid_times:
        forecast_hour = round((valid_time - forecast_zero).total_seconds() / 3600)
        if forecast_hour not in available_hours:
            sys.exit(f"Forecast hour {forecast_hour} (valid {valid_time.isoformat()}) "
                      f"is not yet available from run {init_time}. wm-6-3km's horizon "
                      f"may not reach the requested date yet -- try again closer to it.")
        url_info = wb_get("gridded", api_key, variable="all", domain="conus", format="zarr",
                           as_url="true", initialization_time=init_time,
                           forecast_hour=forecast_hour, time=valid_time.strftime("%Y-%m-%dT%H:%M:%SZ"))
        print(f"Fetching forecast hour {forecast_hour} (valid {valid_time.isoformat()}) ...")
        resp = requests.get(url_info["url"], timeout=60)
        resp.raise_for_status()
        # zarr's ZipStore needs a real path, not an in-memory buffer, so the
        # downloaded archive is spooled to a temp file first.
        with tempfile.NamedTemporaryFile(suffix=".zip") as tf:
            tf.write(resp.content)
            tf.flush()
            store = zarr.storage.ZipStore(tf.name, mode="r")
            g = zarr.open(store, mode="r")
            if lat is None:
                lat = g["latitude"][:]
                lon = g["longitude"][:]
                mask = ((lon >= LON_MIN - FETCH_PAD_DEG) & (lon <= LON_MAX + FETCH_PAD_DEG) &
                        (lat >= LAT_MIN - FETCH_PAD_DEG) & (lat <= LAT_MAX + FETCH_PAD_DEG))
                rows = np.where(mask.any(axis=1))[0]
                cols = np.where(mask.any(axis=0))[0]
                r0, r1 = rows.min(), rows.max() + 1
                c0, c1 = cols.min(), cols.max() + 1
                lat, lon = lat[r0:r1, c0:c1], lon[r0:r1, c0:c1]
                fill = np.inf if metric == "low" else -np.inf
                reduced_temp_k = np.full(lat.shape, fill, dtype=np.float32)
            hour_temp_k = g["temperature_2m"][r0:r1, c0:c1]
            reduced_temp_k = (np.minimum if metric == "low" else np.maximum)(reduced_temp_k, hour_temp_k)
            store.close()

    return lat, lon, reduced_temp_k, {"kind": "init", "value": init_time}


def fetch_wm6_3km_24h(date, api_key):
    """Fetch all 24 local-hour grids for `date`, cropped to the map bbox,
    pulling the four surface variables the day-long metrics need:
    temperature_2m, dewpoint_2m, wind_u_10m, wind_v_10m (--metric fire uses
    all four; --metric min_rh only temperature_2m/dewpoint_2m). Returns
    (lat_2d, lon_2d, temp_k_3d, dewpoint_k_3d, wind_u_3d, wind_v_3d,
    {"kind": "init", "value": init_time}), with the hourly arrays stacked
    [hour, lat, lon] in local-hour (0-23) order."""
    run_info = wb_get("run_information", api_key)
    forecast_zero = datetime.fromisoformat(run_info["forecast_zero"].replace("Z", "+00:00"))
    init_time = run_info["initialization_time"]
    available_hours = {a["forecast_hour"] for a in run_info["available"]}

    valid_times = local_window_valid_times(date, 0, 23)
    lat = lon = None
    r0 = r1 = c0 = c1 = None
    temp_stack, dewpoint_stack, u_stack, v_stack = [], [], [], []

    skipped = 0
    for valid_time in valid_times:
        forecast_hour = round((valid_time - forecast_zero).total_seconds() / 3600)
        if forecast_hour not in available_hours:
            if forecast_hour < 0:
                # Local hour already elapsed relative to this run's
                # forecast_zero (e.g. a same-day request made after the
                # run started) -- nothing to forecast for a time that's
                # already past, so just skip it rather than erroring.
                skipped += 1
                continue
            sys.exit(f"Forecast hour {forecast_hour} (valid {valid_time.isoformat()}) "
                      f"is not yet available from run {init_time}. wm-6-3km's horizon "
                      f"may not reach the requested date yet -- try again closer to it.")
        url_info = wb_get("gridded", api_key, variable="all", domain="conus", format="zarr",
                           as_url="true", initialization_time=init_time,
                           forecast_hour=forecast_hour, time=valid_time.strftime("%Y-%m-%dT%H:%M:%SZ"))
        print(f"Fetching forecast hour {forecast_hour} (valid {valid_time.isoformat()}) ...")
        resp = requests.get(url_info["url"], timeout=60)
        resp.raise_for_status()
        with tempfile.NamedTemporaryFile(suffix=".zip") as tf:
            tf.write(resp.content)
            tf.flush()
            store = zarr.storage.ZipStore(tf.name, mode="r")
            g = zarr.open(store, mode="r")
            if lat is None:
                lat_full = g["latitude"][:]
                lon_full = g["longitude"][:]
                mask = ((lon_full >= LON_MIN - FETCH_PAD_DEG) & (lon_full <= LON_MAX + FETCH_PAD_DEG) &
                        (lat_full >= LAT_MIN - FETCH_PAD_DEG) & (lat_full <= LAT_MAX + FETCH_PAD_DEG))
                rows = np.where(mask.any(axis=1))[0]
                cols = np.where(mask.any(axis=0))[0]
                r0, r1 = rows.min(), rows.max() + 1
                c0, c1 = cols.min(), cols.max() + 1
                lat, lon = lat_full[r0:r1, c0:c1], lon_full[r0:r1, c0:c1]
            temp_stack.append(np.array(g["temperature_2m"][r0:r1, c0:c1]))
            dewpoint_stack.append(np.array(g["dewpoint_2m"][r0:r1, c0:c1]))
            u_stack.append(np.array(g["wind_u_10m"][r0:r1, c0:c1]))
            v_stack.append(np.array(g["wind_v_10m"][r0:r1, c0:c1]))
            store.close()

    if skipped:
        print(f"Note: {skipped} local hour(s) of {date} already elapsed relative to this "
              f"run's forecast_zero -- reducing over the remaining {24 - skipped} hour(s) only.")

    return (lat, lon, np.stack(temp_stack), np.stack(dewpoint_stack),
            np.stack(u_stack), np.stack(v_stack), {"kind": "init", "value": init_time})


def compute_rh_pct(temp_k, dewpoint_k):
    """Relative humidity (%) via the Magnus/August-Roche-Magnus formula from
    temperature_2m/dewpoint_2m (both already Kelvin in wm6-3km's output)."""
    temp_c = temp_k - 273.15
    dewpoint_c = dewpoint_k - 273.15
    return (100 * np.exp((17.625 * dewpoint_c) / (243.04 + dewpoint_c))
            / np.exp((17.625 * temp_c) / (243.04 + temp_c)))


def compute_fire_category_grid(temp_k_3d, dewpoint_k_3d, wind_u_3d, wind_v_3d):
    """Reduce a day's hourly (temperature, dewpoint, wind_u, wind_v) stacks
    -- each [hour, lat, lon] -- to a single peak fire-weather risk level per
    cell (0=None, 1=Elevated, 2=Critical, 3=Extreme), per FIRE_CATEGORIES:
    a cell reaches a level once that level's wind/RH/temperature thresholds
    are all met simultaneously in any single hour of the stack (no minimum
    duration)."""
    temp_f = k_to_f(temp_k_3d)
    rh_pct = compute_rh_pct(temp_k_3d, dewpoint_k_3d)
    wind_mph = np.sqrt(wind_u_3d ** 2 + wind_v_3d ** 2) * MPS_TO_MPH

    category_grid = np.zeros(temp_f.shape[1:], dtype=int)
    for level, wind_min, rh_max, temp_min in FIRE_CATEGORIES:
        meets_hour = (wind_mph >= wind_min) & (rh_pct <= rh_max) & (temp_f >= temp_min)
        category_grid = np.maximum(category_grid, np.where(meets_hour.any(axis=0), level, 0))

    return category_grid


def compute_min_rh_grid(temp_k_3d, dewpoint_k_3d):
    """Reduce a day's hourly (temperature, dewpoint) stacks -- each
    [hour, lat, lon] -- to the day's lowest relative humidity (%) per cell."""
    return compute_rh_pct(temp_k_3d, dewpoint_k_3d).min(axis=0)


# ---------------------------------------------------------------------------
# hrrr / ecmwf-ifs / ecmwf-aifs -- full native-resolution GRIB2, fetched
# directly from each model's own free distribution via Herbie (byte-range
# subsetting, so only the temperature_2m record is pulled from each file).
# ---------------------------------------------------------------------------

# Herbie's default source list still tries Utah CHPC's Pando archive
# (pando-rgw01/02.chpc.utah.edu) for HRRR, which its own maintainers say is
# "being reduced" now that NOAA publishes HRRR directly on AWS Open Data --
# confirmed dead (connection reset on both hosts). Pinning the priority
# list to the sources NOAA/Utah both point people at now skips Pando
# entirely instead of hanging on it before falling through. ECMWF (ifs/
# aifs) isn't affected -- that comes from ECMWF's own Open Data
# distribution, not Pando -- so this only applies to the HRRR calls below.
HRRR_SOURCE_PRIORITY = ["aws", "nomads", "google"]


def select_hrrr_run(valid_times):
    """Most recent HRRR init (UTC, on the hour) whose forecast horizon
    covers every valid_time -- synoptic-hour cycles (00/06/12/18z) run out
    to 48h, other hourly cycles only to 18h."""
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for lookback in range(30):
        candidate = now - timedelta(hours=lookback)
        fxxs = [round((vt - candidate).total_seconds() / 3600) for vt in valid_times]
        if min(fxxs) < 0:
            continue
        horizon = 48 if candidate.hour % 6 == 0 else 18
        if max(fxxs) > horizon:
            continue
        if Herbie(candidate.replace(tzinfo=None), model="hrrr", product="sfc", fxx=min(fxxs),
                  priority=HRRR_SOURCE_PRIORITY, verbose=False).grib is not None:
            return candidate
    sys.exit("Could not find an HRRR run covering the requested date/window on NOAA's servers.")


def select_ecmwf_run(model, valid_times, step_hours):
    """Most recent ECMWF Open Data cycle (00/06/12/18z) whose forecast
    covers every valid_time. IFS/AIFS runs out to 144h/360h, far beyond
    what this script's --date range needs, so horizon isn't the limiting
    factor -- just how recently a run has finished processing."""
    now = datetime.now(timezone.utc)
    latest_cycle = now.replace(hour=(now.hour // 6) * 6, minute=0, second=0, microsecond=0)
    for lookback_cycles in range(40):
        candidate = latest_cycle - timedelta(hours=6 * lookback_cycles)
        fxxs = [round((vt - candidate).total_seconds() / 3600) for vt in valid_times]
        if min(fxxs) < 0:
            continue
        test_fxx = int(round(min(fxxs) / step_hours) * step_hours)
        if Herbie(candidate.replace(tzinfo=None), model=model, product="oper", fxx=test_fxx, verbose=False).grib is not None:
            return candidate
    sys.exit(f"Could not find an ECMWF {model} run covering the requested date/window.")


def snap_fxx_list(valid_times, run_init, step_hours):
    """Local hours snapped to the nearest forecast step the model actually
    publishes (IFS: 3-hourly, AIFS: 6-hourly), deduplicated."""
    fxxs = set()
    for vt in valid_times:
        raw_hours = (vt - run_init).total_seconds() / 3600
        fxxs.add(max(int(round(raw_hours / step_hours)) * step_hours, 0))
    return sorted(fxxs)


def fetch_hrrr(date, metric, hour):
    """Fetch hourly HRRR 2m temperature (full 3 km CONUS grid, cropped to
    the map bbox) for the local-hour window the metric needs, and reduce.
    Returns (lat_2d, lon_2d, temp_k_2d, {"kind": "init", "value": ...})."""
    start_hour, end_hour = metric_local_hour_window(metric, hour)
    valid_times = local_window_valid_times(date, start_hour, end_hour)
    run_init = select_hrrr_run(valid_times)
    fxxs = sorted({round((vt - run_init).total_seconds() / 3600) for vt in valid_times})

    lat = lon = reduced_temp_k = None
    r0 = r1 = c0 = c1 = None
    for fxx in fxxs:
        print(f"Fetching HRRR {run_init:%Y-%m-%d %H}z F{fxx:02d} ...")
        ds = Herbie(run_init.replace(tzinfo=None), model="hrrr", product="sfc", fxx=fxx,
                    priority=HRRR_SOURCE_PRIORITY, verbose=False).xarray("TMP:2 m above ground")
        if lat is None:
            lat_full = ds.latitude.values
            lon_full = np.where(ds.longitude.values > 180, ds.longitude.values - 360, ds.longitude.values)
            mask = ((lon_full >= LON_MIN - FETCH_PAD_DEG) & (lon_full <= LON_MAX + FETCH_PAD_DEG) &
                    (lat_full >= LAT_MIN - FETCH_PAD_DEG) & (lat_full <= LAT_MAX + FETCH_PAD_DEG))
            rows = np.where(mask.any(axis=1))[0]
            cols = np.where(mask.any(axis=0))[0]
            r0, r1 = rows.min(), rows.max() + 1
            c0, c1 = cols.min(), cols.max() + 1
            lat, lon = lat_full[r0:r1, c0:c1], lon_full[r0:r1, c0:c1]
            reduced_temp_k = np.full(lat.shape, np.inf if metric == "low" else -np.inf, dtype=np.float32)
        values = ds["t2m"].values[r0:r1, c0:c1]
        reduced_temp_k = (np.minimum if metric == "low" else np.maximum)(reduced_temp_k, values)

    return lat, lon, reduced_temp_k, {"kind": "init", "value": run_init.strftime("%Y-%m-%dT%H:00:00Z")}


def fetch_ecmwf(source, date, metric, hour):
    """Fetch ECMWF IFS/AIFS 2m temperature (full 0.25 deg global grid,
    cropped to the map bbox) at whichever native forecast steps overlap the
    metric's local-hour window, and reduce. Returns (lat_2d, lon_2d,
    temp_k_2d, {"kind": "init", "value": ...})."""
    model = ECMWF_MODEL_NAMES[source]
    step_hours = ECMWF_STEP_HOURS[source]
    start_hour, end_hour = metric_local_hour_window(metric, hour)
    valid_times = local_window_valid_times(date, start_hour, end_hour)
    run_init = select_ecmwf_run(model, valid_times, step_hours)
    fxxs = snap_fxx_list(valid_times, run_init, step_hours)

    display_hour = hour
    if metric == "time":
        actual_valid = run_init + timedelta(hours=fxxs[0])
        display_hour = actual_valid.astimezone(LOCAL_TZ).hour
        if actual_valid != valid_times[0]:
            print(f"Note: {source} publishes every {step_hours}h -- using {actual_valid.isoformat()} "
                  f"(nearest available step to the requested {valid_times[0].isoformat()}), "
                  f"shown on the map as {display_hour}:00 local.")

    lat = lon = reduced_temp_k = None
    lat_idx = lon_idx = None
    for fxx in fxxs:
        print(f"Fetching {source} {run_init:%Y-%m-%d %H}z F{fxx:03d} ...")
        ds = Herbie(run_init.replace(tzinfo=None), model=model, product="oper", fxx=fxx, verbose=False).xarray("2t")
        if lat is None:
            lat_1d, lon_1d = ds.latitude.values, ds.longitude.values
            lat_idx = np.where((lat_1d >= LAT_MIN - FETCH_PAD_DEG) & (lat_1d <= LAT_MAX + FETCH_PAD_DEG))[0]
            lon_idx = np.where((lon_1d >= LON_MIN - FETCH_PAD_DEG) & (lon_1d <= LON_MAX + FETCH_PAD_DEG))[0]
            lon, lat = np.meshgrid(lon_1d[lon_idx], lat_1d[lat_idx])
            reduced_temp_k = np.full(lat.shape, np.inf if metric == "low" else -np.inf, dtype=np.float32)
        values = ds["t2m"].values[np.ix_(lat_idx, lon_idx)]
        reduced_temp_k = (np.minimum if metric == "low" else np.maximum)(reduced_temp_k, values)

    return lat, lon, reduced_temp_k, {"kind": "init", "value": run_init.strftime("%Y-%m-%dT%H:00:00Z"),
                                       "display_hour": display_hour}


def fetch_rtma():
    """Newest RTMA (hourly) or RTMA-RU (15-minute) 2m temperature analysis,
    cropped to the map bbox. Same selection as ../blue-mountains-downslope-map."""
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0, tzinfo=None)
    newest = now.replace(minute=now.minute // 15 * 15)
    for step in range(16):
        valid = newest - timedelta(minutes=15 * step)
        for model in (["rtma", "rtma_ru"] if valid.minute == 0 else ["rtma_ru"]):
            h = Herbie(valid, model=model, product="anl", verbose=False)
            if h.grib is None:
                continue
            print(f"Fetching {model} {valid:%Y-%m-%d %H%M}z ...")
            ds = h.xarray(":TMP:2 m above ground")
            lat = ds.latitude.values
            lon = np.where(ds.longitude.values > 180, ds.longitude.values - 360, ds.longitude.values)
            mask = ((lon >= LON_MIN - FETCH_PAD_DEG) & (lon <= LON_MAX + FETCH_PAD_DEG) &
                    (lat >= LAT_MIN - FETCH_PAD_DEG) & (lat <= LAT_MAX + FETCH_PAD_DEG))
            rows, cols = np.where(mask.any(axis=1))[0], np.where(mask.any(axis=0))[0]
            sl = (slice(rows.min(), rows.max() + 1), slice(cols.min(), cols.max() + 1))
            return lat[sl], lon[sl], ds["t2m"].values[sl], {
                "kind": "valid", "value": valid.strftime("%Y-%m-%dT%H:%M:00Z")}
    sys.exit("Could not find a recent RTMA analysis on AWS.")


def fetch_grid(source, date, metric, hour, api_key=None):
    if source == "rtma":
        return fetch_rtma()
    if source == "hrrr":
        return fetch_hrrr(date, metric, hour)
    if source in ECMWF_MODEL_NAMES:
        return fetch_ecmwf(source, date, metric, hour)
    if not api_key:
        sys.exit("WB_API_KEY not set -- get a token at "
                  "https://app.windbornesystems.com/api_tokens, or pass --file "
                  "to render from a saved snapshot instead.")
    return fetch_wm6_3km(date, metric, hour, api_key)


# ---------------------------------------------------------------------------
# Basemap layers
# ---------------------------------------------------------------------------
def load_boundary_lines(path):
    """Natural Earth's dedicated boundary-*line* datasets (as opposed to
    polygon outlines) -- each border is stored once, so adjacent
    states/provinces/countries share identical vertices and draw as a
    single clean line instead of two independently-simplified, slightly
    misaligned ones."""
    with open(path) as f:
        data = json.load(f)
    return [shape(feat["geometry"]) for feat in data["features"]]


def load_land():
    with open(LAND_FILE) as f:
        data = json.load(f)
    return [shape(feat["geometry"]) for feat in data["features"] if feat.get("geometry")]


def load_roads():
    """Motorway + trunk highways (WA/OR/ID), same source/styling as
    ../droplet/columbia-basin-alerts-map/build_map.py."""
    motorway_geoms, trunk_geoms = [], []
    for region_file in ROAD_FILES:
        with open(MAPS_DIR / region_file) as f:
            data = json.load(f)
        for feat in data["features"]:
            hwy = feat["properties"].get("highway")
            geom = shape(feat["geometry"])
            if hwy in MOTORWAY_TYPES:
                motorway_geoms.append(geom)
            elif hwy in TRUNK_TYPES:
                trunk_geoms.append(geom)
    return motorway_geoms, trunk_geoms


def _basemap_cache_key():
    """Hash of everything that affects the cached overlay raster's pixel
    content: the fixed map geometry/extent constants, plus the mtime+size
    (cheap os.stat, not a full re-read) of every source file the overlay
    is drawn from. Regenerating a shared maps/ file changes this hash
    automatically -- the cache self-invalidates and rebuilds on the next
    run, no manual "remember to rebuild" step to forget."""
    parts = [CENTER_LON, CENTER_LAT, LON_MIN, LON_MAX, LAT_MIN, LAT_MAX,
             FIG_WIDTH_IN, FIG_HEIGHT_IN, FIG_DPI, tuple(AXES_RECT), tuple(ROAD_FILES)]
    for path in [ADMIN1_LINES_FILE, ADMIN0_LINES_FILE, LAND_FILE] + [MAPS_DIR / f for f in ROAD_FILES]:
        st = path.stat()
        parts.append((str(path), st.st_mtime_ns, st.st_size))
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]


def _get_basemap_overlay(proj, pc):
    """Returns (rgba_array, native_extent) for the cached land-outline +
    admin-line + roads overlay, rebuilding it first if the cache is
    missing or stale (see _basemap_cache_key). Unlike the opaque
    basemap-raster caches used in the REGIONS-dict map projects, this one
    is captured with a fully transparent background (fig/axes patch alpha
    0) since it's imshow-ed back *on top* of the live temperature raster,
    not underneath it -- everywhere no line was drawn stays transparent
    and the temperature color underneath shows through unchanged.
    native_extent is in the axes' own projected coordinates
    (ax.get_extent(crs=proj)), not lon/lat -- imshow-ing the raster back
    with transform=proj and this extent is a direct pixel placement, not
    a re-projection, which is what makes reusing it fast."""
    BASEMAP_CACHE_DIR.mkdir(exist_ok=True)
    key = _basemap_cache_key()
    png_path = BASEMAP_CACHE_DIR / f"{BASEMAP_CACHE_TAG}.png"
    meta_path = BASEMAP_CACHE_DIR / f"{BASEMAP_CACHE_TAG}.json"

    if png_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text())
        if meta.get("key") == key:
            return plt.imread(png_path), tuple(meta["native_extent"])

    admin1_lines = load_boundary_lines(ADMIN1_LINES_FILE)
    admin0_lines = load_boundary_lines(ADMIN0_LINES_FILE)
    land_geoms = load_land()
    motorway_geoms, trunk_geoms = load_roads()

    cache_fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN), dpi=FIG_DPI)
    cache_fig.patch.set_alpha(0.0)
    cache_ax = cache_fig.add_axes([0, 0, 1, 1], projection=proj)
    cache_ax.patch.set_alpha(0.0)
    cache_ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=pc)
    cache_ax.add_geometries(land_geoms, crs=pc, facecolor="none", edgecolor="#4a6b7a", linewidth=0.8, zorder=1.5)
    cache_ax.add_geometries(admin1_lines, crs=pc, facecolor="none", edgecolor="#5a4632", linewidth=0.8, zorder=2)
    cache_ax.add_geometries(admin0_lines, crs=pc, facecolor="none", edgecolor="#3a2f21", linewidth=1.1, zorder=2.5)
    cache_ax.add_geometries(trunk_geoms, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR, linewidth=1.1, zorder=2.6)
    cache_ax.add_geometries(motorway_geoms, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR, linewidth=1.3, zorder=2.7)
    cache_fig.canvas.draw()
    native_extent = cache_ax.get_extent(crs=proj)

    # GeoAxes keeps aspect=1 (equal) between its data extent and its own
    # display box -- when the box's shape (from its [x0,y0,w,h] fraction)
    # doesn't already match the data's true aspect ratio, cartopy shrinks
    # the axes' rendered box within its allocated space rather than
    # distorting the projection (see droplet/columbia-basin-lightning-map's
    # _get_basemap_raster for the full writeup -- same mechanism here).
    # Crop to the axes' actual post-shrink pixel box so the saved raster
    # is pure content, with zero built-in margin, matching what
    # native_extent actually spans.
    pos = cache_ax.get_position()
    fig_w_px, fig_h_px = (cache_fig.get_size_inches() * cache_fig.dpi).astype(int)
    x0, x1 = int(round(pos.x0 * fig_w_px)), int(round(pos.x1 * fig_w_px))
    y0, y1 = int(round((1 - pos.y1) * fig_h_px)), int(round((1 - pos.y0) * fig_h_px))
    buf = np.asarray(cache_fig.canvas.buffer_rgba())[y0:y1, x0:x1, :]

    # imsave (not fig.savefig) writes exactly this pixel buffer, no
    # further DPI/bbox reinterpretation -- what's captured is what gets
    # replayed. imsave preserves the alpha channel for an (H, W, 4) array.
    plt.imsave(png_path, buf)
    plt.close(cache_fig)
    meta_path.write_text(json.dumps({"key": key, "native_extent": list(native_extent)}))
    return plt.imread(png_path), native_extent


def setup_figure_and_axes():
    """Figure/axes scaffolding shared by every metric's rendering path:
    the NearsidePerspective projection, figure size/background, and the
    map axes cropped to the domain extent."""
    proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                     satellite_height=4_000_000)
    pc = ccrs.PlateCarree()

    fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN), dpi=FIG_DPI)
    fig.patch.set_facecolor("#f7f6f2")

    ax = fig.add_axes(AXES_RECT, projection=proj)
    ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=pc)
    ax.patch.set_facecolor("white")
    return fig, ax, pc


def draw_land(ax, pc, facecolor="none", edgecolor="#4a6b7a", zorder=1.5):
    """Coastline -- outline only (no fill, the default) so a continuous data
    raster underneath still shows over water; this is what traces the
    Puget Sound's shape for the temperature metrics. --metric fire instead
    fills it (Columbia Basin Alerts map's land color) at a zorder below its
    categorical raster, since most of the map has no fire risk to show."""
    land_geoms = load_land()
    ax.add_geometries(land_geoms, crs=pc, facecolor=facecolor, edgecolor=edgecolor, linewidth=0.8, zorder=zorder)


def draw_borders_and_roads(ax, pc, admin1_edgecolor="#5a4632", admin0_edgecolor="#3a2f21"):
    """State/international borders and highways, drawn on top of whatever
    data raster comes before them."""
    admin1_lines = load_boundary_lines(ADMIN1_LINES_FILE)
    admin0_lines = load_boundary_lines(ADMIN0_LINES_FILE)
    motorway_geoms, trunk_geoms = load_roads()

    ax.add_geometries(admin1_lines, crs=pc, facecolor="none", edgecolor=admin1_edgecolor, linewidth=0.8, zorder=2)
    ax.add_geometries(admin0_lines, crs=pc, facecolor="none", edgecolor=admin0_edgecolor, linewidth=1.1, zorder=2.5)

    ax.add_geometries(trunk_geoms, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR, linewidth=1.1, zorder=2.6)
    ax.add_geometries(motorway_geoms, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR, linewidth=1.3, zorder=2.7)


def draw_city_dot_and_label(ax, fig, pc, geodetic_transform, poppins_semibold, stroke,
                             name, lon_c, lat_c, pos, second_line):
    """A city's dot plus its two-line label (name, then `second_line` tucked
    in tight below it) -- shared by every metric's rendering path, which
    only differ in what `second_line` says (a temperature or a fire-risk
    category). Text always sits left or right of the dot; both the
    dot-to-label gap and the name-to-second-line gap are offsets in
    *points* (via offset_copy), not degrees, so they stay a constant, tight
    distance regardless of map scale rather than growing or shrinking with
    it."""
    ax.plot(lon_c, lat_c, marker="o", markersize=5.0, color="white", zorder=100,
            mec="black", mew=0.8, transform=pc)
    dx_pt = 6 if pos == "right" else -6
    ha = "left" if pos == "right" else "right"

    name_transform = offset_copy(geodetic_transform, fig=fig, x=dx_pt, y=0, units="points")
    name_txt = ax.text(lon_c, lat_c, name, fontsize=9.75, fontproperties=poppins_semibold,
                        color="white", ha=ha, va="center", zorder=101, transform=name_transform)
    name_txt.set_path_effects(stroke)

    second_transform = offset_copy(geodetic_transform, fig=fig, x=dx_pt, y=-4, units="points")
    second_txt = ax.text(lon_c, lat_c, second_line, fontsize=9.75,
                          fontproperties=poppins_semibold, color="white", ha=ha, va="top",
                          zorder=101, transform=second_transform)
    second_txt.set_path_effects(stroke)


def composite_logo(output_path):
    """Paste the Ingalls Weather logo bottom-right, snug inside the map
    frame -- shared by every metric's rendering path."""
    if not LOGO_FILE.exists():
        print(f"NOTE: logo not found at {LOGO_FILE}, skipping (map saved without logo).")
        return

    base = Image.open(output_path).convert("RGB")
    bw, bh = base.size
    arr = np.array(base)
    y = bh // 2
    black_cols = [x for x in range(bw) if arr[y, x][0] < 40 and arr[y, x][1] < 40 and arr[y, x][2] < 40]
    x = bw // 2
    black_rows = [yy for yy in range(bh) if arr[yy, x][0] < 40 and arr[yy, x][1] < 40 and arr[yy, x][2] < 40]
    frame_right = max(black_cols) if black_cols else bw - 20
    frame_bottom = max(black_rows) if black_rows else bh - 20

    logo = Image.open(LOGO_FILE).convert("RGB")
    target_w = int(bw * 0.08)
    scale = target_w / logo.width
    target_h = int(logo.height * scale)
    logo_resized = logo.resize((target_w, target_h), Image.LANCZOS)

    pos = (frame_right - MAP_FRAME_INSET_PX - target_w, frame_bottom - MAP_FRAME_INSET_PX - target_h)
    base.paste(logo_resized, pos)
    base.save(output_path)
    print(f"Composited logo at {pos}")


def use_square_layout():
    """Switch the module's figure geometry and map extent to SQUARE_LAYOUT,
    along with the resample bounds derived from the extent."""
    g = globals()
    g.update(SQUARE_LAYOUT)
    for axis in ("LON", "LAT"):
        g[f"RESAMPLE_{axis}_MIN"] = g[f"{axis}_MIN"] - RESAMPLE_PAD_DEG
        g[f"RESAMPLE_{axis}_MAX"] = g[f"{axis}_MAX"] + RESAMPLE_PAD_DEG


def metric_title(metric, hour):
    if metric == "high":
        return "High temperatures"
    if metric == "low":
        return "Low temperatures"
    if metric == "fire":
        return "Peak fire weather"
    if metric == "min_rh":
        return "Lowest relative humidity"
    return f"{hour:02d}:00 temperatures"


def metric_tag(metric, hour):
    if metric == "fire":
        return "fire"
    return metric if metric != "time" else f"time{hour:02d}"


def build_map(source, metric, hour, date, output_path, override_path=None, custom_title=None):
    poppins_reg = fm.FontProperties(fname=POPPINS_REG_PATH)
    poppins_semibold = fm.FontProperties(fname=POPPINS_MED_PATH)

    if metric == "fire":
        build_fire_map(source, date, output_path, poppins_reg, poppins_semibold, override_path)
        return
    if metric == "min_rh":
        build_rh_map(source, date, output_path, poppins_reg, poppins_semibold, override_path)
        return

    if override_path:
        print(f"Using local snapshot: {override_path}")
        npz = np.load(override_path)
        lat, lon, temp_k = npz["lat"], npz["lon"], npz["temp_k"]
        meta = {"kind": str(npz["meta_kind"]), "value": str(npz["meta_value"])} if "meta_kind" in npz else None
    else:
        api_key = os.environ.get("WB_API_KEY")
        lat, lon, temp_k, meta = fetch_grid(source, date, metric, hour, api_key)

    # Label values come from the nearest native grid point, not the resampled raster.
    labels = [l for l in TEMP_LABELS
              if LON_MIN + LABEL_EDGE_DEG <= l[1] <= LON_MAX - LABEL_EDGE_DEG
              and LAT_MIN + LABEL_EDGE_DEG <= l[2] <= LAT_MAX - LABEL_EDGE_DEG]
    label_f = {}
    for name, lon_c, lat_c, _, samples in labels:
        label_f[name] = np.mean([k_to_f(sample_native(lat, lon, temp_k, x, y))
                                 for x, y in samples or [(lon_c, lat_c)]])
        print(f"  {name:12s} {label_f[name]:.1f}F")

    print("Resampling onto a regular grid...")
    temp_k = resample_to_regular_grid(lat, lon, temp_k)

    temp_f = k_to_f(temp_k)
    # Slice off the resample padding (real data, but outside the visible
    # frame) before reporting the range actually shown on the map.
    lon_frac0 = (LON_MIN - RESAMPLE_LON_MIN) / (RESAMPLE_LON_MAX - RESAMPLE_LON_MIN)
    lon_frac1 = (LON_MAX - RESAMPLE_LON_MIN) / (RESAMPLE_LON_MAX - RESAMPLE_LON_MIN)
    lat_frac0 = (LAT_MIN - RESAMPLE_LAT_MIN) / (RESAMPLE_LAT_MAX - RESAMPLE_LAT_MIN)
    lat_frac1 = (LAT_MAX - RESAMPLE_LAT_MIN) / (RESAMPLE_LAT_MAX - RESAMPLE_LAT_MIN)
    visible = temp_f[round(lat_frac0 * RESAMPLE_NY):round(lat_frac1 * RESAMPLE_NY),
                      round(lon_frac0 * RESAMPLE_NX):round(lon_frac1 * RESAMPLE_NX)]
    print(f"{metric.capitalize()} range: {visible.min():.0f}F - {visible.max():.0f}F")

    fig, ax, pc = setup_figure_and_axes()
    proj = ax.projection

    # Temperature field -- a fixed Kelvin-to-color enhancement curve (not
    # rescaled to this map's data range), so color reads consistently
    # across every map this script renders. Rendered with imshow (not
    # pcolormesh): cartopy warps the raster directly into the map
    # projection, which -- unlike a reprojected QuadMesh -- doesn't leave
    # rendering gaps at the corners of a NearsidePerspective frame.
    temp_cmap = build_temp_colormap()
    temp_norm = Normalize(vmin=TEMP_KMIN, vmax=TEMP_KMAX)
    ax.imshow(temp_k, transform=pc, cmap=temp_cmap, norm=temp_norm, origin="lower",
              extent=[RESAMPLE_LON_MIN, RESAMPLE_LON_MAX, RESAMPLE_LAT_MIN, RESAMPLE_LAT_MAX], zorder=1)

    # Coastline (outline only, so the temperature color still shows over
    # water -- this is what traces the Puget Sound's shape) + admin lines
    # + roads -- cached transparent raster, not redrawn from vector data
    # every run -- see _get_basemap_overlay's docstring. zorder=1.6 keeps
    # it above the temperature raster (1) and below the city labels (100).
    overlay_img, overlay_native_extent = _get_basemap_overlay(proj, pc)
    ax.imshow(overlay_img, origin="upper", extent=overlay_native_extent,
              transform=proj, zorder=1.6)

    # Labels -- repo default style, copied from ../blue-mountains-downslope-map.
    geodetic_transform = pc._as_mpl_transform(ax)
    label_semibold = fm.FontProperties(fname=POPPINS_SEMIBOLD_PATH)
    label_bold = fm.FontProperties(fname=POPPINS_BOLD_PATH)
    for name, lon_c, lat_c, dy, _ in labels:
        t = ax.text(lon_c, lat_c, f" {name} ", fontsize=12.5, fontproperties=label_semibold,
                    color="white", ha="center", va="center", zorder=101,
                    transform=offset_copy(geodetic_transform, fig=fig, y=dy, units="points"),
                    bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                              alpha=0.50, edgecolor="none"))
        t.set_path_effects([pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))])
        v = ax.text(lon_c, lat_c, f"{label_f[name]:.0f}°", fontsize=20, fontproperties=label_bold,
                    color="white", ha="center", va="bottom", zorder=102,
                    transform=offset_copy(geodetic_transform, fig=fig, y=dy + 7.0, units="points"))
        v.set_path_effects([pe.withStroke(linewidth=2.2, foreground=(0, 0, 0, 0.9))])

    ax.spines['geo'].set_edgecolor('black')
    ax.spines['geo'].set_linewidth(1.6)

    # Colorbar -- below the map, horizontally centered on the rendered map
    # frame (cartopy shrinks the axes box to preserve the projection's
    # aspect ratio, so the frame doesn't necessarily span AXES_RECT's full
    # width -- ask the canvas where it actually landed).
    fig.canvas.draw()
    frame_px = ax.get_window_extent()
    frame_left = frame_px.x0 / (FIG_WIDTH_IN * FIG_DPI)
    frame_right = frame_px.x1 / (FIG_WIDTH_IN * FIG_DPI)
    cbar_width, cbar_height = (frame_right - frame_left) * 0.55, 0.022
    cbar_left = (frame_left + frame_right) / 2 - cbar_width / 2
    cbar_bottom = 0.085

    # Only draw the slice of the color table that's actually visible on the
    # map today -- but sample it with the exact same cmap + Kelvin norm used
    # to color the map, so a given shade still means the same temperature it
    # always does. Rounded outward to the nearest 5F so the bar's ends land
    # on clean numbers.
    vmin_disp = 5 * np.floor(visible.min() / 5)
    vmax_disp = 5 * np.ceil(visible.max() / 5)
    gradient_k = f_to_k(np.linspace(vmin_disp, vmax_disp, 256)).reshape(1, -1)

    cax = fig.add_axes([cbar_left, cbar_bottom, cbar_width, cbar_height])
    cax.imshow(gradient_k, aspect="auto", cmap=temp_cmap, norm=temp_norm,
               extent=[vmin_disp, vmax_disp, 0, 1])
    cax.set_yticks([])
    for spine in cax.spines.values():
        spine.set_edgecolor("#8a887e")
        spine.set_linewidth(0.6)

    # Primary axis (bottom): Fahrenheit, ticked every 10F across the
    # visible range.
    f_ticks = [f for f in range(-100, 151, 10) if vmin_disp <= f <= vmax_disp]
    cax.set_xticks(f_ticks)
    cax.set_xticklabels([f"{f}°F" for f in f_ticks])
    cax.tick_params(labelsize=8.5, color="#8a887e", labelcolor="#2b2a26")
    for label in cax.get_xticklabels():
        label.set_fontproperties(poppins_reg)

    # Secondary axis (top): the same range in Celsius.
    cax_c = cax.secondary_xaxis("top", functions=(f_to_c, c_to_f))
    cax_c.xaxis.set_major_formatter(lambda c, _: f"{c:.0f}°C")
    cax_c.tick_params(labelsize=8.5, color="#8a887e", labelcolor="#2b2a26")
    for label in cax_c.get_xticklabels():
        label.set_fontproperties(poppins_reg)

    # Title & subtitle above the map
    if meta and meta["kind"] == "init":
        init_dt = datetime.fromisoformat(meta["value"].replace("Z", "+00:00"))
        run_str = f"Init {init_dt.strftime('%Y-%m-%d %H')}z"
    elif meta:
        run_str = f"Retrieved {meta['value']}"
    else:
        run_str = "unknown"
    display_hour = meta.get("display_hour", hour) if meta else hour
    title = f"{date.strftime('%A')} {metric_title(metric, display_hour).lower()}"
    if meta and meta["kind"] == "valid":
        valid = datetime.fromisoformat(meta["value"].replace("Z", "+00:00")).astimezone(LOCAL_TZ)
        title = "Current temperatures"
        run_str = f"{valid:%A, %B} {valid.day}, {valid:%H:%M %Z}"
    subtitle = f"{SOURCE_LABELS[source]} • {run_str}"
    if custom_title:
        # The default title names the metric and day; keep both in the subtitle.
        if not (meta and meta["kind"] == "valid"):
            subtitle = (f"{metric_title(metric, display_hour)}, {date:%A, %B} {date.day}"
                        f" • {subtitle}")
        title = custom_title
    fig.text(0.03, 0.975, title, fontsize=22,
              fontproperties=poppins_reg, color="#2b2a26", ha="left", va="top")
    fig.text(0.03, 0.935, subtitle,
              fontsize=12, fontproperties=poppins_reg, color="#5a584f", ha="left", va="top")

    # Attribution
    fig.text(0.5, 0.012, f"{SOURCE_LABELS[source]} — Ingalls Weather", fontsize=9,
              fontproperties=poppins_reg, color="#8a887e", ha="center", va="bottom")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, facecolor=fig.get_facecolor(), dpi=200)
    plt.close(fig)
    print(f"Saved base map to {output_path}")
    composite_logo(output_path)


def build_fire_map(source, date, output_path, poppins_reg, poppins_semibold, override_path=None):
    """SPC-style peak fire weather risk (see FIRE_CATEGORIES) over all 24
    local hours of `date`. Categorical, not continuous -- the temperature
    color raster and its colorbar are replaced with a discrete
    None/Elevated/Critical/Extreme fill and a swatch legend."""
    if source != "wm6-3km":
        sys.exit("--metric fire currently only supports --source wm6-3km "
                  "(needs dewpoint_2m/wind_u_10m/wind_v_10m, which the Herbie-backed "
                  "sources don't fetch).")

    if override_path:
        print(f"Using local snapshot: {override_path}")
        npz = np.load(override_path)
        lat, lon, category_raw = npz["lat"], npz["lon"], npz["category"]
        meta = {"kind": str(npz["meta_kind"]), "value": str(npz["meta_value"])} if "meta_kind" in npz else None
    else:
        api_key = os.environ.get("WB_API_KEY")
        if not api_key:
            sys.exit("WB_API_KEY not set -- get a token at "
                      "https://app.windbornesystems.com/api_tokens, or pass --file "
                      "to render from a saved snapshot instead.")
        lat, lon, temp_k, dewpoint_k, wind_u, wind_v, meta = fetch_wm6_3km_24h(date, api_key)
        category_raw = compute_fire_category_grid(temp_k, dewpoint_k, wind_u, wind_v)

    print("Resampling onto a regular grid...")
    category_grid = np.rint(
        resample_to_regular_grid(lat, lon, category_raw.astype(float), method="nearest")
    ).astype(int)

    counts = {FIRE_CATEGORY_NAMES[lvl]: int((category_grid == lvl).sum()) for lvl in (1, 2, 3)}
    print(f"Peak fire weather cells (of {category_grid.size}): {counts}")

    fig, ax, pc = setup_figure_and_axes()

    # Land fill (below the fire raster) and border/road colors match
    # ../droplet/columbia-basin-alerts-map/build_map.py's palette -- unlike the
    # temperature metrics, most of this map has no fire risk to show, so a
    # plain white background reads as missing data rather than "clear."
    draw_land(ax, pc, facecolor="#e3e1da", edgecolor="none", zorder=0.5)

    # Categorical fill -- each of SPC's three risk tiers requires its own
    # wind/RH/temperature thresholds to hold at once in some hour of the
    # day (see compute_fire_category_grid). "None" cells are left fully
    # transparent so the land color shows through, similar to SPC's own
    # outlook graphics.
    rgba = np.zeros(category_grid.shape + (4,))
    for level, hex_color in FIRE_CATEGORY_COLORS.items():
        cells = category_grid == level
        rgba[cells, :3] = to_rgb(hex_color)
        rgba[cells, 3] = 0.75
    ax.imshow(rgba, transform=pc, origin="lower",
              extent=[RESAMPLE_LON_MIN, RESAMPLE_LON_MAX, RESAMPLE_LAT_MIN, RESAMPLE_LAT_MAX], zorder=1)

    draw_borders_and_roads(ax, pc, admin1_edgecolor="#b9b6ac", admin0_edgecolor="#9a978c")

    # City labels -- name plus that spot's peak risk category.
    geodetic_transform = pc._as_mpl_transform(ax)
    stroke = [pe.withStroke(linewidth=1.5, foreground=(0, 0, 0, 0.8))]
    for name, lon_c, lat_c, pos in CITIES:
        level = int(round(sample_grid_value(category_grid, lon_c, lat_c)))
        draw_city_dot_and_label(ax, fig, pc, geodetic_transform, poppins_semibold, stroke,
                                 name, lon_c, lat_c, pos, FIRE_CATEGORY_NAMES[level])

    ax.spines['geo'].set_edgecolor('black')
    ax.spines['geo'].set_linewidth(1.6)

    # Legend -- discrete swatches in place of the temperature maps'
    # continuous colorbar, centered under the same rendered map frame and
    # tucked up close under it (measured from the frame's actual bottom
    # edge, same as the horizontal centering, rather than a fixed guess --
    # otherwise this map is mostly blank "None" and the extra gap below
    # the frame reads as unintended whitespace).
    fig.canvas.draw()
    frame_px = ax.get_window_extent()
    frame_left = frame_px.x0 / (FIG_WIDTH_IN * FIG_DPI)
    frame_right = frame_px.x1 / (FIG_WIDTH_IN * FIG_DPI)
    frame_bottom = frame_px.y0 / (FIG_HEIGHT_IN * FIG_DPI)
    legend_handles = [Patch(facecolor=FIRE_CATEGORY_COLORS[lvl], edgecolor="#8a887e",
                             label=FIRE_CATEGORY_NAMES[lvl]) for lvl in (1, 2, 3)]
    legend = fig.legend(handles=legend_handles, loc="lower center",
                         bbox_to_anchor=((frame_left + frame_right) / 2, frame_bottom - 0.05), ncols=3,
                         frameon=False, prop=poppins_reg, fontsize=11)
    for text in legend.get_texts():
        text.set_color("#2b2a26")

    # Title & subtitle above the map
    if meta and meta["kind"] == "init":
        init_dt = datetime.fromisoformat(meta["value"].replace("Z", "+00:00"))
        run_str = f"Init {init_dt.strftime('%Y-%m-%d %H')}z"
    else:
        run_str = "unknown"
    fig.text(0.03, 0.975, f"{date.strftime('%A')} Peak Fire Weather", fontsize=22,
              fontproperties=poppins_reg, color="#2b2a26", ha="left", va="top")
    fig.text(0.03, 0.935, f"{SOURCE_LABELS[source]} • {run_str}",
              fontsize=12, fontproperties=poppins_reg, color="#5a584f", ha="left", va="top")

    # Attribution -- tucked just under the legend rather than pinned to the
    # figure's bottom edge, so there's no dead gap once savefig below trims
    # the canvas to content.
    fig.text(0.5, frame_bottom - 0.1, f"SPC fire weather criteria • {SOURCE_LABELS[source]} — Ingalls Weather",
              fontsize=9, fontproperties=poppins_reg, color="#8a887e", ha="center", va="bottom")

    # Same bbox_inches="tight" trim as ../droplet/columbia-basin-alerts-map/build_map.py
    # uses -- this map's content doesn't reach as far down the figure as the
    # temperature metrics' colorbar-plus-tick-labels layout does, so without
    # it there's a dead strip of canvas below the attribution line.
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, facecolor=fig.get_facecolor(), dpi=200,
                bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    print(f"Saved base map to {output_path}")
    composite_logo(output_path)


def build_rh_map(source, date, output_path, poppins_reg, poppins_semibold, override_path=None):
    """Lowest 2m relative humidity over all 24 local hours of `date` --
    same continuous-colormap rendering as the temperature metrics (fixed
    color scale, colorbar with tick labels below the map), just %RH instead
    of degrees. wm6-3km only -- needs dewpoint_2m, which Herbie's
    hrrr/ecmwf-ifs/ecmwf-aifs paths don't fetch."""
    if source != "wm6-3km":
        sys.exit("--metric min_rh currently only supports --source wm6-3km "
                  "(needs dewpoint_2m, which the Herbie-backed sources don't fetch).")

    if override_path:
        print(f"Using local snapshot: {override_path}")
        npz = np.load(override_path)
        lat, lon, rh_pct_raw = npz["lat"], npz["lon"], npz["rh_pct"]
        meta = {"kind": str(npz["meta_kind"]), "value": str(npz["meta_value"])} if "meta_kind" in npz else None
    else:
        api_key = os.environ.get("WB_API_KEY")
        if not api_key:
            sys.exit("WB_API_KEY not set -- get a token at "
                      "https://app.windbornesystems.com/api_tokens, or pass --file "
                      "to render from a saved snapshot instead.")
        lat, lon, temp_k, dewpoint_k, _wind_u, _wind_v, meta = fetch_wm6_3km_24h(date, api_key)
        rh_pct_raw = compute_min_rh_grid(temp_k, dewpoint_k)

    print("Resampling onto a regular grid...")
    rh_pct = resample_to_regular_grid(lat, lon, rh_pct_raw)

    # Slice off the resample padding (real data, but outside the visible
    # frame) before reporting the range actually shown on the map.
    lon_frac0 = (LON_MIN - RESAMPLE_LON_MIN) / (RESAMPLE_LON_MAX - RESAMPLE_LON_MIN)
    lon_frac1 = (LON_MAX - RESAMPLE_LON_MIN) / (RESAMPLE_LON_MAX - RESAMPLE_LON_MIN)
    lat_frac0 = (LAT_MIN - RESAMPLE_LAT_MIN) / (RESAMPLE_LAT_MAX - RESAMPLE_LAT_MIN)
    lat_frac1 = (LAT_MAX - RESAMPLE_LAT_MIN) / (RESAMPLE_LAT_MAX - RESAMPLE_LAT_MIN)
    visible = rh_pct[round(lat_frac0 * RESAMPLE_NY):round(lat_frac1 * RESAMPLE_NY),
                      round(lon_frac0 * RESAMPLE_NX):round(lon_frac1 * RESAMPLE_NX)]
    print(f"Lowest RH range: {visible.min():.0f}% - {visible.max():.0f}%")

    print("Loading basemap layers...")
    fig, ax, pc = setup_figure_and_axes()

    # RH field -- a fixed 0-100% color scale (not rescaled to this map's
    # data range), same principle as the temperature metrics' Kelvin curve.
    rh_cmap = build_rh_colormap()
    rh_norm = Normalize(vmin=RH_PCT_MIN, vmax=RH_PCT_MAX)
    ax.imshow(rh_pct, transform=pc, cmap=rh_cmap, norm=rh_norm, origin="lower",
              extent=[RESAMPLE_LON_MIN, RESAMPLE_LON_MAX, RESAMPLE_LAT_MIN, RESAMPLE_LAT_MAX], zorder=1)

    draw_land(ax, pc)
    draw_borders_and_roads(ax, pc)

    # City labels -- name plus that spot's lowest RH, sampled from the
    # resampled regular grid.
    geodetic_transform = pc._as_mpl_transform(ax)
    stroke = [pe.withStroke(linewidth=1.5, foreground=(0, 0, 0, 0.8))]
    for name, lon_c, lat_c, pos in CITIES:
        city_pct = sample_grid_value(rh_pct, lon_c, lat_c)
        draw_city_dot_and_label(ax, fig, pc, geodetic_transform, poppins_semibold, stroke,
                                 name, lon_c, lat_c, pos, f"{city_pct:.0f}%")

    ax.spines['geo'].set_edgecolor('black')
    ax.spines['geo'].set_linewidth(1.6)

    # Colorbar -- below the map, horizontally centered on the rendered map
    # frame, same technique as the temperature metrics.
    fig.canvas.draw()
    frame_px = ax.get_window_extent()
    frame_left = frame_px.x0 / (FIG_WIDTH_IN * FIG_DPI)
    frame_right = frame_px.x1 / (FIG_WIDTH_IN * FIG_DPI)
    cbar_width, cbar_height = (frame_right - frame_left) * 0.55, 0.022
    cbar_left = (frame_left + frame_right) / 2 - cbar_width / 2
    cbar_bottom = 0.085

    # Only draw the slice of the color table actually visible on the map
    # today, sampled with the exact same cmap + norm used to color the map.
    # Rounded outward to the nearest 5% so the bar's ends land on clean
    # numbers.
    vmin_disp = max(0, 5 * np.floor(visible.min() / 5))
    vmax_disp = min(100, 5 * np.ceil(visible.max() / 5))
    gradient_pct = np.linspace(vmin_disp, vmax_disp, 256).reshape(1, -1)

    cax = fig.add_axes([cbar_left, cbar_bottom, cbar_width, cbar_height])
    cax.imshow(gradient_pct, aspect="auto", cmap=rh_cmap, norm=rh_norm,
               extent=[vmin_disp, vmax_disp, 0, 1])
    cax.set_yticks([])
    for spine in cax.spines.values():
        spine.set_edgecolor("#8a887e")
        spine.set_linewidth(0.6)

    pct_ticks = [p for p in range(0, 101, 10) if vmin_disp <= p <= vmax_disp]
    cax.set_xticks(pct_ticks)
    cax.set_xticklabels([f"{p}%" for p in pct_ticks])
    cax.tick_params(labelsize=8.5, color="#8a887e", labelcolor="#2b2a26")
    for label in cax.get_xticklabels():
        label.set_fontproperties(poppins_reg)

    # Title & subtitle above the map
    if meta and meta["kind"] == "init":
        init_dt = datetime.fromisoformat(meta["value"].replace("Z", "+00:00"))
        run_str = f"Init {init_dt.strftime('%Y-%m-%d %H')}z"
    else:
        run_str = "unknown"
    fig.text(0.03, 0.975, f"{date.strftime('%A')} Lowest Relative Humidity", fontsize=22,
              fontproperties=poppins_reg, color="#2b2a26", ha="left", va="top")
    fig.text(0.03, 0.935, f"{SOURCE_LABELS[source]} • {run_str}",
              fontsize=12, fontproperties=poppins_reg, color="#5a584f", ha="left", va="top")

    # Attribution
    fig.text(0.5, 0.012, f"{SOURCE_LABELS[source]} — Ingalls Weather", fontsize=9,
              fontproperties=poppins_reg, color="#8a887e", ha="center", va="bottom")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, facecolor=fig.get_facecolor(), dpi=200)
    plt.close(fig)
    print(f"Saved base map to {output_path}")
    composite_logo(output_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build an Ingalls Weather Columbia Basin temperature map.")
    parser.add_argument("--source", choices=SOURCES, default="wm6-3km",
                         help="Data source (default: wm6-3km). rtma = current temperatures, "
                              "from the newest NOAA analysis.")
    parser.add_argument("--metric", choices=METRICS, default="high",
                         help="high, low, time, fire (SPC-style peak fire weather risk, "
                              "wm6-3km only), or min_rh (lowest relative humidity, "
                              "wm6-3km only) -- default: high.")
    parser.add_argument("--hour", type=int, default=None,
                         help="Local hour (0-23), required when --metric time.")
    parser.add_argument("--date", type=str, default=None,
                         help="Target date, YYYY-MM-DD (default: the coming Sunday).")
    parser.add_argument("--file", type=Path, default=None,
                         help="Render from a local saved grid (.npz) instead of fetching live -- "
                              "lat/lon/temp_k for high/low/time, lat/lon/category for fire, "
                              "lat/lon/rh_pct for min_rh.")
    parser.add_argument("--out", type=Path, default=None,
                         help="Output PNG path (default: output/columbia_basin_<source>_<metric>_<date>.png).")
    parser.add_argument("--wide", action="store_true",
                         help="Temperature maps: the older wide layout (Puget Sound to Idaho) "
                              "instead of the square one. fire and min_rh are always wide.")
    parser.add_argument("--title", default=None,
                         help="Replace the map title (high/low/time/rtma). The metric and date "
                              "move to the subtitle.")
    args = parser.parse_args()

    if args.source == "rtma":  # always the newest analysis
        if args.date or args.hour is not None:
            parser.error("--source rtma always maps the newest analysis; leave out --date and --hour.")
        now_local = datetime.now(LOCAL_TZ)
        args.metric, args.hour, args.date = "time", now_local.hour, now_local.strftime("%Y-%m-%d")

    if args.metric == "time" and args.hour is None:
        parser.error("--metric time requires --hour H (0-23).")
    if args.hour is not None and not (0 <= args.hour <= 23):
        parser.error("--hour must be between 0 and 23.")
    if args.metric in ("fire", "min_rh") and args.source != "wm6-3km":
        parser.error(f"--metric {args.metric} currently only supports --source wm6-3km.")

    if args.title and args.metric in ("fire", "min_rh"):
        parser.error("--title isn't supported with --metric fire or min_rh.")

    if args.metric not in ("fire", "min_rh") and not args.wide:
        use_square_layout()

    if args.file and not args.file.exists():
        sys.exit(f"--file {args.file} not found.")

    if args.date:
        target_date = datetime.strptime(args.date, "%Y-%m-%d").date()
    else:
        today = datetime.now(LOCAL_TZ).date()
        days_ahead = (6 - today.weekday()) % 7 or 7  # next Sunday, weekday(): Mon=0..Sun=6
        target_date = today + timedelta(days=days_ahead)

    out_path = args.out or (OUTPUT_DIR / f"columbia_basin_{args.source}_"
                             f"{metric_tag(args.metric, args.hour)}_{target_date.isoformat()}.png")
    build_map(args.source, args.metric, args.hour, target_date, out_path, override_path=args.file,
              custom_title=args.title)
