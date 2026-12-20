"""
Columbia Basin Snow Depth Map
Ingalls Weather

Map of snow on the ground across the Columbia Basin, on the same frame and
label towns as the columbia-basin-temps "current temperatures" map: the
Cascade east slopes (Snoqualmie Pass, White Pass, The Dalles) to Spokane, Pullman and
Lewiston, south to the Blue Mountains and the Wallowas. Built the same way
as i84-snow-depth-map (SNODAS + terrain downscaling + point reports), with
hand-entered observer reports favored over every other source.

How the depth field is built (see README for the reasoning):

  1. NOHRSC SNODAS 1 km snow depth (06z) is the background. SNODAS is
     NOAA's operational snow model, which already assimilates ground and
     satellite observations.
  2. Terrain downscaling: inside a ~5 km Gaussian window, depth is regressed
     on SNODAS-cell elevation, and that local depth/elevation slope is
     applied to the ~110 m DEM (AWS Terrain Tiles), so ridges and canyons get
     more or less snow than the 1 km cell average. The result is capped at
     the local SNODAS maximum so it can't invent snow.
  3. Hand-entered observer reports (MANUAL_REPORTS) are favored: they skip
     QC, count MANUAL_WEIGHT times a feed report, push out feed reports
     within MANUAL_EXCLUSION_KM, and set their label's value exactly.
     Reports above the analysis add inches; reports below scale it down by
     their ratio, so a low report never erases thinner snow nearby.
  4. Point reports -- CoCoRaHS, NWS COOP / NOHRSC station obs, NRCS SNOTEL
     -- are quality-checked against the analysis (implausible sensor
     readings rejected), and the remaining residuals are spread with a
     distance- and elevation-weighted kernel (8 km, 250 m), so a valley
     observation corrects the valley but not the ridge above it.

Labels follow the repo default (see CLAUDE.md): value sampled at the
nearest native SNODAS grid point, after the report adjustment.

USAGE
-----
    python build_map.py                 # fetch everything live, then render
    python build_map.py --cached        # re-render from data/ without fetching
    python build_map.py --title "..."   # custom title
"""

import argparse
import json
import math
import warnings
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore", category=FutureWarning)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.colors import BoundaryNorm, ListedColormap, to_rgb
from matplotlib.transforms import offset_copy
import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import gaussian_filter, maximum_filter, uniform_filter

import cartopy.crs as ccrs
from shapely.geometry import shape
from PIL import Image

import fetch_data

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
MAPS_DIR = REPO_ROOT / "maps"
ASSETS_DIR = REPO_ROOT / "assets"
THIS_DIR = Path(__file__).resolve().parent
DATA_DIR = fetch_data.DATA_DIR
OUTPUT_DIR = THIS_DIR / "output"

ADMIN1_LINES_FILE = MAPS_DIR / "admin1_boundary_lines.json"
COUNTIES_FILE = MAPS_DIR / "counties_wa_or_id.geojson"
ROAD_FILES = ["oregon_roads.geojson", "idaho_roads.geojson", "washington_roads.geojson"]
LOGO_FILE = ASSETS_DIR / "ingalls_weather_logo.png"

MOTORWAY_TYPES = {"motorway", "motorway_link"}
TRUNK_TYPES = {"trunk", "trunk_link"}
MOTORWAY_COLOR = "#8FB8E0"  # pastel blue
TRUNK_COLOR = "#F2B880"     # pastel orange

POPPINS_REG_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf"
POPPINS_SEMIBOLD_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-SemiBold.ttf"
POPPINS_BOLD_PATH = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"

LOCAL_TZ = ZoneInfo("America/Los_Angeles")

# ---------------------------------------------------------------------------
# Figure geometry -- the columbia-basin-temps canvas.
# ---------------------------------------------------------------------------
FIG_WIDTH_IN, FIG_HEIGHT_IN = 10, 8.9   # same canvas as the columbia-basin-temps map
FIG_DPI = 200
AXES_RECT = [0.03, 0.15, 0.94, 0.75]  # left edge lines up with the title
MAP_FRAME_INSET_PX = 22

# ---------------------------------------------------------------------------
# Map domain -- CURRENT_DOMAIN of columbia-basin-temps/build_map.py (the
# zoomed "current temperatures" map), so the two maps line up.
# ---------------------------------------------------------------------------
LON_MIN, LON_MAX = -122.0, -116.2
LAT_MIN, LAT_MAX = 44.95, 47.9
CENTER_LON, CENTER_LAT = -119.1, 46.4

