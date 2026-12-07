"""
Companion to hawaii-full-map/'s Honolulu-to-Kure line: the same distance
(the WGS84 geodesic from downtown Honolulu to Kure Atoll, ~1,371 mi),
laid out from Seattle along the great circle toward Denver -- which it
overshoots, ending in the Oklahoma Panhandle. Same full-bleed look as the
Hawaii maps (pastel-blue ocean, legend bottom-left, logo bottom-right, no
title or frame).

    python3 build_map.py          # writes output/seattle_distance_map.png
"""
import json
import math
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
import cartopy.crs as ccrs
import shapely
from shapely.geometry import shape, box
from pyproj import Geod

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# ---------- colors (same palette as the Hawaii maps) ----------
WATER_COLOR = "#D2E8F3"
LAND_COLOR = "#e3e1da"
COUNTRY_EDGE = "#9a978c"
STATE_EDGE = "#b9b6ac"
LINE_COLOR = "#2b2a26"
END_COLOR = "#D7301F"
CONTEXT_CITY_COLOR = "#5a584f"

# ---------- the line ----------
GEOD = Geod(ellps="WGS84")
HONOLULU = (-157.8614, 21.3089)   # downtown Honolulu
KURE = (-178.3100, 28.3900)       # Kure Atoll
SEATTLE = (-122.3321, 47.6062)
DENVER = (-104.9903, 39.7392)
_, _, DIST_M = GEOD.inv(*HONOLULU, *KURE)
AZ_TO_DENVER, _, SEA_DEN_M = GEOD.inv(*SEATTLE, *DENVER)
END_LON, END_LAT, _ = GEOD.fwd(*SEATTLE, AZ_TO_DENVER, DIST_M)
dist_mi, dist_km = DIST_M / 1609.344, DIST_M / 1000

# ---------- extent / projection ----------
CENTER_LON, CENTER_LAT = -111.5, 42.0
EXTENT = [-127.5, -92.5, 32.0, 50.6]

proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON,
                                 central_latitude=CENTER_LAT,
                                 satellite_height=4_000_000)
pc = ccrs.PlateCarree()

# Full-bleed: no title/margin, the map fills the whole image. Cartopy
# shrinks the axes to keep the projection's aspect ratio, so measure where
# it landed and resize the figure to exactly that box.
FIG_W = 12
fig = plt.figure(figsize=(FIG_W, FIG_W), dpi=200)
ax = fig.add_axes([0, 0, 1, 1], projection=proj)
ax.set_facecolor(WATER_COLOR)
ax.set_extent(EXTENT, crs=pc)
fig.canvas.draw()
_pos = ax.get_position()
fig.set_size_inches(FIG_W, FIG_W * _pos.height / _pos.width)
ax.set_position([0, 0, 1, 1])
fig.patch.set_facecolor(WATER_COLOR)
ax.spines["geo"].set_visible(False)

MAPS_DIR = "../maps"


CLIP_BOX = box(EXTENT[0] - 12, EXTENT[2] - 6, EXTENT[1] + 12, EXTENT[3] + 8)


def load(name):
    return json.load(open(f"{MAPS_DIR}/{name}"))["features"]


def prep(geom):
    """Clip to the map's neighbourhood and densify (0.1 deg max segment).
    Long, near-straight runs like the 49th-parallel border are stored with
    very few vertices and otherwise draw as straight chords once
    reprojected into the curved NearsidePerspective view -- the same fix
    tpw-wm6-ensemble-map/ applies."""
    g = geom.intersection(CLIP_BOX)
    return shapely.segmentize(g, 0.1) if not g.is_empty else g


# ---------- land (US / Canada / Mexico) ----------
countries = [prep(shape(f["geometry"])) for f in load("countries_slim.json")]
ax.add_geometries(countries, crs=pc, facecolor=LAND_COLOR, edgecolor="none", zorder=1)

# ---------- state lines + lakes ----------
# Same layering as columbia-basin-alerts-map/: state outlines from the
# TIGER-derived admin1 line set, lakes from states_lakes_slim.json.
states = [prep(shape(f["geometry"])) for f in load("admin1_boundary_lines.json")]
ax.add_geometries(states, crs=pc, facecolor="none", edgecolor=STATE_EDGE,
                   linewidth=0.8, zorder=3)
lakes = [prep(shape(f["geometry"])) for f in load("states_lakes_slim.json")
         if "Lake" in f["properties"].get("featurecla", "")]
ax.add_geometries(lakes, crs=pc, facecolor=WATER_COLOR, edgecolor=STATE_EDGE,
                   linewidth=0.6, zorder=3)
ax.add_geometries(countries, crs=pc, facecolor="none", edgecolor=COUNTRY_EDGE,
                   linewidth=1.0, zorder=4)

# ---------- the line: Seattle -> (through Denver) -> end point ----------
ax.plot([SEATTLE[0], END_LON], [SEATTLE[1], END_LAT], transform=ccrs.Geodetic(),
        color=LINE_COLOR, linewidth=2.0, linestyle=(0, (6, 3)), zorder=6)

