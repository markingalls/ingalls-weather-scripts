"""
Renders a square (2160 x 2160 px) GOES-18 GeoColor satellite map of the
Hermiston, OR area from the files fetch_data.py wrote, with highways and
city labels styled like ../county-geology-map:

    python3 build_map.py                      ->  hermiston_geocolor.png
    python3 build_map.py --radius-km 50       # tighter zoom
    python3 build_map.py --out output/x.png

Imagery is satpy's GeoColor recipe (CIRA, Miller et al. 2020) at ABI's
finest resolution: the 0.5 km red band (C02) sharpens the 1 km blue and
synthetic green, all sun-zenith and Rayleigh corrected. The scene is
resampled straight from the satellite grid onto a Hermiston-centered
equal-area grid finer than the data (--pixel-m, default 200 m), so
nothing is resampled twice.

In daylight GeoColor *is* its true-color layer. At night it blends in
IR cloud layers over NASA Black Marble city lights; if satpy can't fetch
those static layers, the map falls back to true color with an IR night
blend and says so in the credit line.
"""
import argparse
import json
import os
import warnings
from datetime import datetime
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")  # satpy/dask/pyproj chatter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
import cartopy.crs as ccrs
import numpy as np
from pyorbital.astronomy import sun_zenith_angle
from pyresample import create_area_def
from satpy import Scene
from satpy.enhancements.enhancer import get_enhanced_image
from shapely.geometry import shape
from shapely.ops import unary_union

PACIFIC = ZoneInfo("America/Los_Angeles")
CENTER_LON, CENTER_LAT = -119.2895, 45.8404  # Hermiston (Census internal point)

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# ---------- shared styling (same as ../county-geology-map) ----------
MOTORWAY_COLOR = "#8FB8E0"
TRUNK_COLOR = "#F2B880"
SECONDARY_COLOR = "#D9B78A"
GLOW_EXTRA, GLOW_ALPHA = 1.4, 0.85
TEXT_COLOR = "#2b2a26"
PLANT_COLOR = "#D7261E"

# Natural gas plants south of Hermiston (EIA Power Plants layer, EIA-860,
# period 2025-02): name, lon, lat.
GAS_PLANTS = [
    ("Hermiston Power Partnership (629 MW)", -119.313323, 45.794046),
    ("Hermiston Generating Plant (464 MW)", -119.37, 45.8042),
]

ap = argparse.ArgumentParser(description=__doc__,
                             formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--radius-km", type=float, default=60,
                help="half-width of the square map, km (default 60; max 120)")
ap.add_argument("--pixel-m", type=float, default=200,
                help="output grid spacing, m (default 200; ABI's finest band is 500 m)")
ap.add_argument("--also-label", action="append", default=[], metavar="CITY",
                help='always try to label this incorporated city, e.g. --also-label "Echo"')
ap.add_argument("--out", default="hermiston_geocolor.png")
args = ap.parse_args()
R = min(args.radius_km, 120) * 1000

# ---------- satellite: GeoColor on a Hermiston-centered square ----------
scan = json.load(open("data/scan.json"))
t_scan = datetime.fromisoformat(scan["scan_start"])
area = create_area_def("hermiston", {"proj": "laea", "lat_0": CENTER_LAT, "lon_0": CENTER_LON,
                                     "ellps": "WGS84"},
                       area_extent=(-R, -R, R, R), resolution=args.pixel_m)
lons, lats = area.get_lonlats()
sza_max = float(np.nanmax(sun_zenith_angle(t_scan.replace(tzinfo=None), lons, lats)))


