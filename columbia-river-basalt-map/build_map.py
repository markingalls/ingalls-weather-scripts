"""
Columbia River Basalt Depth Map
Ingalls Weather

Square map of the Columbia Basin showing how far down the Columbia River
Basalt goes: depth from the ground surface to the bottom of the lowest lava
flow, from the USGS Columbia Plateau geologic model (500 ft grid).

    python build_map.py                    # downloads the data once into data/
    python build_map.py --out my_map.png

Lettering comes from ../maps/curved_labels.py. No API keys.
"""

import argparse
import io
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.patches import Rectangle
import cartopy.crs as ccrs
import geopandas as gpd
import numpy as np
import rasterio
import requests
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject
from rasterio.warp import transform as warp_points
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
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

NATURAL_EARTH = "https://naciscdn.org/naturalearth/10m/physical/ne_10m_"
DOWNLOADS = {
    # Burns and others (2011), USGS SIR 2010-5246
    "geomodel.zip": "https://water.usgs.gov/GIS/dsdl/ColumbiaRiverPlateauGeomodel.zip",
    "rivers_lake_centerlines.zip": NATURAL_EARTH + "rivers_lake_centerlines.zip",
    "rivers_north_america.zip": NATURAL_EARTH + "rivers_north_america.zip",
}
TERRAIN_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
TERRAIN_ZOOM = 9
RIVERS = {"Columbia", "Snake", "Yakima", "Clearwater", "Deschutes", "John Day", "Grande Ronde", "Palouse", "Salmon"}

# Layer thickness grids (ft), top to bottom.
OVERBURDEN = "obthk_f"
BASALT = ["smthk_f", "wnthk_f", "grthk_f"]  # Saddle Mountains, Wanapum, Grande Ronde (interbeds included)

# ---------------------------------------------------------------------------
# Layout (inches on a 10 x 10 page) and map domain
# ---------------------------------------------------------------------------
FIG_IN, FIG_DPI = 10, 200
MARGIN, MAP_BOTTOM, MAP_TOP = 0.3, 1.22, 8.92
MAP_W, MAP_H = FIG_IN - 2 * MARGIN, MAP_TOP - MAP_BOTTOM
CENTER_LON, CENTER_LAT, LAT_SPAN = -118.95, 46.35, 3.75
GRID_W, GRID_E, GRID_S, GRID_N, GRID_SIZE = -122.6, -115.3, 44.3, 48.4, 2200

LEVELS = [0, 500, 1000, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 12000, 14000, 16000, 18000]
COLORS = ["#7a1f12", "#a93519", "#cf5524", "#e67e32", "#f2a64b", "#f8ca72", "#f6e4a3", "#dce8b8", "#b0d6b4",
          "#7fc0b4", "#52a3b3", "#3681a8", "#2b5f97", "#28427d", "#1f2a5c", "#130f36"]
CONTOURS = [2000, 4000, 6000, 8000, 10000, 12000, 14000, 16000]
LAND, WATER = "#d9d6cd", "#1d4e79"

# Basalt beyond the USGS model (west to Portland, south to SE Oregon): the
# published extent plus mapped outcrops, with no thickness data. See README.
EXTENT_FILE = THIS_DIR / "basalt_extent.geojson"
UNMODELED, HATCH = "#c99b72", "#6b4325"
MODEL_AREA = "pmtop_f"  # valid everywhere the model looked for basalt
BRIDGE_KM = 14  # the model area runs ~10 km past its basalt; fill that gap

CALLOUT_CENTER = (-120.96, 44.75)

