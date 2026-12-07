"""
Styled reference basemap of the entire Hawaiian chain -- Kure Atoll to the
Big Island -- with each tiny Northwestern Hawaiian Island circled so it
reads at this scale. Same full-bleed look as hawaii-map/, oahu-map/, and
honolulu-map/ (pastel-blue ocean, legend bottom-left, logo bottom-right,
no title or frame). No weather data.

    python3 build_map.py          # writes output/hawaii_full_map.png
"""
import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Circle
import cartopy.crs as ccrs
from shapely.geometry import shape
from pyproj import Geod

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so the standard
# typographic stand-in -- a left single quote (U+2018) -- is used instead.
OK = "‘"

# ---------- colors (same palette as the other Hawaii maps) ----------
WATER_COLOR = "#D2E8F3"
WATER_LABEL_COLOR = "#6f98b0"
LAND_COLOR = "#e3e1da"
COAST_COLOR = "#9a978c"
CIRCLE_COLOR = "#4f6f82"        # Midway (not in the county or state)
COUNTY_CIRCLE_COLOR = "#D7301F" # Honolulu County
ISLAND_LABEL_COLOR = "#2b2a26"
HAWAIIAN_NAME_COLOR = "#5a584f"

# ---------- extent / projection ----------
# Kure Atoll (W) to the Big Island (E). The chain stays west of the
# antimeridian (Kure is ~178.3 W), so no dateline handling is needed.
CENTER_LON, CENTER_LAT = -166.3, 23.6
# Map bounds are fit in *projected* space to the chain's own end points
# rather than set as a lon/lat box: at this width the perspective
# projection bows parallels enough that a lon/lat box clips Kure off the
# top and squeezes the Big Island into the bottom-right corner. Padding is
# a fraction of the chain's projected width/height, per side -- extra on
# the right for the logo and on the bottom for the legend.
FIT_POINTS = [(-178.31, 28.39), (-177.37, 28.21), (-154.80, 19.50),
              (-155.70, 18.91), (-161.92, 23.06), (-160.10, 21.90)]
PAD = {"left": 0.05, "right": 0.10, "top": 0.30, "bottom": 0.34}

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
_xy = [proj.transform_point(lon, lat, pc) for lon, lat in FIT_POINTS]
_xs, _ys = [p[0] for p in _xy], [p[1] for p in _xy]
_w, _h = max(_xs) - min(_xs), max(_ys) - min(_ys)
ax.set_xlim(min(_xs) - PAD["left"] * _w, max(_xs) + PAD["right"] * _w)
ax.set_ylim(min(_ys) - PAD["bottom"] * _h, max(_ys) + PAD["top"] * _h)
fig.canvas.draw()
_pos = ax.get_position()
fig.set_size_inches(FIG_W, FIG_W * _pos.height / _pos.width)
ax.set_position([0, 0, 1, 1])
fig.patch.set_facecolor(WATER_COLOR)
ax.spines["geo"].set_visible(False)

MAPS_DIR = "../maps"

# ---------- land ----------
# Census 1:500k counties: Honolulu County's polygon includes every
# Northwestern Hawaiian Island that belongs to the state (Nihoa through
# Kure), drawn here even though most are only a pixel or two -- the
# circles below are what make them findable.
counties = json.load(open(f"{MAPS_DIR}/counties_hawaii.geojson"))["features"]
land = [shape(f["geometry"]) for f in counties]
ax.add_geometries(land, crs=pc, facecolor=LAND_COLOR, edgecolor=COAST_COLOR,
                   linewidth=0.6, zorder=2)