def render(composite):
    scn = Scene(reader="abi_l1b", filenames=scan["files"])
    scn.load([composite])
    # Crop the CONUS scan to the map (plus margin): much faster, and lets
    # the composite be built on ABI's own grid.
    lo, la = lons[np.isfinite(lons)], lats[np.isfinite(lats)]
    scn = scn.crop(ll_bbox=(lo.min() - 0.3, la.min() - 0.3, lo.max() + 0.3, la.max() + 0.3))
    # Build the composite on the finest native grid: the 0.5 km red band
    # (C02) sharpens the 1 km bands before anything is reprojected ...
    native = scn.resample(scn.finest_area(), resampler="native")
    # ... then bilinear, once, onto the fine Hermiston-centered grid.
    local = native.resample(area, resampler="bilinear", radius_of_influence=2500)
    img = get_enhanced_image(local[composite])
    rgb = np.asarray(img.finalize(fill_value=0)[0].values)  # bands, y, x  (uint8)
    return np.moveaxis(rgb[:3], 0, -1)


# GeoColor's day/night blend runs from 78 to 88 deg solar zenith; below 78
# everywhere it is exactly its true-color layer, so skip the night layers'
# static downloads.
night_note = ""
if sza_max < 78:
    rgb = render("true_color")
else:
    try:
        rgb = render("geo_color")
    except Exception as e:  # static Black Marble / land-mask download failed
        print(f"geo_color night layers unavailable ({e.__class__.__name__}); "
              "using true color + IR night blend")
        rgb = render("true_color_with_night_ir")
        night_note = " (night: IR blend)"

# ---------- figure: exactly square ----------
FIG_W, FIG_H, DPI = 10, 10, 216
fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=DPI)
fig.patch.set_facecolor("#f7f6f2")
LEFT, WIDTH = 0.06, 0.88
MAP_TOP = 0.925

# ---------- legend first (bottom), so the map takes what's left ----------
road_handles = [
    Line2D([0], [0], color=MOTORWAY_COLOR, linewidth=2.2, label="Freeway",
           path_effects=[pe.Stroke(linewidth=2.2 + GLOW_EXTRA + 0.8, foreground="#5a584f"), pe.Normal()]),
    Line2D([0], [0], color=TRUNK_COLOR, linewidth=2.2, label="Major highway",
           path_effects=[pe.Stroke(linewidth=2.2 + GLOW_EXTRA + 0.8, foreground="#5a584f"), pe.Normal()]),
    Line2D([0], [0], color=SECONDARY_COLOR, linewidth=1.2, label="State highway",
           path_effects=[pe.Stroke(linewidth=1.2 + GLOW_EXTRA + 0.8, foreground="#5a584f"), pe.Normal()]),
]
road_handles.append(Line2D([0], [0], linestyle="none", marker="o", markersize=10,
                           color=PLANT_COLOR, markeredgecolor="white", markeredgewidth=1.8,
                           label="Natural gas plant",
                           path_effects=[pe.Stroke(linewidth=2.6, foreground="#1a1a1a"), pe.Normal()]))
prop = f_reg.copy()
prop.set_size(9.5)
leg = fig.legend(handles=road_handles, loc="lower center", ncol=4,
                 bbox_to_anchor=(0.5, 0.042), bbox_transform=fig.transFigure,
                 frameon=False, prop=prop, handlelength=2.4, columnspacing=2.2, borderaxespad=0)
fig.canvas.draw()
inv = fig.transFigure.inverted()
legend_top = inv.transform(leg.get_window_extent())[1][1]

# The map is square in ground terms, so it's as wide as it can be tall.
map_bottom = legend_top + 0.02
side = min(WIDTH, MAP_TOP - map_bottom)  # figure is square, so fractions compare directly
map_left = 0.5 - side / 2
proj = ccrs.LambertAzimuthalEqualArea(central_longitude=CENTER_LON, central_latitude=CENTER_LAT)
pc = ccrs.PlateCarree()
ax = fig.add_axes([map_left, MAP_TOP - side, side, side], projection=proj)
# Frame sits 1.5% inside the imagery so resampling's empty edge pixels never show.
VIEW = 0.985 * R
ax.set_extent([-VIEW, VIEW, -VIEW, VIEW], crs=proj)
ax.imshow(rgb, origin="upper", extent=(-R, R, -R, R), transform=proj,
          interpolation="lanczos", zorder=1)