# (text, size, path, curved_text options). Placed by hand: approximate
# positions, not mapped boundaries.
# Yakima, southeast to the Horse Heaven Hills, then east to Milton-Freewater
FOLD_BELT = [(-120.56, 46.60), (-120.12, 46.33), (-119.6, 46.18), (-119.0, 46.10), (-118.36, 46.03)]
PASCO = [(-119.21, 46.68), (-118.861, 46.68), (-118.51, 46.68)]  # centered on Connell
TO_PORTLAND = [(-122.2, 45.47), (-121.78, 45.48), (-121.3, 45.48)]
TO_SE_OREGON = [(-117.32, 44.87), (-116.85, 44.87), (-116.37, 44.85)]
NOTE = dict(tracking=0.02, font="italic", strong=True)
LABELS = [
    ("YAKIMA FOLD BELT", 15, FOLD_BELT, dict(tracking=0.28, light=True)),
    ("PALOUSE SLOPE", 16, [(-118.85, 47.5), (-118.2, 47.28), (-117.65, 46.98), (-117.2, 46.55)], dict(tracking=0.2)),
    ("BLUE MOUNTAINS", 17, [(-119.15, 44.95), (-118.6, 45.27), (-118.1, 45.65), (-117.68, 46.17)], dict(tracking=0.18, strong=True)),
    ("PASCO", 11.5, PASCO, dict(tracking=0.14, light=True)),
    ("BASIN", 11.5, PASCO, dict(tracking=0.14, light=True, offset=-1.35)),
    ("QUINCY BASIN", 11.5, [(-120.05, 47.2), (-119.45, 47.23), (-118.8, 47.2)], dict(tracking=0.16)),
    ("UMATILLA BASIN", 12, [(-119.84, 45.63), (-119.17, 45.67), (-118.47, 45.75)], dict(tracking=0.16)),
    ("Basalt", 12.5, TO_PORTLAND, NOTE),
    ("continues", 12.5, TO_PORTLAND, NOTE | dict(offset=-1.25)),
    ("to Portland", 12.5, TO_PORTLAND, NOTE | dict(offset=-2.5)),
    ("Basalt", 12.5, TO_SE_OREGON, NOTE),
    ("continues", 12.5, TO_SE_OREGON, NOTE | dict(offset=-1.25)),
    ("to SE Oregon", 12.5, TO_SE_OREGON, NOTE | dict(offset=-2.5)),
    ("CASCADE RANGE", 17, [(-121.75, 45.55), (-121.62, 46.2), (-121.4, 46.95), (-121.05, 47.65)], dict(tracking=0.32, strong=True)),
    ("Columbia River", 10.5, [(-122.18, 45.65), (-121.85, 45.77), (-121.36, 45.77)],
     dict(tracking=0.05, font="italic", color=WATER)),
    ("Snake River", 10.5, [(-118.51, 46.47), (-118.09, 46.49), (-117.6, 46.61)],
     dict(tracking=0.05, font="italic", color=WATER)),
]


def download(name):
    r = requests.get(DOWNLOADS[name], timeout=300)
    r.raise_for_status()
    (DATA_DIR / name).write_bytes(r.content)


def fetch_data():
    DATA_DIR.mkdir(exist_ok=True)
    missing = [n for n in DOWNLOADS if not (DATA_DIR / n).exists()]
    if missing:
        print(f"Downloading {', '.join(missing)}...")
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(download, missing))


