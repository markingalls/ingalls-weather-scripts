"""
Precambrian Basement Depth Map -- the Nemaha Ridge
Ingalls Weather

Square map of the depth from the ground surface to Precambrian basement
rock across the central U.S., from the USGS 3-layer national geologic model
(land surface minus top of basement, 2.5 km grid).

    python build_map.py                    # downloads the grids once into data/
    python build_map.py --out my_map.png

Lettering comes from ../maps/curved_labels.py. No API keys.
"""

import argparse
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import cartopy.crs as ccrs
import numpy as np
import rasterio
import requests
from PIL import Image
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter
from shapely.geometry import shape

THIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent
sys.path.insert(0, str(REPO_ROOT / "maps"))
from curved_labels import callout, curved_text  # noqa: E402

DATA_DIR = THIS_DIR / "data"
OUTPUT_DIR = THIS_DIR / "output"
ADMIN1_LINES_FILE = REPO_ROOT / "maps" / "admin1_boundary_lines.json"
LOGO_FILE = REPO_ROOT / "assets" / "ingalls_weather_logo.png"
POPPINS = fm.FontProperties(fname="/usr/share/fonts/truetype/google-fonts/Poppins-Regular.ttf")

# RasterFiles_3LYR.zip, Sweetkind and others (2024), https://doi.org/10.5066/P9LGSI6Q
GRIDS_URL = ("https://www.sciencebase.gov/catalog/file/get/6524433ed34e44db0e2ec3ed"
             "?f=__disk__7b%2F74%2F14%2F7b7414b8966d472cfc20aa373a8899123931b3a9")
FT_PER_M = 3.28084

# ---------------------------------------------------------------------------
# Layout (inches on a 10 x 10 page) and map domain
# ---------------------------------------------------------------------------
FIG_IN, FIG_DPI = 10, 200
MARGIN, MAP_BOTTOM, MAP_TOP = 0.3, 1.22, 8.92
MAP_W, MAP_H = FIG_IN - 2 * MARGIN, MAP_TOP - MAP_BOTTOM
# Bottom edge stays north of the Ouachitas, whose basement in the USGS model is
# folded Paleozoic rock, not Precambrian.
CENTER_LON, CENTER_LAT, LAT_SPAN = -96.9, 38.72, 7.3
GRID_W, GRID_E, GRID_S, GRID_N, GRID_SIZE = -104, -90, 33.5, 43.3, 2200

# Uneven depth steps (ft), evenly spaced on the color bar: with even steps the
# Anadarko Basin (36,000+ ft) washes out the ridge.
LEVELS = [0, 500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 5000, 6000, 8000, 10000, 15000, 20000, 30000, 40000]
COLORS = ["#7a1f12", "#a93519", "#cf5524", "#e67e32", "#f2a64b", "#f8ca72", "#f6e4a3", "#dce8b8", "#b0d6b4",
          "#7fc0b4", "#52a3b3", "#3681a8", "#2b5f97", "#28427d", "#1f2a5c", "#130f36"]
CONTOURS = [1000, 2000, 3000, 4000, 6000, 10000, 20000]
RELIEF = 22  # vertical exaggeration of the basement hillshade

# ---------------------------------------------------------------------------
# Humboldt fault zone (lat, lon), south to north. Traced along the steepest
# east-facing basement slope in the USGS grid; no public GIS trace was found.
# South of FAULT_SOLID_FROM the drop fades and the line follows the general
# axis in Gay (2003, Shale Shaker), so it is dashed.
# ---------------------------------------------------------------------------
FAULT = [(37.0, -97.15), (37.55, -96.99), (37.85, -96.85), (38.0, -96.79), (38.15, -96.74), (38.3, -96.66),
         (38.45, -96.64), (38.6, -96.61), (38.75, -96.51), (38.9, -96.45), (39.05, -96.34), (39.2, -96.28),
         (39.35, -96.19), (39.5, -96.09), (39.65, -96.02), (39.8, -96.0), (39.95, -95.98), (40.1, -95.95),
         (40.25, -96.02), (40.4, -96.07), (40.55, -96.05), (40.7, -96.02), (40.85, -95.96), (41.0, -95.96),
         (41.15, -95.96), (41.3, -95.96)]