# Distance label partway along the line, rotated to its local direction
# and nudged off it to the north-east side.
LABEL_FRAC = 0.33
_lon, _lat, _ = GEOD.fwd(*SEATTLE, AZ_TO_DENVER, DIST_M * LABEL_FRAC)
_az = GEOD.inv(_lon, _lat, END_LON, END_LAT)[0]
_a = proj.transform_point(*GEOD.fwd(_lon, _lat, _az, -50_000)[:2], pc)
_b = proj.transform_point(*GEOD.fwd(_lon, _lat, _az, 50_000)[:2], pc)
_rot = math.degrees(math.atan2(_b[1] - _a[1], _b[0] - _a[0]))
_mx, _my = proj.transform_point(_lon, _lat, pc)
_off = -40_000
_nx, _ny = math.sin(math.radians(_rot)), -math.cos(math.radians(_rot))
t = ax.text(_mx + _nx * _off, _my + _ny * _off,
            f"{dist_mi:,.0f} mi  ·  {dist_km:,.0f} km",
            transform=ax.transData, ha="center", va="center", rotation=_rot,
            rotation_mode="anchor", fontproperties=f_med, fontsize=12,
            color=LINE_COLOR, zorder=9)
t.set_path_effects([pe.withStroke(linewidth=2.4, foreground=LAND_COLOR)])

# ---------- context cities (small, grey) ----------
CONTEXT = [
    ("Portland", -122.6765, 45.5231, "left"),
    ("Spokane", -117.4260, 47.6588, "right"),
    ("Boise", -116.2023, 43.6150, "left"),
    ("Salt Lake City", -111.8910, 40.7608, "left"),
    ("Cheyenne", -104.8202, 41.1400, "right"),
    ("Amarillo", -101.8313, 35.2220, "left"),
    ("Wichita", -97.3301, 37.6872, "right"),
    ("Oklahoma City", -97.5164, 35.4676, "right"),
]
for name, lon, lat, side in CONTEXT:
    ax.plot(lon, lat, marker="o", markersize=3.5, color=CONTEXT_CITY_COLOR,
            transform=pc, zorder=7)
    dx = 0.18 if side == "right" else -0.18
    t = ax.text(lon + dx, lat, name, transform=pc, ha="left" if side == "right" else "right",
                va="center", fontproperties=f_reg, fontsize=10,
                color=CONTEXT_CITY_COLOR, zorder=8)
    t.set_path_effects([pe.withStroke(linewidth=1.8, foreground="white", alpha=0.6)])

# ---------- Seattle, Denver, and the end point ----------
for name, (lon, lat), side in [("Seattle", SEATTLE, "left"), ("Denver", DENVER, "left")]:
    ax.plot(lon, lat, marker="o", markersize=6, color="black", markeredgecolor="white",
            markeredgewidth=0.8, transform=pc, zorder=8)
    t = ax.text(lon - 0.22, lat, name, transform=pc, ha="right", va="center",
                fontproperties=f_med, fontsize=13, color="black", zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=2.2, foreground="white", alpha=0.7)])

ax.plot(END_LON, END_LAT, marker="X", markersize=11, color=END_COLOR,
        markeredgecolor="white", markeredgewidth=0.9, transform=pc, zorder=8)
t = ax.text(END_LON + 0.35, END_LAT + 0.05,
            "Oklahoma Panhandle\n(Beaver County)", transform=pc, ha="left", va="center",
            multialignment="left", fontproperties=f_med, fontsize=11,
            color="black", linespacing=1.1, zorder=9)
t.set_path_effects([pe.withStroke(linewidth=2.2, foreground="white", alpha=0.7)])

fig.canvas.draw()
map_pos = ax.get_position()

# ---------- logo (bottom-right, ~8% of map width, ~22px inset) ----------
LOGO_PATH = "../assets/ingalls_weather_logo.png"
if os.path.exists(LOGO_PATH):
    logo_img = plt.imread(LOGO_PATH)
    img_h, img_w = logo_img.shape[0], logo_img.shape[1]
    fig_w_in, fig_h_in = fig.get_size_inches()
    dpi = fig.get_dpi()
    inset_px = 22
    inset_x = inset_px / (fig_w_in * dpi)
    inset_y = inset_px / (fig_h_in * dpi)
    logo_width_fig = 0.08 * (map_pos.x1 - map_pos.x0)
    logo_height_fig = logo_width_fig * fig_w_in * (img_h / img_w) / fig_h_in
    logo_ax = fig.add_axes([map_pos.x1 - inset_x - logo_width_fig,
                            map_pos.y0 + inset_y, logo_width_fig, logo_height_fig],
                           zorder=20)
    logo_ax.imshow(logo_img)
    logo_ax.axis("off")
else:
    print(f"NOTE: no logo found at {LOGO_PATH} -- skipping logo placement.")

# ---------- legend ----------
legend_handles = [
    Line2D([], [], color=LINE_COLOR, linewidth=2.0, linestyle=(0, (6, 3)),
           label="Seattle toward Denver,\nsame distance as Honolulu to Kure"),
    Line2D([], [], marker="X", linestyle="none", markersize=10, color=END_COLOR,
           markeredgecolor="white", label="End point"),
]
leg = fig.legend(handles=legend_handles, loc="lower left",
                 bbox_to_anchor=(map_pos.x0 + 0.012, map_pos.y0 + 0.012),
                 bbox_transform=fig.transFigure,
                 frameon=True, facecolor="white", edgecolor="#d8d5cc",
                 framealpha=1.0, prop=f_reg, fontsize=10, borderpad=0.8,
                 handlelength=3.0)
leg.get_frame().set_linewidth(0.8)

os.makedirs("output", exist_ok=True)
plt.savefig("output/seattle_distance_map.png", facecolor=fig.get_facecolor())
print(f"Seattle->Denver {SEA_DEN_M/1609.344:,.0f} mi; line {dist_mi:,.0f} mi; "
      f"ends {END_LAT:.3f}N {abs(END_LON):.3f}W")
print("saved output/seattle_distance_map.png")