# Fine analysis / display grid (~200 m), padded past the frame.
GRID_PAD_LON, GRID_PAD_LAT = 0.25, 0.2
GRID_DLON, GRID_DLAT = 0.0025, 0.0018
TERRAIN_ZOOM = 10

# Terrain downscaling
DOWNSCALE_SIGMA_CELLS = 5.0     # Gaussian regression window, SNODAS cells (~5 km)
DOWNSCALE_VAR_FLOOR_M = 40.0    # damps the slope where relief is small
DOWNSCALE_MAX_SLOPE = 0.06      # in of depth per m of elevation, cap
DOWNSCALE_CAP_FACTOR = 1.15     # never above 1.15 x the local SNODAS max (+0.5")

# Report adjustment
OBS_RADIUS_KM = 8.0
OBS_ELEV_SCALE_M = 250.0
OBS_DAMPING = 0.25              # 0 = draw fully to the report; larger = softer
OBS_QC_ABS_IN = 10.0            # reject if |report - analysis| exceeds the larger of
OBS_QC_FRAC = 0.6               # these two (fraction of the larger value)
OBS_STALE_WEIGHT = 0.5          # reports older than the SNODAS snapshot count half

# ---------------------------------------------------------------------------
# Snow depth colors -- fixed inch bins. Pale ice blue through blue and violet
# to magenta and warm tones for deep mountain snowpack, the same blue/violet
# family as the repo's snowfall maps. Below the first edge the ground is
# drawn bare (hillshaded land).
# ---------------------------------------------------------------------------
DEPTH_EDGES = [0.5, 1, 2, 3, 4, 6, 8, 12, 18, 24, 36, 48, 999]
DEPTH_COLORS = [
    "#d4eaf6",  # 0.5-1
    "#a9d1ee",  # 1-2
    "#7cb3e3",  # 2-3
    "#4f92d2",  # 3-4
    "#2f6fbd",  # 4-6
    "#2a4c9e",  # 6-8
    "#4a3796",  # 8-12
    "#7a2f98",  # 12-18
    "#aa2f93",  # 18-24
    "#d8418f",  # 24-36
    "#ef7a7a",  # 36-48
    "#f6b26b",  # 48+
]
BARE_COLOR = "#e3e1da"

# Labeled points -- the same towns, positions and nudges as the
# columbia-basin-temps current-temperature map (CURRENT_LABELS there),
# except Snoqualmie Pass in place of Stampede Pass, plus White Pass.
# (name, lon, lat, (dx_pt, dy_pt) nudge of the whole label)
LABELS = [
    ("Snoqualmie Pass", -121.4137, 47.4245, (0, 0)),
    ("White Pass", -121.3911, 46.6369, (0, 0)),
    ("Wenatchee", -120.3103, 47.4235, (0, 0)),
    ("Ellensburg", -120.5478, 46.9965, (0, 0)),
    ("Yakima", -120.5059, 46.6021, (0, 0)),
    ("Sunnyside", -120.0081, 46.3237, (0, 0)),
    ("The Dalles", -121.1787, 45.5946, (0, -6)),
    ("Moses Lake", -119.2781, 47.1301, (0, 0)),
    ("Othello", -119.1753, 46.8257, (0, 0)),
    ("Goldendale", -120.8217, 45.8207, (0, 10)),   # clear of The Dalles
    ("Enterprise", -117.2788, 45.4265, (0, 0)),
    ("Tri-Cities", -119.1741, 46.2455, (0, 0)),
    ("Hermiston", -119.2895, 45.8404, (0, 0)),
    ("Pendleton", -118.7879, 45.6721, (0, -14)),   # clear of Hermiston
    ("Lexington", -119.6859, 45.4451, (0, 0)),
    ("Walla Walla", -118.3430, 46.0646, (0, 0)),
    ("La Grande", -118.0877, 45.3246, (0, 0)),
    ("Spokane", -117.4260, 47.6588, (0, 0)),
    ("Pullman", -117.1817, 46.7298, (0, 0)),
    ("Lewiston", -117.0177, 46.4165, (0, 0)),
]