# ---------- county + state lines (as on the geologic maps; light on imagery) ----------
counties = json.load(open("data/counties.geojson"))["features"]
ax.add_geometries([shape(f["geometry"]).boundary for f in counties], crs=pc,
                  facecolor="none", edgecolor="#e8e6df", linewidth=0.6, alpha=0.55, zorder=3)
by_state = {}
for f in counties:
    by_state.setdefault(f["properties"]["state"], []).append(shape(f["geometry"]).buffer(0))
state_shapes = [unary_union(g) for g in by_state.values()]
state_line = state_shapes[0].boundary.intersection(state_shapes[1].buffer(0.002))
ax.add_geometries([state_line], crs=pc, facecolor="none", edgecolor="#f2f0ea",
                  linewidth=1.1, alpha=0.75, linestyle=(0, (5, 2.5)), zorder=3.05)

# ---------- highways: thin white glow, colors/weights from the geologic maps ----------
roads = json.load(open("data/roads.geojson"))["features"]
geoms = {"freeway": [], "major": [], "state": []}
for f in roads:
    geoms[f["properties"]["class"]].append(shape(f["geometry"]))
for cls, color, lw, z in [("state", SECONDARY_COLOR, 0.9, 4.0), ("major", TRUNK_COLOR, 1.3, 4.2),
                          ("freeway", MOTORWAY_COLOR, 1.5, 4.4)]:
    ax.add_geometries(geoms[cls], crs=pc, facecolor="none", edgecolor="white",
                      linewidth=lw + GLOW_EXTRA, alpha=GLOW_ALPHA, zorder=z - 0.05)
    ax.add_geometries(geoms[cls], crs=pc, facecolor="none", edgecolor=color, linewidth=lw, zorder=z)

# ---------- city labels (same placement rules as the geologic maps) ----------
# Hermiston first, then incorporated places biggest (land area) first.
# Each label tries right/left/above/below its dot and is dropped if it would
# overlap another label or dot, the logo corner, or the frame.
MAX_LABELS = 18
places = json.load(open("data/places.geojson"))["features"]
also = {n.lower() for n in args.also_label} | {"hermiston"}


def xy(f):
    lon, lat = f["geometry"]["coordinates"]
    return proj.transform_point(lon, lat, pc)


in_view = [f for f in places if all(abs(v) < VIEW * 0.97 for v in xy(f))]
in_view.sort(key=lambda f: (f["properties"]["name"].lower() not in also,
                            -f["properties"]["aland_km2"]))

fig.canvas.draw()
renderer = fig.canvas.get_renderer()
ax_box = ax.get_window_extent(renderer)
_zw = 0.16 * ax_box.width
taken = [(ax_box.x1 - _zw, ax_box.y0, ax_box.x1, ax_box.y0 + _zw)]  # logo, bottom-right
dx, dy = 0.024 * R, 0.044 * R


def overlaps(b1, b2, pad=3):
    return not (b1[2] + pad < b2[0] or b2[2] + pad < b1[0] or b1[3] + pad < b2[1] or b2[3] + pad < b1[1])


# Gas plants go down first, so city labels steer around them. Big red
# dots with a white ring and a dark outline read on bright cloud and dark
# ground alike. The label goes on the west side, upwind of today's plumes,
# so it never covers them.
PLANT_MS = 15 if R > 40_000 else 19
plant_xy = []
for _, plon, plat in GAS_PLANTS:
    px, py = proj.transform_point(plon, plat, pc)
    plant_xy.append((px, py))
    ax.plot(px, py, marker="o", markersize=PLANT_MS + 3.5, color="#1a1a1a", zorder=8.4)
    ax.plot(px, py, marker="o", markersize=PLANT_MS, color=PLANT_COLOR, markeredgecolor="white",
            markeredgewidth=2.2, zorder=8.5)
    pxy = ax.transData.transform((px, py))
    h = PLANT_MS * DPI / 72 / 2 + 3
    taken.append((pxy[0] - h, pxy[1] - h, pxy[0] + h, pxy[1] + h))