def load_depth():
    """Depth (ft) to the bottom of the basalt on a regular lat/lon grid (NaN
    where there is no basalt), the deepest (value, lon, lat), and a mask of
    basalt that lies beyond the model."""
    layers = {}
    for n in [OVERBURDEN, MODEL_AREA] + BASALT:
        with rasterio.open(f"zip://{DATA_DIR / 'geomodel.zip'}!ColumbiaRiverPlateauGeomodel/{n}/hdr.adf") as src:
            a = src.read(1)
            layers[n] = (a != src.nodata if n == MODEL_AREA else np.where(a == src.nodata, 0, a)).astype(np.float32)
            transform, crs = src.transform, src.crs
    basalt = sum(layers[n] for n in BASALT)
    depth = np.where(basalt > 0, basalt + layers[OVERBURDEN], np.nan).astype(np.float32)
    row, col = np.unravel_index(np.nanargmax(depth), depth.shape)
    (lon,), (lat,) = warp_points(crs, "EPSG:4326", *([v] for v in rasterio.transform.xy(transform, row, col)))
    grid = from_bounds(GRID_W, GRID_S, GRID_E, GRID_N, GRID_SIZE, GRID_SIZE)

    def regrid(a, fill, method):
        out = np.full((GRID_SIZE, GRID_SIZE), fill, dtype=np.float32)
        reproject(a, out, src_transform=transform, src_crs=crs, dst_transform=grid, dst_crs="EPSG:4326",
                  resampling=method, src_nodata=np.nan, dst_nodata=fill)
        return out[::-1]

    out = regrid(depth, np.nan, Resampling.bilinear)
    modeled = regrid(layers[MODEL_AREA], 0, Resampling.nearest) > 0.5
    with open(EXTENT_FILE) as f:
        geoms = [shape(x["geometry"]) for x in json.load(f)["features"]]
    extent = rasterize(geoms, (GRID_SIZE, GRID_SIZE), transform=grid)[::-1] > 0
    beyond = extent & ~modeled
    cell_km = (np.array([GRID_N - GRID_S, (GRID_E - GRID_W) * math.cos(math.radians(CENTER_LAT))])
               * 111.32 / GRID_SIZE)
    near = distance_transform_edt(~beyond, sampling=cell_km) < BRIDGE_KM
    return out, (float(depth[row, col]), lon, lat), extent & near & np.isnan(out)


def tile_xy(lon, lat):
    n = 2 ** TERRAIN_ZOOM
    return (lon + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n


def load_terrain(lon, lat):
    """Elevation (m) on the display grid, from AWS Terrain Tiles (cached)."""
    cache, key = DATA_DIR / "terrain.npz", np.array([GRID_W, GRID_E, GRID_S, GRID_N, GRID_SIZE, TERRAIN_ZOOM])
    if cache.exists():
        z = np.load(cache)
        if np.array_equal(z["key"], key):
            return z["dem"]
    print("Downloading terrain...")
    (x0, y0), (x1, y1) = tile_xy(lon[0], lat[-1]), tile_xy(lon[-1], lat[0])
    tx, ty = range(int(x0), int(x1) + 1), range(int(y0), int(y1) + 1)
    mosaic = np.zeros((len(ty) * 256, len(tx) * 256), dtype=np.float32)

    def tile(ij):
        i, j = ij
        r = requests.get(TERRAIN_URL.format(z=TERRAIN_ZOOM, x=tx[i], y=ty[j]), timeout=60)
        r.raise_for_status()
        a = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB")).astype(np.float32)
        mosaic[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(tile, [(i, j) for j in range(len(ty)) for i in range(len(tx))]))
    px, py = tile_xy(*np.meshgrid(lon, lat))
    dem = map_coordinates(mosaic, [(py - ty[0]) * 256 - 0.5, (px - tx[0]) * 256 - 0.5], order=1, mode="nearest")
    np.savez_compressed(cache, dem=dem.astype(np.float32), key=key)
    return dem


def shaded_colors(depth, unmodeled, dem, cmap):
    rgb = cmap(np.interp(depth, LEVELS, np.linspace(0, 1, len(LEVELS))))[..., :3]
    rgb[np.isnan(depth)] = to_rgb(LAND)
    rgb[unmodeled] = to_rgb(UNMODELED)
    dy = (GRID_N - GRID_S) / GRID_SIZE * 111_320
    dx = (GRID_E - GRID_W) / GRID_SIZE * 111_320 * math.cos(math.radians(CENTER_LAT))
    gy, gx = np.gradient(gaussian_filter(dem, 1), dy, dx)
    slope, aspect = np.arctan(np.hypot(gx, gy) * 3), np.arctan2(-gx, -gy)
    az, alt = math.radians(315), math.radians(45)
    shade = (np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)) / math.sin(alt)
    return np.clip(rgb * np.clip(0.45 + 0.55 * shade, 0.5, 1.2)[..., None], 0, 1)


def load_rivers():
    keep = []
    for name in ("rivers_lake_centerlines.zip", "rivers_north_america.zip"):
        d = gpd.read_file(f"zip://{DATA_DIR / name}").cx[GRID_W:GRID_E, GRID_S:GRID_N]
        keep += [(n, g) for n, g in zip(d["name"], d.geometry) if n in RIVERS]
    return keep