# Hand-entered observer reports (not in any feed). These are favored over
# every other source:
#   * they skip QC and count MANUAL_WEIGHT times a feed report,
#   * feed reports within MANUAL_EXCLUSION_KM and MANUAL_EXCLUSION_ELEV_M
#     of one are dropped,
#   * a report tied to a label sets that label's value exactly (several
#     reports on one label are averaged, e.g. the Tri-Cities).
# depth: inches, or "T" for a trace (shown as <0.5"). elev_ft: the report's
# own elevation where the DEM at the given point may be off (ski area base
# and summit); None = take it from the DEM.
# Update or remove these before each run -- they don't expire on their own.
# (name, lon, lat, depth, elev_ft, label or None)
MANUAL_TIME = "2026-12-20 09:00"  # local time the reports stand for
MANUAL_REPORTS = [
    ("Hermiston", -119.2895, 45.8404, 0.0, None, "Hermiston"),
    ("West Richland", -119.3614, 46.3043, 0.0, None, "Tri-Cities"),
    ("Pasco", -119.1006, 46.2396, 0.0, None, "Tri-Cities"),
    ("Kennewick", -119.1372, 46.2112, 0.0, None, "Tri-Cities"),
    ("Stanfield", -119.2167, 45.7804, "T", None, None),
    ("Pendleton", -118.7886, 45.6721, 1.5, None, "Pendleton"),
    ("Athena", -118.4905, 45.8118, 0.5, None, None),
    ("Meacham", -118.4219, 45.5104, 7.0, None, None),
    ("Ione", -119.8256, 45.5004, 1.0, None, None),
    ("Heppner", -119.5578, 45.3532, 2.75, None, None),
    ("Heppner 3 S", -119.5560, 45.3097, 3.0, None, None),
    ("Benton City", -119.4878, 46.2632, 0.0, None, None),
    ("Prosser", -119.7689, 46.2068, "T", None, None),
    ("Lonerock", -119.8828, 45.0893, 2.5, None, None),
    ("Cove", -117.8085, 45.2968, "T", None, None),
    ("Bluewood base", -117.8508, 46.0828, 16.0, 4545, None),
    ("Bluewood summit", -117.8630, 46.0700, 20.0, 5670, None),
    ("Harrah", -120.5420, 46.4043, "T", None, None),
    ("Tieton", -120.7553, 46.7018, 4.0, None, None),
    ("Ellensburg", -120.5478, 46.9965, 2.0, None, "Ellensburg"),
    ("East Wenatchee", -120.2931, 47.4157, 0.5, None, "Wenatchee"),
    ("Spokane", -117.4260, 47.6588, "T", None, "Spokane"),
    ("White Salmon", -121.4865, 45.7500, 8.0, 2000, None),
    ("White Pass base", -121.3911, 46.6369, 25.0, 4500, "White Pass"),
    ("White Pass summit", -121.4045, 46.6265, 65.0, 6500, None),
    ("Snoqualmie base", -121.4137, 47.4245, 27.0, 3000, "Snoqualmie Pass"),
]
TRACE_IN = 0.05
MANUAL_WEIGHT = 4.0
MANUAL_EXCLUSION_KM = 3.0
MANUAL_EXCLUSION_ELEV_M = 150.0  # ...and within this much elevation (keeps upper-mountain sites)

NAME_FONTSIZE = 12.5
VALUE_FONTSIZE = 20
VALUE_GAP_PT = 7.0

# Report markers -- shape by network, filled with the depth color.
MARKERS = {"CoCoRaHS": ("o", 42), "NWS": ("s", 36), "SNOTEL": ("^", 52), "Manual": ("D", 40)}
MARKER_LABELS = {"CoCoRaHS": "CoCoRaHS", "NWS": "NWS / COOP", "SNOTEL": "SNOTEL",
                 "Manual": "Observer reports"}


def label_text(val, trace=False, manual=False):
    """Value text for a label, or None for name only. A hand-entered value
    is shown as given (a trace as <0.5"); an analysis value to the nearest
    0.5" under 3" and whole inches above."""
    if trace:
        return '<0.5"'
    if manual:
        return f'{val:g}"' if val > 0 else None
    if val < 0.25:
        return None
    if val < 0.5:
        return '<0.5"'
    if val < 3:
        return f'{round(val * 2) / 2:g}"'
    return f'{val:.0f}"'


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def depth_cmap():
    return ListedColormap(DEPTH_COLORS), BoundaryNorm(DEPTH_EDGES, len(DEPTH_COLORS))


def depth_rgb(d):
    cmap, norm = depth_cmap()
    return np.array(cmap(norm(np.clip(d, DEPTH_EDGES[0], 998)))[..., :3])


def km_between(lon1, lat1, lon2, lat2):
    dx = (lon2 - lon1) * 111.2 * np.cos(np.radians((lat1 + lat2) / 2))
    dy = (lat2 - lat1) * 111.2
    return np.hypot(dx, dy)