FAULT_SOLID_FROM = 38.0
FAULT_LABEL_LATS = (37.45, 39.42)

# Shallowest spot in Nemaha County, KS in the 5x5-cell median of the grid (about
# 775 ft). The 600 ft in the callout is the Kansas Geological Survey's figure
# for the county (Bulletin 229); single grid cells beside the fault read as
# little as 350 ft, which is gridding error.
SHALLOWEST = (-96.075, 39.990)
CALLOUT_CENTER = (-93.143, 40.212)

# (text, size, path, curved_text options). Placed by hand: approximate centers
# of each feature, not mapped boundaries.
OZARK = [(-94.427, 37.849), (-93.705, 37.983), (-92.922, 38.017), (-92.143, 37.928), (-91.433, 37.744)]
CKU = [(-99.81, 39.137), (-99.265, 38.929), (-98.693, 38.728), (-98.187, 38.505), (-97.84, 38.264)]
FOREST_CITY = [(-95.481, 39.482), (-94.686, 39.533), (-93.894, 39.453)]
HUGOTON = [(-101.703, 37.971), (-100.851, 37.871), (-99.782, 37.644)]
CHEROKEE = [(-96.297, 36.601), (-95.533, 36.648), (-94.771, 36.582)]
LABELS = [
    ("NEMAHA RIDGE", 18, [(-96.863, 38.292), (-96.611, 38.854), (-96.457, 39.465), (-96.427, 40.052),
                          (-96.436, 40.591), (-96.379, 41.302)], dict(tracking=0.38)),
    ("OZARK PLATEAU", 16.5, OZARK, dict(tracking=0.17)),
    ("(Ozark Dome)", 14, OZARK, dict(tracking=0.06, font="regular", offset=-1.55)),
    ("ANADARKO BASIN", 17, [(-100.954, 36.195), (-100.032, 36.079), (-99.114, 35.857), (-98.261, 35.536),
                            (-97.596, 35.188)], dict(tracking=0.27, light=True)),
    ("ARKOMA BASIN", 13, [(-96.156, 35.207), (-95.255, 35.236), (-94.351, 35.256), (-93.444, 35.288),
                          (-92.655, 35.327)], dict(tracking=0.42, light=True)),
    ("AMARILLO–WICHITA UPLIFT", 8.8, [(-102.196, 35.595), (-101.53, 35.489), (-100.914, 35.327),
                                      (-100.304, 35.191), (-99.625, 35.093)], dict(tracking=0.09)),
    ("MIDCONTINENT RIFT", 10, [(-95.656, 40.944), (-95.127, 41.292), (-94.655, 41.664), (-94.283, 42.042),
                               (-94.073, 42.276)], dict(tracking=0.08)),
    ("CAMBRIDGE ARCH", 12, [(-100.723, 41.199), (-100.403, 40.765), (-100.023, 40.308), (-99.649, 39.851),
                            (-99.28, 39.369)], dict(tracking=0.24)),
    ("SALINA BASIN", 13, [(-99.001, 40.55), (-98.573, 40.237), (-98.181, 39.889), (-97.876, 39.51),
                          (-97.681, 39.096)], dict(tracking=0.26)),
    ("CENTRAL KANSAS", 12, CKU, dict(tracking=0.14)),
    ("UPLIFT", 12, CKU, dict(tracking=0.14, offset=-1.4)),
    ("FOREST CITY", 12, FOREST_CITY, dict(tracking=0.10)),
    ("BASIN", 12, FOREST_CITY, dict(tracking=0.10, offset=-1.4)),
    ("HUGOTON", 13, HUGOTON, dict(tracking=0.22)),
    ("EMBAYMENT", 13, HUGOTON, dict(tracking=0.22, offset=-1.4)),
    ("CHEROKEE", 12, CHEROKEE, dict(tracking=0.14)),
    ("PLATFORM", 12, CHEROKEE, dict(tracking=0.14, offset=-1.4)),
]