def build_map(title, out):
    fetch_data()
    lon, lat = np.linspace(GRID_W, GRID_E, GRID_SIZE), np.linspace(GRID_S, GRID_N, GRID_SIZE)
    depth, (deepest, deep_lon, deep_lat), unmodeled = load_depth()
    print(f"Deepest: {deepest:,.0f} ft at {deep_lat:.2f}, {deep_lon:.2f}")
    cmap = LinearSegmentedColormap.from_list("basalt_depth", COLORS, N=512)
    pc = ccrs.PlateCarree()
    plt.rcParams.update({"hatch.color": HATCH, "hatch.linewidth": 0.5})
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
    ax.imshow(shaded_colors(depth, unmodeled, load_terrain(lon, lat), cmap), transform=pc, origin="lower",
              interpolation="bilinear", extent=[GRID_W, GRID_E, GRID_S, GRID_N], regrid_shape=2000, zorder=1)
    set_limits()
    ax.contourf(lon[::3], lat[::3], unmodeled[::3, ::3].astype(float), levels=[0.5, 1.5], colors="none",
                hatches=["////"], transform=pc, zorder=1.4)
    # Smooth the contours without letting the no-basalt area pull them down.
    ok = np.isfinite(depth)
    weight = gaussian_filter(ok.astype(float), 8)
    smooth = np.where(ok, gaussian_filter(np.where(ok, depth, 0).astype(float), 8) / np.maximum(weight, 1e-6), np.nan)
    ax.contour(lon[::3], lat[::3], smooth[::3, ::3], levels=CONTOURS, transform=pc,
               colors=[(0.1, 0.08, 0.06, 0.5)], linewidths=0.6, zorder=1.5)
    for name, geom in load_rivers():
        major = name in ("Columbia", "Snake")
        for color, width in (("#eaf4fb", 2.8 if major else 1.7), (WATER, 1.7 if major else 0.8)):
            ax.add_geometries([geom], crs=pc, facecolor="none", edgecolor=color, linewidth=width, zorder=1.8)
    with open(ADMIN1_LINES_FILE) as f:
        ax.add_geometries([shape(x["geometry"]) for x in json.load(f)["features"]], crs=pc,
                          facecolor="none", edgecolor="#2e2318", linewidth=1.3, zorder=2)
    set_limits()

    for text, size, path, options in LABELS:
        curved_text(ax, text, path, size, **options)
    callout(ax, "Deepest point", f"about {round(deepest, -3):,.0f} ft, over {int(deepest / 5280)} miles",
            (deep_lon, deep_lat), CALLOUT_CENTER)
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
    text(0.03, 0.927, "Depth from the ground surface to the bottom of the lava flows, in feet", 13, "#5a584f", va="top")
    centered = dict(ha="center", va="center")
    # Key: one line of text with swatches for the hatched and gray areas.
    for x, color, hatch, label in ((0.08, None, None, "Depth below ground (feet)"),
                                   (0.315, UNMODELED, "//////", "Basalt present, thickness not modeled"),
                                   (0.692, LAND, None, "No Columbia River Basalt")):
        if color:
            fig.add_artist(Rectangle((x, 0.0365), 0.026, 0.014, facecolor=color, edgecolor=HATCH if hatch else "#8a887e",
                                     hatch=hatch, linewidth=0.6))
            x += 0.033
        text(x, 0.0435, label, 10.5, "#2b2a26", va="center")
    text(0.5, 0.02, "Data: USGS geologic model (Burns and others, 2011), depths are modeled estimates; wider extent: "
         "Morriss and others (2020), Macrostrat — Ingalls Weather", 8, "#8a887e", **centered)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=fig.get_facecolor())
    print(f"Saved {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Depth to the bottom of the Columbia River Basalt.")
    ap.add_argument("--title", default="How Deep Is the Columbia River Basalt?")
    ap.add_argument("--out", type=Path, default=OUTPUT_DIR / "columbia_river_basalt.png")
    args = ap.parse_args()
    build_map(args.title, args.out)