wx, wy = min(plant_xy)  # westernmost plant
lbl = ax.text(wx - 0.035 * R, wy, "Gas plants", ha="right", va="center", fontproperties=f_bold,
              fontsize=13, color=PLANT_COLOR, zorder=9,
              path_effects=[pe.withStroke(linewidth=3.2, foreground="white", alpha=0.95)])
bb = lbl.get_window_extent(renderer)
taken.append((bb.x0, bb.y0, bb.x1, bb.y1))

placed = 0
for f in in_view:
    if placed >= MAX_LABELS:
        break
    x, y = xy(f)
    big = f["properties"]["name"].lower() == "hermiston"
    dot_xy = ax.transData.transform((x, y))
    dot = (dot_xy[0] - 4, dot_xy[1] - 4, dot_xy[0] + 4, dot_xy[1] + 4)
    if any(overlaps(dot, t, 0) for t in taken):
        continue
    for ddx, ddy, ha, va in [(dx, 0, "left", "center"), (-dx, 0, "right", "center"),
                             (0, dy, "center", "bottom"), (0, -dy, "center", "top")]:
        txt = ax.text(x + ddx, y + ddy, f["properties"]["name"], ha=ha, va=va,
                      fontproperties=f_bold if big else f_med, fontsize=13 if big else 11,
                      color="black", zorder=9)
        bb = txt.get_window_extent(renderer)
        box = (bb.x0, bb.y0, bb.x1, bb.y1)
        inside_frame = (box[0] > ax_box.x0 + 4 and box[2] < ax_box.x1 - 4 and
                        box[1] > ax_box.y0 + 4 and box[3] < ax_box.y1 - 4)
        if inside_frame and not any(overlaps(box, t) for t in taken) and not overlaps(box, dot):
            txt.set_path_effects([pe.withStroke(linewidth=2.6, foreground="white", alpha=0.85)])
            ax.plot(x, y, marker="o", markersize=5.5 if big else 4.5, color="black",
                    markeredgecolor="white", markeredgewidth=0.8, zorder=8)
            taken += [box, dot]
            placed += 1
            break
        txt.remove()

# ---------- frame ----------
ax.spines["geo"].set_edgecolor("black")
ax.spines["geo"].set_linewidth(1.6)
ax.spines["geo"].set_zorder(100)
fig.canvas.draw()
map_pos = ax.get_position()

# ---------- logo ----------
LOGO_PATH = "../assets/ingalls_weather_logo.png"
if os.path.exists(LOGO_PATH):
    logo_img = plt.imread(LOGO_PATH)
    img_h, img_w = logo_img.shape[:2]
    inset_x, inset_y = 22 / (FIG_W * DPI), 22 / (FIG_H * DPI)
    logo_w = 0.10 * (map_pos.x1 - map_pos.x0)
    logo_h = logo_w * FIG_W * (img_h / img_w) / FIG_H
    logo_ax = fig.add_axes([map_pos.x1 - inset_x - logo_w, map_pos.y0 + inset_y, logo_w, logo_h],
                           zorder=20)
    logo_ax.imshow(logo_img)
    logo_ax.axis("off")

# ---------- title + valid time ----------
local = t_scan.astimezone(PACIFIC)
fig.text(map_pos.x0, map_pos.y1 + 0.016, "Hermiston Area GeoColor Satellite",
         fontproperties=f_bold, fontsize=22, color=TEXT_COLOR)
fig.text(map_pos.x1, map_pos.y1 + 0.017,
         f"{local:%a %b} {local.day}, {local:%-I:%M %p %Z}",
         fontproperties=f_med, fontsize=12, color="#5a584f", ha="right")

# ---------- attribution ----------
fig.text(0.5, 0.012,
         f"NOAA GOES-18 ABI, 0.5 km GeoColor{night_note} via Satpy / US Census / "
         "OpenStreetMap / EIA — Ingalls Weather",
         fontproperties=f_reg, fontsize=8.5, color="#5a584f", ha="center")

os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
plt.savefig(args.out, facecolor=fig.get_facecolor(), dpi=DPI)
print(f"saved {args.out}  (scan {t_scan:%Y-%m-%d %H:%M} UTC, max SZA {sza_max:.0f} deg)")
