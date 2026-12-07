"""
Styled reference basemap of urban Honolulu -- Pearl Harbor east to Koko
Crater -- in the same full-bleed look as hawaii-map/ (pastel-blue ocean,
Columbia Basin land/road palette, legend bottom-left, logo bottom-right,
no title or frame). No weather data.

    python3 build_map.py          # writes output/honolulu_map.png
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

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so the standard
# typographic stand-in -- a left single quote (U+2018) -- is used instead.
OK = "‘"

# ---------- colors (same palette as hawaii-map/) ----------
WATER_COLOR = "#D2E8F3"     # pastel blue, same ocean as tpw-wm6-ensemble-map
WATER_LABEL_COLOR = "#6f98b0"
LAND_COLOR = "#e3e1da"
COAST_COLOR = "#9a978c"
URBAN_COLOR = "#d5cfbf"      # Census urban area -- a shade darker/warmer than land
RUNWAY_COLOR = "#7d7a70"
LOCAL_ROAD_COLOR = "#c4c1b6"  # street grid -- texture, not meant to read individually
MOTORWAY_COLOR = "#8FB8E0"  # pastel blue -- interstates H-1/H-2/H-3, H-201
TRUNK_COLOR = "#F2B880"     # pastel orange -- state highways / major arterials

# ---------- extent / projection ----------
EXTENT = [-158.03, -157.64, 21.235, 21.435]
CENTER_LON, CENTER_LAT = -157.835, 21.335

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
clip_box = box(EXTENT[0] - 0.1, EXTENT[2] - 0.1, EXTENT[1] + 0.1, EXTENT[3] + 0.1)


def load(name):
    return json.load(open(f"{MAPS_DIR}/{name}"))["features"]


# ---------- land ----------
# oahu_land.geojson is every 2020 Census block with land area, dissolved --
# full TIGER-resolution shoreline (Pearl Harbor's lochs, Ford Island, the
# Ala Wai, Kuapā Pond), far finer than the 1:500k county outlines
# hawaii-map/ uses.
land = [shape(f["geometry"]).intersection(clip_box) for f in load("oahu_land.geojson")]
ax.add_geometries(land, crs=pc, facecolor=LAND_COLOR, edgecolor="none", zorder=1)
ax.add_geometries([g.boundary for g in land], crs=pc, facecolor="none",
                   edgecolor=COAST_COLOR, linewidth=0.8, zorder=4.5)

# ---------- urban area shading ----------
# 2020 Census urban areas (Honolulu; Kailua--Kane'ohe), clipped to the
# land polygon so the fill doesn't spill past the shoreline.
from shapely.ops import unary_union
land_union = unary_union(land)
urban = [shape(f["geometry"]).intersection(land_union)
         for f in load("oahu_urban_areas.geojson")]
urban = [g for g in urban if not g.is_empty]
ax.add_geometries(urban, crs=pc, facecolor=URBAN_COLOR, edgecolor="none", zorder=1.5)

# ---------- runways ----------
# OurAirports runway ends + widths, built into true-width rectangles
# (water runways and closed runways excluded).
runways = [shape(f["geometry"]) for f in load("oahu_runways.geojson")]
ax.add_geometries(runways, crs=pc, facecolor=RUNWAY_COLOR, edgecolor="none", zorder=3)

# ---------- roads ----------
local = [shape(f["geometry"]) for f in load("honolulu_local_roads.geojson")]
ax.add_geometries(local, crs=pc, facecolor="none", edgecolor=LOCAL_ROAD_COLOR,
                   linewidth=0.45, zorder=2)

motorway_geoms, trunk_geoms = [], []
for f in load("oahu_roads.geojson"):
    g = shape(f["geometry"])
    mtfcc = f["properties"]["mtfcc"]
    if mtfcc == "S1100":
        motorway_geoms.append(g)
    elif mtfcc == "S1200":
        trunk_geoms.append(g)
    # S1630 ramps are left out -- at this scale they just smear the
    # interchanges.
ax.add_geometries(trunk_geoms, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR,
                   linewidth=1.3, zorder=5)
ax.add_geometries(motorway_geoms, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR,
                   linewidth=2.0, zorder=6)


def label_offset(side, dx, dy):
    """(x offset, y offset, ha, va) for a label placed `side` of its marker:
    "right"/"left" beside it, "above"/"below" centered over/under it."""
    return {
        "right": (dx, 0, "left", "center"),
        "left": (-dx, 0, "right", "center"),
        "above": (0, dy, "center", "bottom"),
        "below": (0, -dy, "center", "top"),
    }[side]


# ---------- water labels (letter-spaced caps) ----------
waters = [
    (f"MĀMALA BAY", -157.895, 21.270),
    ("MAUNALUA BAY", -157.735, 21.258),
]
for name, lon, lat in waters:
    t = ax.text(lon, lat, "\n".join(" ".join(w) for w in name.split("\n")),
                transform=pc, ha="center", va="center", multialignment="center",
                fontproperties=f_med, fontsize=11, color=WATER_LABEL_COLOR, zorder=7)
    t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=WATER_COLOR)])

# ---------- Ko'olau Range (rotated along the ridge, NW-SE) ----------
t = ax.text(-157.788, 21.360, " ".join(f"KO{OK}OLAU RANGE"), transform=pc,
            ha="center", va="center", rotation=-36, rotation_mode="anchor",
            fontproperties=f_med, fontsize=12, color="#8a877c", zorder=7)
t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=LAND_COLOR)])

# ---------- neighborhoods (no marker -- area labels) ----------
neighborhoods = [
    ("Pearl City", -157.966, 21.405),
    (f"{OK}Aiea", -157.925, 21.392),
    ("Moanalua", -157.887, 21.360),
    ("Kalihi", -157.872, 21.338),
    ("Downtown", -157.862, 21.307),
    ("Makiki", -157.832, 21.311),
    (f"Mānoa", -157.806, 21.320),
    (f"Waikīkī", -157.829, 21.279),
    (f"Kaimukī", -157.800, 21.283),
    (f"Kāhala", -157.772, 21.270),
    (f"{OK}Āina Haina", -157.755, 21.285),
    (f"Hawai{OK}i Kai", -157.703, 21.297),
]
for name, lon, lat in neighborhoods:
    t = ax.text(lon, lat, name, transform=pc, ha="center", va="center",
                fontproperties=f_med, fontsize=12, color="#2b2a26", zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=2.4, foreground="white", alpha=0.75)])

# ---------- summits ----------
peaks = [
    (f"Diamond Head (Lē{OK}ahi)", 761, -157.8040, 21.2620, "below"),
    ("Koko Crater", 1208, -157.6806, 21.2817, "below"),
    (f"Punchbowl (Pūowaina)", 499, -157.8461, 21.3133, "above"),
]
for name, elev, lon, lat, side in peaks:
    ax.plot(lon, lat, marker="^", markersize=8, color="#6b675c",
            markeredgecolor="white", markeredgewidth=0.7, transform=pc, zorder=8)
    ox, oy, ha, va = label_offset(side, 0.004, 0.0035)
    t = ax.text(lon + ox, lat + oy, f"{name}\n{elev:,} ft", transform=pc, ha=ha,
                va=va, multialignment="center", fontproperties=f_reg, fontsize=9,
                color="#5a584f", linespacing=1.0, zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=1.8, foreground="white", alpha=0.7)])

# ---------- airport (label only -- the runways mark it) ----------
t = ax.text(-157.926, 21.300, "Daniel K. Inouye\nInt\u2019l Airport (HNL)", transform=pc,
            ha="center", va="top", multialignment="center", fontproperties=f_med,
            fontsize=10, color="black", linespacing=1.05, zorder=9)
t.set_path_effects([pe.withStroke(linewidth=1.8, foreground="white", alpha=0.7)])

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
    Line2D([], [], color=LOCAL_ROAD_COLOR, linewidth=1.2, label="Local street"),
    Line2D([], [], marker="^", linestyle="none", markersize=8, color="#6b675c",
           markeredgecolor="white", label="Summit"),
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
plt.savefig("output/honolulu_map.png", facecolor=fig.get_facecolor())
print("saved output/honolulu_map.png")