def hillshade(dem, dlon, dlat, lat_mid, azimuth=315, altitude=45):
    dx = dlon * 111_320 * math.cos(math.radians(lat_mid))
    dy = dlat * 111_320
    gy, gx = np.gradient(dem, dy, dx)  # rows are lat-ascending (north up)
    slope = np.arctan(np.hypot(gx, gy) * 1.6)  # mild vertical exaggeration
    aspect = np.arctan2(-gx, -gy)  # direction the slope faces, from north
    az, alt = math.radians(azimuth), math.radians(altitude)
    return np.clip(np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect), 0, 1)


def load_lines(path):
    with open(path) as f:
        return [shape(feat["geometry"]) for feat in json.load(f)["features"]]


def load_roads():
    motorway, trunk = [], []
    for name in ROAD_FILES:
        with open(MAPS_DIR / name) as f:
            for feat in json.load(f)["features"]:
                hwy = feat["properties"].get("highway")
                if hwy in MOTORWAY_TYPES:
                    motorway.append(shape(feat["geometry"]))
                elif hwy in TRUNK_TYPES:
                    trunk.append(shape(feat["geometry"]))
    return motorway, trunk


def fine_grid():
    lon = np.arange(LON_MIN - GRID_PAD_LON, LON_MAX + GRID_PAD_LON + 1e-9, GRID_DLON)
    lat = np.arange(LAT_MIN - GRID_PAD_LAT, LAT_MAX + GRID_PAD_LAT + 1e-9, GRID_DLAT)
    return lon, lat