# ---------- outlying (Northwestern Hawaiian) islands, circled ----------
# (English name, Hawaiian name, lon, lat, label side, in Honolulu County?)
# Every Northwestern Hawaiian Island that belongs to the state is part of
# the City and County of Honolulu, and gets a red ring like O'ahu's.
# Midway is geographically part of the chain but is a U.S. territory, not
# part of the State of Hawaii (and so isn't in the Census county data):
# its ring is dashed grey-blue and called out in the legend.
OUTLYING = [
    ("Nihoa", None, -161.92, 23.06, "below", True),
    ("Necker", "Mokumanamana", -164.70, 23.575, "above", True),
    ("French Frigate Shoals", "Lalo", -166.20, 23.78, "below", True),
    ("Gardner Pinnacles", f"Pūhāhonu", -168.00, 25.00, "below", True),
    ("Laysan", f"Kauō", -171.74, 25.77, "below", True),
    ("Lisianski", f"Papa{OK}āpoho", -173.97, 26.07, "below", True),
    ("Pearl and Hermes Atoll", "Holoikauaua", -175.85, 27.83, "right", True),
    ("Midway Atoll", "Kuaihelani", -177.37, 28.21, "below", False),
    ("Kure Atoll", f"Hōlanikū", -178.31, 28.39, "above", True),
]
# Circles are drawn in projected (metre) coordinates so every ring is the
# same true size -- 38 km radius, wide enough to enclose French Frigate
# Shoals' and Pearl and Hermes' scattered islets.
CIRCLE_RADIUS_M = 38_000
for eng, haw, lon, lat, side, in_state in OUTLYING:
    x, y = proj.transform_point(lon, lat, pc)
    ax.add_patch(Circle((x, y), CIRCLE_RADIUS_M, transform=ax.transData,
                        facecolor="none",
                        edgecolor=COUNTY_CIRCLE_COLOR if in_state else CIRCLE_COLOR,
                        linewidth=1.8 if in_state else 1.6,
                        linestyle="-" if in_state else (0, (3, 2)), zorder=6))
    label = eng if haw is None else f"{eng}\n({haw})"
    if not in_state:
        label += "*"
    # offset just past the ring, in lon/lat (~0.5 deg ~ ring radius + gap)
    dx, dy, ha, va = {"above": (0, 0.50, "center", "bottom"),
                      "below": (0, -0.50, "center", "top"),
                      "right": (0.52, 0, "left", "center"),
                      "left": (-0.52, 0, "right", "center")}[side]
    t = ax.text(lon + dx, lat + dy, label, transform=pc, ha=ha, va=va,
                multialignment="center" if ha == "center" else ha, fontproperties=f_med, fontsize=9.5,
                color=ISLAND_LABEL_COLOR, linespacing=1.05, zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=2.0, foreground=WATER_COLOR)])

# ---------- region label for the NW chain ----------
_x0, _y0 = proj.transform_point(-175.85, 27.83, pc)
_x1, _y1 = proj.transform_point(-164.70, 23.575, pc)
import math
_rot = math.degrees(math.atan2(_y1 - _y0, _x1 - _x0))
t = ax.text(-166.9, 26.55,
            " ".join("NORTHWESTERN HAWAIIAN ISLANDS") + "\n"
            + f"Papah\u0101naumoku\u0101kea Marine National Monument",
            transform=pc, ha="center", va="center", rotation=_rot,
            rotation_mode="anchor", multialignment="center",
            fontproperties=f_med, fontsize=10.5, color=WATER_LABEL_COLOR,
            linespacing=1.5, zorder=7)
t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=WATER_COLOR)])

# ---------- main islands ----------
MAIN = [
    (f"Ni{OK}ihau", -160.15, 21.62, "left"),
    (f"Kaua{OK}i", -159.50, 22.42, "above"),
    (f"O{OK}ahu", -158.00, 21.90, "above"),
    (f"Moloka{OK}i", -156.70, 21.40, "above"),
    (f"L\u0101na{OK}i", -157.20, 20.55, "left"),
    ("Maui", -156.00, 21.10, "right"),
    (f"Kaho{OK}olawe", -156.60, 20.30, "below"),
    (f"Hawai{OK}i", -155.50, 18.80, "below"),
]
for name, lon, lat, side in MAIN:
    ha = {"left": "right", "right": "left"}.get(side, "center")
    va = {"above": "bottom", "below": "top"}.get(side, "center")
    t = ax.text(lon, lat, name, transform=pc, ha=ha, va=va,
                fontproperties=f_med, fontsize=10, color=ISLAND_LABEL_COLOR, zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=2.0, foreground=WATER_COLOR)])

# O'ahu -- the rest of Honolulu County -- gets a larger red ring around the
# whole island.
_x, _y = proj.transform_point(-157.98, 21.47, pc)
ax.add_patch(Circle((_x, _y), 52_000, transform=ax.transData, facecolor="none",
                    edgecolor=COUNTY_CIRCLE_COLOR, linewidth=1.8, zorder=6))

