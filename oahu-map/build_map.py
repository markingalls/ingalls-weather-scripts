"""
Styled reference basemap of the island of O'ahu, in the same full-bleed
look as hawaii-map/ and honolulu-map/ (pastel-blue ocean, Columbia Basin
land/road palette, urban-area shading, runways, legend bottom-left, logo
bottom-right, no title or frame). No weather data.

    python3 build_map.py          # writes output/oahu_map.png
"""
import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import cartopy.crs as ccrs
from shapely.geometry import shape, box
from shapely.ops import unary_union

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so the standard
# typographic stand-in -- a left single quote (U+2018) -- is used instead.
OK = "‘"

# ---------- colors (same palette as honolulu-map/) ----------
WATER_COLOR = "#D2E8F3"
WATER_LABEL_COLOR = "#6f98b0"
LAND_COLOR = "#e3e1da"
URBAN_COLOR = "#d5cfbf"
COAST_COLOR = "#9a978c"
RUNWAY_COLOR = "#7d7a70"
MOTORWAY_COLOR = "#8FB8E0"  # pastel blue -- interstates H-1/H-2/H-3, H-201
TRUNK_COLOR = "#F2B880"     # pastel orange -- state highways
RANGE_LABEL_COLOR = "#8a877c"

# ---------- extent / projection ----------
EXTENT = [-158.33, -157.59, 21.22, 21.76]
CENTER_LON, CENTER_LAT = -157.96, 21.49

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


def load(name):
    return json.load(open(f"{MAPS_DIR}/{name}"))["features"]


# ---------- land ----------
# Dissolved 2020 Census land blocks -- full-resolution shoreline.
land = [shape(f["geometry"]) for f in load("oahu_land.geojson")]
ax.add_geometries(land, crs=pc, facecolor=LAND_COLOR, edgecolor="none", zorder=1)
ax.add_geometries([g.boundary for g in land], crs=pc, facecolor="none",
                   edgecolor=COAST_COLOR, linewidth=0.8, zorder=4.5)

# ---------- urban area shading ----------
land_union = unary_union(land)
urban = [shape(f["geometry"]).intersection(land_union)
         for f in load("oahu_urban_areas.geojson")]
ax.add_geometries([g for g in urban if not g.is_empty], crs=pc,
                   facecolor=URBAN_COLOR, edgecolor="none", zorder=1.5)

# ---------- runways ----------
runways = [shape(f["geometry"]) for f in load("oahu_runways.geojson")]
ax.add_geometries(runways, crs=pc, facecolor=RUNWAY_COLOR, edgecolor="none", zorder=3)

# ---------- roads ----------
# No local street grid at island scale -- it just greys out the towns.
motorway_geoms, trunk_geoms = [], []
for f in load("oahu_roads.geojson"):
    g = shape(f["geometry"])
    mtfcc = f["properties"]["mtfcc"]
    if mtfcc == "S1100":
        motorway_geoms.append(g)
    elif mtfcc == "S1200":
        trunk_geoms.append(g)
ax.add_geometries(trunk_geoms, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR,
                   linewidth=1.1, zorder=5)
ax.add_geometries(motorway_geoms, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR,
                   linewidth=1.8, zorder=6)

# ---------- mountain ranges (rotated along each ridge) ----------
ranges = [
    (f"WAI{OK}ANAE RANGE", -158.158, 21.492, -50),
    (f"KO{OK}OLAU RANGE", -157.872, 21.505, -51),
]
for name, lon, lat, rot in ranges:
    t = ax.text(lon, lat, " ".join(name), transform=pc, ha="center", va="center",
                rotation=rot, rotation_mode="anchor", fontproperties=f_med,
                fontsize=11, color=RANGE_LABEL_COLOR, zorder=7)
    t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=LAND_COLOR)])

# ---------- water labels (letter-spaced caps) ----------
waters = [
    (f"MĀMALA BAY", -157.900, 21.262),
    (f"KĀNE{OK}OHE BAY", -157.765, 21.505),
]
for name, lon, lat in waters:
    t = ax.text(lon, lat, " ".join(name), transform=pc, ha="center", va="center",
                fontproperties=f_med, fontsize=10.5, color=WATER_LABEL_COLOR, zorder=7)
    t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=WATER_COLOR)])

# ---------- towns ----------
towns = [
    ("Honolulu", -157.8583, 21.3069, "right"),
    ("Pearl City", -157.9752, 21.3972, "right"),
    ("Waipahu", -158.0092, 21.3867, "left"),
    ("Kapolei", -158.0865, 21.3354, "left"),
    (f"{OK}Ewa Beach", -158.0072, 21.3156, "right"),
    (f"Nānākuli", -158.1547, 21.3906, "left"),
    (f"Wai{OK}anae", -158.1867, 21.4447, "left"),
    ("Mililani", -158.0153, 21.4513, "right"),
    (f"Wahiawā", -158.0236, 21.5028, "right"),
    (f"Hale{OK}iwa", -158.1048, 21.5928, "left"),
    (f"Lā{OK}ie", -157.9253, 21.6461, "right"),
    (f"Kāne{OK}ohe", -157.8036, 21.4181, "left"),
    ("Kailua", -157.7394, 21.4022, "right"),
    (f"Waimānalo", -157.7139, 21.3456, "right"),
    (f"Hawai{OK}i Kai", -157.7043, 21.2989, "right"),
]
for name, lon, lat, side in towns:
    ax.plot(lon, lat, marker="o", markersize=4.5, color="black", transform=pc, zorder=8)
    dx = 0.008 if side == "right" else -0.008
    ha = "left" if side == "right" else "right"
    t = ax.text(lon + dx, lat, name, transform=pc, ha=ha, va="center",
                fontproperties=f_med, fontsize=11.5, color="black", zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=2.0, foreground="white", alpha=0.7)])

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
    Line2D([], [], color=MOTORWAY_COLOR, linewidth=2.6, label="Interstate"),
    Line2D([], [], color=TRUNK_COLOR, linewidth=2.0, label="State highway"),
    Patch(facecolor=URBAN_COLOR, edgecolor="none", label="Urban area"),
    Patch(facecolor=RUNWAY_COLOR, edgecolor="none", label="Runway"),
]
leg = fig.legend(handles=legend_handles, loc="lower left",
                 bbox_to_anchor=(map_pos.x0 + 0.012, map_pos.y0 + 0.012),
                 bbox_transform=fig.transFigure,
                 frameon=True, facecolor="white", edgecolor="#d8d5cc",
                 framealpha=1.0, prop=f_reg, fontsize=10, borderpad=0.8)
leg.get_frame().set_linewidth(0.8)

os.makedirs("output", exist_ok=True)
plt.savefig("output/oahu_map.png", facecolor=fig.get_facecolor())
print("saved output/oahu_map.png")