def load_terrain(lon, lat):
    cache = DATA_DIR / "terrain.npz"
    key = f"{lon[0]:.4f},{lon[-1]:.4f},{lat[0]:.4f},{lat[-1]:.4f},{len(lon)},{len(lat)},{TERRAIN_ZOOM}"
    if cache.exists():
        z = np.load(cache)
        if str(z["key"]) == key:
            return z["dem"]
    dem = fetch_data.fetch_terrain(lon, lat, TERRAIN_ZOOM)
    np.savez_compressed(cache, dem=dem.astype(np.float32), key=key)
    return dem


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
class Analysis:
    def __init__(self, snodas_lat, snodas_lon, snodas_in, flon, flat, dem):
        # SNODAS rows come north-to-south; flip to ascending latitude.
        self.slat = snodas_lat[::-1]
        self.slon = snodas_lon
        self.sd = np.nan_to_num(snodas_in[::-1], nan=0.0)
        self.flon, self.flat, self.dem = flon, flat, dem
        self.FLON, self.FLAT = np.meshgrid(flon, flat)

        # DEM averaged over each ~1 km SNODAS cell, sampled at cell centers.
        k_lon = max(1, round((1 / 120) / GRID_DLON))
        k_lat = max(1, round((1 / 120) / GRID_DLAT))
        dem_cell = uniform_filter(dem, size=(k_lat, k_lon), mode="nearest")
        SLON, SLAT = np.meshgrid(self.slon, self.slat)
        self.zc = RegularGridInterpolator((flat, flon), dem_cell, bounds_error=False, fill_value=None)(
            (SLAT, SLON))

        # Local depth-vs-elevation regression on the SNODAS grid.
        G = lambda a: gaussian_filter(a, DOWNSCALE_SIGMA_CELLS, mode="nearest")
        mz, md = G(self.zc), G(self.sd)
        czz = G(self.zc * self.zc) - mz ** 2
        czd = G(self.zc * self.sd) - mz * md
        self.slope = np.clip(czd / (czz + DOWNSCALE_VAR_FLOOR_M ** 2), 0, DOWNSCALE_MAX_SLOPE)
        self.local_max = maximum_filter(self.sd, size=5, mode="nearest")

        interp = lambda a: RegularGridInterpolator((self.slat, self.slon), a, bounds_error=False,
                                                   fill_value=None)((self.FLAT, self.FLON))
        base = np.maximum(interp(self.sd), 0)
        cap = interp(self.local_max)
        fine = base + interp(self.slope) * (dem - interp(self.zc))
        fine = np.clip(fine, 0, cap * DOWNSCALE_CAP_FACTOR + 0.5)
        fine[cap < 0.05] = 0.0
        self.downscaled = fine
        self.kept, self.rejected = [], []
        self.corr = np.zeros_like(fine)

    def fine_at(self, field, lon, lat):
        i = int(np.clip(round((lat - self.flat[0]) / GRID_DLAT), 0, len(self.flat) - 1))
        j = int(np.clip(round((lon - self.flon[0]) / GRID_DLON), 0, len(self.flon) - 1))
        return field[i, j]

    def native_cell(self, lon, lat):
        i = int(np.abs(self.slat - lat).argmin())
        j = int(np.abs(self.slon - lon).argmin())
        return i, j

    def apply_reports(self, obs, snodas_valid):
        for o in obs:
            ana = self.fine_at(self.downscaled, o["lon"], o["lat"])
            o["analysis_in"] = float(ana)
            manual = o["source"] == "Manual"
            if manual and o.get("elev_ft") is not None:
                o["z_m"] = o["elev_ft"] / 3.28084  # stated elevation (ski area base/summit)
            else:
                o["z_m"] = float(self.fine_at(self.dem, o["lon"], o["lat"]))
            diff = o["depth_in"] - ana
            # Hand-entered observer reports are trusted: no QC.
            if not manual and abs(diff) > max(OBS_QC_ABS_IN, OBS_QC_FRAC * max(o["depth_in"], ana)):
                self.rejected.append(o)
                continue
            o["residual_in"] = float(diff)
            # A report above the analysis adds inches; one below scales the
            # analysis down by its ratio, so a low report (e.g. Bluewood at
            # half of SNODAS) halves nearby snow instead of subtracting its
            # full deficit and erasing thinner snow on nearby ridges.
            o["add_in"] = max(float(diff), 0.0)
            o["rel"] = min(o["depth_in"] / ana - 1.0, 0.0) if ana > 0 else 0.0
            t = datetime.fromisoformat(o["time_utc"])
            o["weight"] = OBS_STALE_WEIGHT if t < snodas_valid else 1.0
            if manual:
                o["weight"] *= MANUAL_WEIGHT
            self.kept.append(o)

        add = np.zeros_like(self.downscaled)
        rel = np.zeros_like(self.downscaled)
        den = np.zeros_like(self.downscaled)
        for o in self.kept:
            w = self._weights(self.FLON, self.FLAT, self.dem, o)
            add += w * o["add_in"]
            rel += w * o["rel"]
            den += w
        self.final = np.maximum(self.downscaled * (1 + rel / (den + OBS_DAMPING)) + add / (den + OBS_DAMPING), 0)
        self.corr = self.final - self.downscaled

    def _weights(self, lon, lat, z, o):
        r = km_between(o["lon"], o["lat"], lon, lat)
        return (o["weight"] * np.exp(-(r / OBS_RADIUS_KM) ** 2) *
                np.exp(-((z - o["z_m"]) / OBS_ELEV_SCALE_M) ** 2))

    def label_value(self, lon, lat):
        """Nearest native SNODAS cell, plus the report adjustment evaluated at
        that cell's center and mean elevation."""
        i, j = self.native_cell(lon, lat)
        clon, clat, cz = self.slon[j], self.slat[i], self.zc[i, j]
        add = rel = den = 0.0
        for o in self.kept:
            w = float(self._weights(clon, clat, cz, o))
            add += w * o["add_in"]
            rel += w * o["rel"]
            den += w
        val = self.sd[i, j] * (1 + rel / (den + OBS_DAMPING)) + add / (den + OBS_DAMPING)
        return max(val, 0.0), self.sd[i, j], cz


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------
def build_map(title, output_path):
    poppins_reg = fm.FontProperties(fname=POPPINS_REG_PATH)
    poppins_semibold = fm.FontProperties(fname=POPPINS_SEMIBOLD_PATH)
    poppins_bold = fm.FontProperties(fname=POPPINS_BOLD_PATH)

    sn = np.load(DATA_DIR / "snodas.npz")
    snodas_valid = datetime.fromisoformat(str(sn["valid"]))
    with open(DATA_DIR / "obs.json") as f:
        od = json.load(f)
    obs, lsrs = od["obs"], od["lsrs"]

    flon, flat = fine_grid()
    print(f"Fine grid {len(flon)}x{len(flat)}; loading terrain...")
    dem = load_terrain(flon, flat)

    print("Downscaling SNODAS to terrain...")
    an = Analysis(sn["lat"], sn["lon"], sn["depth_in"], flon, flat, dem)
    t = datetime.strptime(MANUAL_TIME, "%Y-%m-%d %H:%M").replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc)
    manual_obs = []
    for name, lon_m, lat_m, depth, elev_ft, label in MANUAL_REPORTS:
        trace = depth == "T"
        manual_obs.append(dict(id=f"manual:{name}", name=name, lat=lat_m, lon=lon_m, elev_ft=elev_ft,
                               depth_in=TRACE_IN if trace else float(depth), trace=trace, label=label,
                               time_utc=t.isoformat(), source="Manual", network="Observer report"))
    # Observer reports win: drop feed reports right on top of one.
    def elev_m(o):
        if o.get("elev_ft") is not None:
            return o["elev_ft"] / 3.28084
        return float(an.fine_at(dem, o["lon"], o["lat"]))
    displaced = [o for o in obs if any(
        km_between(o["lon"], o["lat"], m["lon"], m["lat"]) < MANUAL_EXCLUSION_KM
        and abs(elev_m(o) - elev_m(m)) < MANUAL_EXCLUSION_ELEV_M for m in manual_obs)]
    obs = [o for o in obs if o not in displaced] + manual_obs
    for o in displaced:
        print(f"Feed report displaced by an observer report: {o['source']} {o['name']} {o['depth_in']:.1f}\"")
    an.apply_reports(obs, snodas_valid)
    print("Observer reports (report / terrain-downscaled SNODAS at the spot):")
    for o in manual_obs:
        rpt = "T" if o["trace"] else f"{o['depth_in']:g}\""
        print(f"  {o['name']:16s} {rpt:>6s} / {o['analysis_in']:5.1f}\""
              f"{'   -> ' + o['label'] + ' label' if o['label'] else ''}")
    manual = {}
    for o in manual_obs:
        if o["label"]:
            manual.setdefault(o["label"], []).append(o)
    final = an.final

    in_map = lambda o: LON_MIN <= o["lon"] <= LON_MAX and LAT_MIN <= o["lat"] <= LAT_MAX
    print(f"Reports: {len(an.kept)} used ({sum(in_map(o) for o in an.kept)} inside the frame), "
          f"{len(an.rejected)} rejected by QC")
    for o in sorted(an.rejected, key=lambda o: -o["lat"]):
        print(f"  REJECTED {o['source']:8s} {o['name'][:26]:26s} report {o['depth_in']:6.1f}\"  "
              f"analysis {o['analysis_in']:5.1f}\"")
    print("Reports inside the frame (report / terrain-downscaled SNODAS before adjustment):")
    for o in sorted([o for o in an.kept if in_map(o)], key=lambda o: -o["lat"]):
        print(f"  {o['source']:8s} {o['name'][:26]:26s} {o['z_m'] * 3.28084:6,.0f} ft  "
              f"{o['depth_in']:5.1f}\" / {o['analysis_in']:5.1f}\"   {o['time_utc'][:16]}z")

    hrrr = None
    if (DATA_DIR / "hrrr.npz").exists():
        hz = np.load(DATA_DIR / "hrrr.npz")
        hrrr = (hz["lat"], hz["lon"], hz["depth_in"], str(hz["valid"]))

    print("Label readout (nearest native SNODAS cell):")
    print(f"  {'':13s} {'map':>5s} {'SNODAS':>7s} {'HRRR':>6s}  cell elev")
    label_vals = {}
    for name, lon_c, lat_c, _ in LABELS:
        val, raw, cz = an.label_value(lon_c, lat_c)
        txt = label_text(val)
        if name in manual:  # observer reports set their label exactly
            rs = manual[name]
            if all(o["trace"] for o in rs):
                val, txt = TRACE_IN, label_text(0, trace=True)
            else:
                val = float(np.mean([0.0 if o["trace"] else o["depth_in"] for o in rs]))
                txt = label_text(val, manual=True)
        label_vals[name] = txt
        h = ""
        if hrrr is not None:
            d = (hrrr[0] - lat_c) ** 2 + ((hrrr[1] - lon_c) * math.cos(math.radians(lat_c))) ** 2
            h = f"{hrrr[2][np.unravel_index(d.argmin(), d.shape)]:5.1f}\""
        src = "observer" if name in manual else "analysis"
        print(f"  {name:13s} {val:4.1f}\" {raw:6.1f}\" {h:>6s}  {cz * 3.28084:6,.0f} ft  "
              f"label {txt or '(name only)'} [{src}]")
    if lsrs:
        print("NWS Local Storm Reports (new snowfall, context only):")
        for l in sorted(lsrs, key=lambda l: l["valid"]):
            t = datetime.fromisoformat(l["valid"].replace("Z", "+00:00")).astimezone(LOCAL_TZ)
            print(f"  {t:%a %H:%M} {l['magnitude']:>5}\"  {l['city']}, {l['state']} -- {l['remark'][:60]}")

    # ---- Shaded relief + depth colors, composited to one RGB raster ----
    shade = hillshade(dem, GRID_DLON, GRID_DLAT, CENTER_LAT)
    shade_n = shade / math.sin(math.radians(45))  # 1.0 on flat ground
    rgb = np.empty(final.shape + (3,))
    rgb[:] = to_rgb(BARE_COLOR)
    snow = final >= DEPTH_EDGES[0]
    rgb[snow] = depth_rgb(final[snow])
    mult = np.where(snow, 0.72 + 0.28 * shade_n, 0.50 + 0.50 * shade_n)
    rgb = np.clip(rgb * np.clip(mult, 0, 1.18)[..., None], 0, 1)

    print("Loading basemap layers...")
    admin1 = load_lines(ADMIN1_LINES_FILE)
    counties = load_lines(COUNTIES_FILE)
    motorway, trunk = load_roads()

    proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                     satellite_height=4_000_000)
    pc = ccrs.PlateCarree()
    fig = plt.figure(figsize=(FIG_WIDTH_IN, FIG_HEIGHT_IN), dpi=FIG_DPI)
    fig.patch.set_facecolor("#f7f6f2")
    ax = fig.add_axes(AXES_RECT, projection=proj)
    ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=pc)
    ax.patch.set_facecolor("white")

    half_lon, half_lat = GRID_DLON / 2, GRID_DLAT / 2
    ax.imshow(rgb, transform=pc, origin="lower", interpolation="bilinear", zorder=1,
              extent=[flon[0] - half_lon, flon[-1] + half_lon, flat[0] - half_lat, flat[-1] + half_lat],
              regrid_shape=(2600, 2600))

    ax.add_geometries(counties, crs=pc, facecolor="none", edgecolor=(0.35, 0.27, 0.2, 0.35),
                      linewidth=0.45, zorder=2)
    ax.add_geometries(admin1, crs=pc, facecolor="none", edgecolor="#5a4632", linewidth=1.1, zorder=2.1)
    ax.add_geometries(trunk, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR, linewidth=1.0, zorder=2.6)
    # The interstates get a dark casing to stand out
    # on blue snow colors.
    ax.add_geometries(motorway, crs=pc, facecolor="none", edgecolor=(0.08, 0.1, 0.14, 0.75),
                      linewidth=3.0, zorder=2.7)
    ax.add_geometries(motorway, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR, linewidth=1.7, zorder=2.8)

    # Reports, colored by their own measured depth.
    for src, (marker, size) in MARKERS.items():
        pts = [o for o in an.kept if o["source"] == src and in_map(o)]
        if not pts:
            continue
        cols = [depth_rgb(np.array([o["depth_in"]]))[0] if o["depth_in"] >= DEPTH_EDGES[0]
                else to_rgb(BARE_COLOR) for o in pts]
        ax.scatter([o["lon"] for o in pts], [o["lat"] for o in pts], transform=pc, marker=marker, s=size,
                   c=cols, edgecolors="black", linewidths=0.8, zorder=50)

    # Labels -- repo default (CLAUDE.md / blue-mountains-downslope-map).
    geodetic_transform = pc._as_mpl_transform(ax)
    name_stroke = [pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))]
    value_stroke = [pe.withStroke(linewidth=2.2, foreground=(0, 0, 0, 0.9))]
    for name, lon_c, lat_c, (nx, ny) in LABELS:
        name_tr = offset_copy(geodetic_transform, fig=fig, x=nx, y=ny, units="points")
        t = ax.text(lon_c, lat_c, f" {name} ", fontsize=NAME_FONTSIZE, fontproperties=poppins_semibold,
                    color="white", ha="center", va="center", zorder=101, transform=name_tr,
                    bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                              alpha=0.50, edgecolor="none"))
        t.set_path_effects(name_stroke)
        val = label_vals[name]
        if val is None:
            continue  # no snow: name only
        val_tr = offset_copy(geodetic_transform, fig=fig, x=nx, y=ny + VALUE_GAP_PT, units="points")
        v = ax.text(lon_c, lat_c, val, fontsize=VALUE_FONTSIZE, fontproperties=poppins_bold,
                    color="white", ha="center", va="bottom", zorder=102, transform=val_tr)
        v.set_path_effects(value_stroke)

    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.6)

    # ---- Colorbar: one equal block per bin, edges labeled ----
    fig.canvas.draw()
    frame_px = ax.get_window_extent()
    frame_left = frame_px.x0 / (FIG_WIDTH_IN * FIG_DPI)
    frame_right = frame_px.x1 / (FIG_WIDTH_IN * FIG_DPI)
    cbar_width, cbar_height = (frame_right - frame_left) * 0.62, 0.018
    cbar_left = (frame_left + frame_right) / 2 - cbar_width / 2
    cbar_bottom = 0.078
    n = len(DEPTH_COLORS)
    cax = fig.add_axes([cbar_left, cbar_bottom, cbar_width, cbar_height])
    cax.imshow(np.arange(n).reshape(1, -1), aspect="auto", cmap=ListedColormap(DEPTH_COLORS),
               norm=BoundaryNorm(np.arange(n + 1) - 0.5, n), extent=[0, n, 0, 1])
    for x in range(1, n):
        cax.axvline(x, color="#f7f6f2", linewidth=0.8)
    cax.set_yticks([])
    cax.set_xlim(0, n)
    cax.set_xticks(range(1, n))
    cax.set_xticklabels([f'{e:g}"' for e in DEPTH_EDGES[1:-1]])
    for spine in cax.spines.values():
        spine.set_edgecolor("#8a887e")
        spine.set_linewidth(0.6)
    cax.tick_params(labelsize=8.5, color="#8a887e", labelcolor="#2b2a26")
    for label in cax.get_xticklabels():
        label.set_fontproperties(poppins_reg)
    fig.text(cbar_left - 0.012, cbar_bottom + cbar_height / 2, "Snow depth", fontsize=9.5,
             fontproperties=poppins_reg, color="#2b2a26", ha="right", va="center")

    # Report legend, right of the colorbar.
    lx = cbar_left + cbar_width + 0.022
    ly = cbar_bottom + cbar_height / 2
    lax = fig.add_axes([0, 0, 1, 1], facecolor="none")
    lax.set_axis_off()
    lax.set_xlim(0, 1)
    lax.set_ylim(0, 1)
    for k, (src, (marker, size)) in enumerate(MARKERS.items()):
        y = ly + 0.024 - k * 0.016
        lax.scatter([lx], [y], marker=marker, s=size * 0.75, c=[to_rgb("#4f92d2")], edgecolors="black",
                    linewidths=0.7)
        lax.text(lx + 0.011, y, MARKER_LABELS[src], fontsize=8, fontproperties=poppins_reg, color="#2b2a26",
                 ha="left", va="center")

    # ---- Title / subtitle / credits (24-hour time) ----
    newest_obs = max((datetime.fromisoformat(o["time_utc"]) for o in an.kept), default=snodas_valid)
    when = newest_obs.astimezone(LOCAL_TZ)
    fig.text(0.03, 0.975, title, fontsize=22, fontproperties=poppins_reg, color="#2b2a26", ha="left", va="top")
    fig.text(0.03, 0.937, f"Valid {when:%A %d %b, %H:%M} PT",
             fontsize=12, fontproperties=poppins_reg, color="#5a584f", ha="left", va="top")
    n_in = sum(in_map(o) for o in an.kept)
    sv = snodas_valid.astimezone(LOCAL_TZ)
    fig.text(0.5, 0.012,
             f"NOHRSC SNODAS 1 km ({sv:%d %b %H:%M} {sv.tzname()}) downscaled to terrain, adjusted to {n_in} "
             f"CoCoRaHS, NWS, SNOTEL & observer reports — Ingalls Weather",
             fontsize=8.5, fontproperties=poppins_reg, color="#8a887e", ha="center", va="bottom")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, facecolor=fig.get_facecolor(), dpi=FIG_DPI)
    plt.close(fig)
    print(f"Saved base map to {output_path}")

    # Logo, bottom-right inside the frame (same approach as blue-mountains-downslope-map).
    if LOGO_FILE.exists():
        base = Image.open(output_path).convert("RGB")
        bw, bh = base.size
        arr = np.array(base)
        y = bh // 2
        black_cols = [x for x in range(bw) if (arr[y, x] < 40).all()]
        x = bw // 2
        black_rows = [yy for yy in range(bh) if (arr[yy, x] < 40).all()]
        fr = max(black_cols) if black_cols else bw - 20
        fb = max(black_rows) if black_rows else bh - 20
        logo = Image.open(LOGO_FILE).convert("RGB")
        target_w = int(bw * 0.08)
        target_h = int(logo.height * target_w / logo.width)
        base.paste(logo.resize((target_w, target_h), Image.LANCZOS),
                   (fr - MAP_FRAME_INSET_PX - target_w, fb - MAP_FRAME_INSET_PX - target_h))
        base.save(output_path)
    else:
        print(f"NOTE: logo not found at {LOGO_FILE}, skipping.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Columbia Basin snow depth map (SNODAS + terrain + reports).")
    parser.add_argument("--cached", action="store_true", help="Re-render from data/ without fetching.")
    parser.add_argument("--title", type=str, default="Columbia Basin Snow Depth", help="Map title.")
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path.")
    args = parser.parse_args()

    if not args.cached:
        fetch_data.fetch_all()
    stamp = datetime.now(timezone.utc).astimezone(LOCAL_TZ)
    out = args.out or OUTPUT_DIR / f"columbia_basin_snow_depth_{stamp:%Y%m%d_%H%M}.png"
    build_map(args.title, out)