# ---------- great circle: downtown Honolulu -> Kure Atoll ----------
# ccrs.Geodetic() makes cartopy draw the shortest path on the globe (a
# great circle) rather than a straight line in lon/lat; the distance is
# the WGS84 geodesic from pyproj.
GC_START = (-157.8614, 21.3089)   # downtown Honolulu
GC_END = (-178.3100, 28.3900)     # Kure Atoll
GC_COLOR = "#2b2a26"
_, _, gc_m = Geod(ellps="WGS84").inv(*GC_START, *GC_END)
gc_mi, gc_km = gc_m / 1609.344, gc_m / 1000
ax.plot([GC_START[0], GC_END[0]], [GC_START[1], GC_END[1]],
        transform=ccrs.Geodetic(), color=GC_COLOR, linewidth=1.5,
        linestyle=(0, (6, 3)), zorder=5.5)
# Distance label partway along the arc (GC_LABEL_FRAC of the way from
# Honolulu -- the open stretch between Gardner and Laysan; the true
# midpoint lands on Gardner's ring), rotated to the local direction.
GC_LABEL_FRAC = 0.66
_g = Geod(ellps="WGS84")
_mid_lon, _mid_lat, _ = _g.fwd(*GC_START, _g.inv(*GC_START, *GC_END)[0], gc_m * GC_LABEL_FRAC)
_a = proj.transform_point(*_g.fwd(_mid_lon, _mid_lat, _g.inv(_mid_lon, _mid_lat, *GC_END)[0], -50_000)[:2], pc)
_b = proj.transform_point(*_g.fwd(_mid_lon, _mid_lat, _g.inv(_mid_lon, _mid_lat, *GC_END)[0], 50_000)[:2], pc)
_rot = math.degrees(math.atan2(_b[1] - _a[1], _b[0] - _a[0]))
if _rot > 90 or _rot < -90:
    _rot += 180
_mx, _my = proj.transform_point(_mid_lon, _mid_lat, pc)
# nudge the label just off the line (perpendicular, toward the north side)
_off = -45_000
_nx, _ny = math.sin(math.radians(_rot)), -math.cos(math.radians(_rot))
t = ax.text(_mx + _nx * _off, _my + _ny * _off,
            f"{gc_mi:,.0f} mi  \u00b7  {gc_km:,.0f} km",
            transform=ax.transData, ha="center", va="center", rotation=_rot,
            rotation_mode="anchor", fontproperties=f_med, fontsize=10.5,
            color=GC_COLOR, zorder=9)
t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=WATER_COLOR)])

# Honolulu (state capital)
ax.plot(-157.8583, 21.3069, marker="*", markersize=11, color="black",
        markeredgecolor="white", markeredgewidth=0.6, transform=pc, zorder=8)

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
    Patch(facecolor=LAND_COLOR, edgecolor=COAST_COLOR, label="Land"),
    Line2D([], [], marker="o", linestyle="none", markersize=11, markerfacecolor="none",
           markeredgecolor=COUNTY_CIRCLE_COLOR, markeredgewidth=1.8,
           label="Honolulu County"),
    Line2D([], [], color=GC_COLOR, linewidth=1.5, linestyle=(0, (6, 3)),
           label="Great circle, Honolulu to Kure"),
    Line2D([], [], marker="*", linestyle="none", markersize=11, color="black",
           markeredgecolor="white", label="Honolulu (state capital)"),
    Line2D([], [], linestyle="none",
           label="* Midway: U.S. territory, not part\n   of Honolulu County or the State"),
]
leg = fig.legend(handles=legend_handles, loc="lower left",
                 bbox_to_anchor=(map_pos.x0 + 0.012, map_pos.y0 + 0.012),
                 bbox_transform=fig.transFigure,
                 frameon=True, facecolor="white", edgecolor="#d8d5cc",
                 framealpha=1.0, prop=f_reg, fontsize=10, borderpad=0.8)
leg.get_frame().set_linewidth(0.8)

os.makedirs("output", exist_ok=True)
plt.savefig("output/hawaii_full_map.png", facecolor=fig.get_facecolor())
print("saved output/hawaii_full_map.png")