def load_grids():
    """(basement elevation, depth below ground) in feet on a regular lat/lon grid."""
    names = ("LandSurf.tif", "TopBasement.tif")
    if not all((DATA_DIR / n).exists() for n in names):
        print("Downloading USGS 3-layer model grids...")
        r = requests.get(GRIDS_URL, timeout=300)
        r.raise_for_status()
        DATA_DIR.mkdir(exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            for n in names:
                (DATA_DIR / n).write_bytes(z.read(f"RasterFiles_3LYR/{n}"))
    feet = {}
    for n in names:
        with rasterio.open(DATA_DIR / n) as src:
            a = src.read(1).astype(float)
            feet[n] = np.where(a == src.nodata, np.nan, a) * FT_PER_M
            src_transform, src_crs = src.transform, src.crs
    base = feet["TopBasement.tif"]
    depth = np.maximum(feet["LandSurf.tif"] - base, 0)

    def regrid(a):
        out = np.full((GRID_SIZE, GRID_SIZE), np.nan)
        reproject(a, out, src_transform=src_transform, src_crs=src_crs, dst_crs="EPSG:4326",
                  dst_transform=from_bounds(GRID_W, GRID_S, GRID_E, GRID_N, GRID_SIZE, GRID_SIZE),
                  resampling=Resampling.cubic_spline, src_nodata=np.nan, dst_nodata=np.nan)
        return out[::-1]
    return regrid(base), regrid(depth)


def shaded_colors(base, depth, cmap):
    rgb = cmap(np.interp(depth, LEVELS, np.linspace(0, 1, len(LEVELS))))[..., :3]
    dy = (GRID_N - GRID_S) / GRID_SIZE * 111_320
    dx = (GRID_E - GRID_W) / GRID_SIZE * 111_320 * math.cos(math.radians(CENTER_LAT))
    gy, gx = np.gradient(gaussian_filter(np.nan_to_num(base / FT_PER_M), 3), dy, dx)
    slope, aspect = np.arctan(np.hypot(gx, gy) * RELIEF), np.arctan2(-gx, -gy)
    az, alt = math.radians(315), math.radians(45)
    shade = (np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)) / math.sin(alt)
    return np.clip(rgb * np.clip(0.5 + 0.5 * shade, 0.55, 1.18)[..., None], 0, 1)


def draw_fault(ax, pc):
    lats, lons = zip(*FAULT)
    trace = PchipInterpolator(lats, lons)
    solid = np.linspace(FAULT_SOLID_FROM, lats[-1], 200)
    dashed = np.linspace(lats[0], FAULT_SOLID_FROM - 0.07, 200)
    # Dash lengths scale with line width, so the casing's pattern is shorter.
    for lat, casing, line in ((solid, "-", "-"), (dashed, (0, (3, 1.8)), (0, (6, 3.6)))):
        kw = dict(transform=pc, solid_capstyle="butt", dash_capstyle="butt")
        ax.plot(trace(lat), lat, color="white", lw=4.6, ls=casing, zorder=20, **kw)
        ax.plot(trace(lat), lat, color="black", lw=2.2, ls=line, zorder=21, **kw)
    # The name runs parallel to a smoothed copy of the fault.
    lat = np.linspace(*FAULT_LABEL_LATS, 9)
    smooth = np.polyval(np.polyfit(lat - lat.mean(), trace(lat), 2), lat - lat.mean())
    return list(zip(smooth, lat))


