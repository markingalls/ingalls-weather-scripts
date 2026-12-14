"""
Northeast Oregon Snow Depth Map
Ingalls Weather

Square (Instagram) map of snow on the ground across northeast Oregon,
framed on the I-84 corridor from Hermiston over the Blue Mountains,
through La Grande and Baker City, down the Burnt River and Snake River to
Ontario and the Idaho state line, with a few towns off the corridor.

How the depth field is built (see README for the reasoning):

  1. NOHRSC SNODAS 1 km snow depth (06z) is the background. SNODAS is
     NOAA's operational snow model, which already assimilates ground and
     satellite observations.
  2. Terrain downscaling: inside a ~5 km Gaussian window, depth is regressed
     on SNODAS-cell elevation, and that local depth/elevation slope is
     applied to the ~110 m DEM (AWS Terrain Tiles), so ridges and canyons get
     more or less snow than the 1 km cell average. The result is capped at
     the local SNODAS maximum so it can't invent snow.
  3. Point reports -- CoCoRaHS, NWS COOP / NOHRSC station obs, NRCS SNOTEL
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
# Figure geometry -- square for posting.
# ---------------------------------------------------------------------------
FIG_WIDTH_IN, FIG_HEIGHT_IN = 10, 10
FIG_DPI = 200
AXES_RECT = [0.03, 0.135, 0.94, 0.765]  # left edge lines up with the title
MAP_FRAME_INSET_PX = 22

# ---------------------------------------------------------------------------
# Map domain -- I-84 from Hermiston to Ontario / the Snake River. Sized so
# the projected map fills the square canvas's axes box.
# ---------------------------------------------------------------------------
LON_MIN, LON_MAX = -119.78, -116.17
LAT_MIN, LAT_MAX = 43.86, 45.98
CENTER_LON, CENTER_LAT = (LON_MIN + LON_MAX) / 2, (LAT_MIN + LAT_MAX) / 2

# Fine analysis / display grid (~160 m), padded past the frame.
GRID_PAD_LON, GRID_PAD_LAT = 0.25, 0.2
GRID_DLON, GRID_DLAT = 0.002, 0.0015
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

# Labeled points -- repo default label style (CLAUDE.md). The I-84 towns,
# plus towns off the corridor so the map isn't bare between them.
# Deadman Pass, Stanfield, Union, Haines, Joseph, Prairie City, Richland
# and Farewell Bend were left off because they crowd a neighbor.
# (name, lon, lat, (dx_pt, dy_pt) nudge of the whole label)
LABELS = [
    # I-84
    ("Hermiston", -119.2895, 45.8404, (0, 0)),
    ("Pendleton", -118.7886, 45.6721, (0, 0)),
    ("Meacham", -118.4219, 45.5104, (0, 0)),
    ("La Grande", -118.0877, 45.3246, (0, 0)),
    ("North Powder", -117.9177, 45.0293, (0, 6)),
    ("Baker City", -117.8344, 44.7749, (0, 0)),
    ("Durkee", -117.4627, 44.5849, (0, 0)),
    ("Huntington", -117.2663, 44.3513, (0, 0)),
    ("Ontario", -116.9629, 44.0266, (0, 0)),
    # Off the corridor
    ("Heppner", -119.5578, 45.3532, (0, 0)),
    ("Pilot Rock", -118.8297, 45.4835, (0, -16)),
    ("Ukiah", -118.9311, 45.1335, (0, 0)),
    ("Tollgate", -118.0886, 45.7787, (0, 0)),
    ("Elgin", -117.9177, 45.5649, (0, 0)),
    ("Wallowa", -117.5283, 45.5704, (0, 0)),
    ("Enterprise", -117.2788, 45.4263, (0, 0)),
    ("Imnaha", -116.8337, 45.5615, (0, 0)),
    ("Anthony Lakes", -118.2286, 44.9616, (0, -18)),
    ("Halfway", -117.1121, 44.8779, (0, 0)),
    ("Cambridge", -116.6765, 44.5724, (0, 0)),
    ("Long Creek", -119.1035, 44.7143, (0, 0)),
    ("Sumpter", -118.2033, 44.7510, (0, -14)),
    ("Unity", -118.1916, 44.4393, (0, 0)),
    ("John Day", -118.9533, 44.4160, (0, 0)),
    ("Ironside", -117.9416, 44.3207, (0, 0)),
    ("Seneca", -118.9705, 44.1357, (0, 0)),
    ("Weiser", -116.9693, 44.2510, (0, -8)),
]

# Reports not in any feed, entered by hand: blended into the field like the
# others, and they set their place's label exactly (when the name matches a
# LABELS entry). (name, lon, lat, depth_in, local time "YYYY-MM-DD HH:MM", source)
MANUAL_REPORTS = [
    ("Anthony Lakes", -118.2286, 44.9616, 27.0, "2026-12-14 07:00",
     "Anthony Lakes Mountain Resort base depth (ski area website)"),
]

NAME_FONTSIZE = 12.5
VALUE_FONTSIZE = 20
VALUE_GAP_PT = 7.0

# Report markers -- shape by network, filled with the depth color.
MARKERS = {"CoCoRaHS": ("o", 42), "NWS": ("s", 36), "SNOTEL": ("^", 52)}
MARKER_LABELS = {"CoCoRaHS": "CoCoRaHS", "NWS": "NWS / COOP", "SNOTEL": "SNOTEL"}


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
            o["z_m"] = float(self.fine_at(self.dem, o["lon"], o["lat"]))
            diff = o["depth_in"] - ana
            if abs(diff) > max(OBS_QC_ABS_IN, OBS_QC_FRAC * max(o["depth_in"], ana)):
                self.rejected.append(o)
                continue
            o["residual_in"] = float(diff)
            t = datetime.fromisoformat(o["time_utc"])
            o["weight"] = OBS_STALE_WEIGHT if t < snodas_valid else 1.0
            self.kept.append(o)

        num = np.zeros_like(self.downscaled)
        den = np.zeros_like(self.downscaled)
        for o in self.kept:
            w = self._weights(self.FLON, self.FLAT, self.dem, o)
            num += w * o["residual_in"]
            den += w
        self.corr = num / (den + OBS_DAMPING)
        self.final = np.maximum(self.downscaled + self.corr, 0)

    def _weights(self, lon, lat, z, o):
        r = km_between(o["lon"], o["lat"], lon, lat)
        return (o["weight"] * np.exp(-(r / OBS_RADIUS_KM) ** 2) *
                np.exp(-((z - o["z_m"]) / OBS_ELEV_SCALE_M) ** 2))

    def label_value(self, lon, lat):
        """Nearest native SNODAS cell, plus the report adjustment evaluated at
        that cell's center and mean elevation."""
        i, j = self.native_cell(lon, lat)
        clon, clat, cz = self.slon[j], self.slat[i], self.zc[i, j]
        num = den = 0.0
        for o in self.kept:
            w = float(self._weights(clon, clat, cz, o))
            num += w * o["residual_in"]
            den += w
        return max(self.sd[i, j] + num / (den + OBS_DAMPING), 0.0), self.sd[i, j], cz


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
    for name, lon_m, lat_m, depth, t_local, src in MANUAL_REPORTS:
        t = datetime.strptime(t_local, "%Y-%m-%d %H:%M").replace(tzinfo=LOCAL_TZ).astimezone(timezone.utc)
        obs.append(dict(id=f"manual:{name}", name=name, lat=lat_m, lon=lon_m, elev_ft=None, depth_in=depth,
                        time_utc=t.isoformat(), source="Manual", network=src))
    an.apply_reports(obs, snodas_valid)
    manual = {o["name"]: o for o in obs if o["source"] == "Manual"}
    for o in manual.values():
        status = "used" if o in an.kept else "REJECTED by QC"
        print(f"Manual report {o['name']}: {o['depth_in']:.0f}\" ({o['network']}), analysis "
              f"{o['analysis_in']:.1f}\" -- {status}")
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
        if name in manual:
            val = manual[name]["depth_in"]  # a hand-entered report sets its own label
        label_vals[name] = val
        h = ""
        if hrrr is not None:
            d = (hrrr[0] - lat_c) ** 2 + ((hrrr[1] - lon_c) * math.cos(math.radians(lat_c))) ** 2
            h = f"{hrrr[2][np.unravel_index(d.argmin(), d.shape)]:5.1f}\""
        print(f"  {name:13s} {val:4.1f}\" {raw:6.1f}\" {h:>6s}  {cz * 3.28084:6,.0f} ft")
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
    # I-84 is the story, so the interstates get a dark casing to stand out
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
        if round(val) < 1:
            continue  # no snow (rounds to 0"): name only
        val_tr = offset_copy(geodetic_transform, fig=fig, x=nx, y=ny + VALUE_GAP_PT, units="points")
        v = ax.text(lon_c, lat_c, f'{val:.0f}"', fontsize=VALUE_FONTSIZE, fontproperties=poppins_bold,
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
        y = ly + 0.017 - k * 0.017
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
             f"CoCoRaHS, NWS, SNOTEL{' & ski area' if manual else ''} reports — Ingalls Weather",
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
    parser = argparse.ArgumentParser(description="I-84 corridor snow depth map (SNODAS + terrain + reports).")
    parser.add_argument("--cached", action="store_true", help="Re-render from data/ without fetching.")
    parser.add_argument("--title", type=str, default="Northeast Oregon Snow Depth", help="Map title.")
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path.")
    args = parser.parse_args()

    if not args.cached:
        fetch_data.fetch_all()
    stamp = datetime.now(timezone.utc).astimezone(LOCAL_TZ)
    out = args.out or OUTPUT_DIR / f"i84_snow_depth_{stamp:%Y%m%d_%H%M}.png"
    build_map(args.title, out)