def build_map(title, out):
    base, depth = load_grids()
    cmap = LinearSegmentedColormap.from_list("basement_depth", COLORS, N=512)
    pc = ccrs.PlateCarree()
    proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                    satellite_height=4_000_000)
    fig = plt.figure(figsize=(FIG_IN, FIG_IN), dpi=FIG_DPI, facecolor="#f7f6f2")
    ax = fig.add_axes([MARGIN / FIG_IN, MAP_BOTTOM / FIG_IN, MAP_W / FIG_IN, MAP_H / FIG_IN], projection=proj)
    y0, y1 = (proj.transform_point(CENTER_LON, CENTER_LAT + s * LAT_SPAN / 2, pc)[1] for s in (-1, 1))
    half_w = (y1 - y0) / 2 * MAP_W / MAP_H

    def set_limits():
        ax.set_xlim(-half_w, half_w)
        ax.set_ylim(y0, y1)

    set_limits()
    ax.imshow(shaded_colors(base, depth, cmap), transform=pc, origin="lower", interpolation="bilinear",
              extent=[GRID_W, GRID_E, GRID_S, GRID_N], regrid_shape=2000, zorder=1)
    set_limits()
    lon, lat = np.linspace(GRID_W, GRID_E, GRID_SIZE), np.linspace(GRID_S, GRID_N, GRID_SIZE)
    ax.contour(lon[::3], lat[::3], gaussian_filter(depth, 4)[::3, ::3], levels=CONTOURS, transform=pc,
               colors=[(0.1, 0.08, 0.06, 0.45)], linewidths=0.6, zorder=1.5)
    with open(ADMIN1_LINES_FILE) as f:
        ax.add_geometries([shape(x["geometry"]) for x in json.load(f)["features"]], crs=pc,
                          facecolor="none", edgecolor="#2e2318", linewidth=1.3, zorder=2)
    fault_path = draw_fault(ax, pc)
    set_limits()

    for text, size, path, options in LABELS:
        curved_text(ax, text, path, size, **options)
    curved_text(ax, "Humboldt Fault Zone", fault_path, 13.5, tracking=0.09, font="italic", offset=-1.75)
    callout(ax, "Ridge’s shallowest point", "about 600 ft below ground", SHALLOWEST, CALLOUT_CENTER)
    set_limits()
    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.6)

    logo = Image.open(LOGO_FILE).convert("RGB")
    w = 0.8 / FIG_IN
    lax = fig.add_axes([(FIG_IN - MARGIN - 0.11) / FIG_IN - w, (MAP_BOTTOM + 0.11) / FIG_IN,
                        w, w * logo.height / logo.width], zorder=5)
    lax.imshow(logo, interpolation="lanczos")
    lax.set_axis_off()

    cax = fig.add_axes([0.08, 0.082, 0.84, 0.022])
    cax.imshow(np.linspace(0, 1, 512)[None], cmap=cmap, aspect="auto", extent=[0, len(LEVELS) - 1, 0, 1])
    cax.set_yticks([])
    cax.set_xticks(range(len(LEVELS)), [f"{v:,}" for v in LEVELS], fontproperties=POPPINS, fontsize=9)
    cax.tick_params(color="#8a887e", labelcolor="#2b2a26")
    for spine in cax.spines.values():
        spine.set_edgecolor("#8a887e")
        spine.set_linewidth(0.6)

    def text(x, y, s, size, color, **kw):
        fig.text(x, y, s, fontsize=size, color=color, fontproperties=POPPINS, **kw)

    text(0.03, 0.977, title, 24, "#2b2a26", va="top")
    text(0.03, 0.927, "Depth from the ground surface down to Precambrian basement rock, in feet", 13, "#5a584f", va="top")
    centered = dict(ha="center", va="center")
    text(0.5, 0.0435, "Depth below ground (feet)  •  uneven color steps  •  fault dashed where less certain",
         10.5, "#2b2a26", **centered)
    text(0.5, 0.02, "Data: USGS 3-layer geologic model (2024); crest depth: Kansas Geological Survey; "
         "fault traced from basement drop-off — Ingalls Weather", 8.5, "#8a887e", **centered)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=fig.get_facecolor())
    print(f"Saved {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Precambrian basement depth map of the Nemaha Ridge.")
    ap.add_argument("--title", default="The Nemaha Ridge: Buried Precambrian Bedrock")
    ap.add_argument("--out", type=Path, default=OUTPUT_DIR / "nemaha_ridge.png")
    args = ap.parse_args()
    build_map(args.title, args.out)
