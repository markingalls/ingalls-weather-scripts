"""
Styled reference basemap of the main Hawaiian Islands, in the same look as
the Columbia Basin maps (columbia-basin-alerts-map/ et al.) -- no weather
data, just land, county lines, major roads, towns, island names, and a few
summit markers. Useful on its own or as a starting point for any future
Hawaii weather map.

    python3 build_map.py          # writes output/hawaii_map.png
"""
import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D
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

# ---------- colors (shared Ingalls Weather basemap palette) ----------
BG_COLOR = "#f7f6f2"
WATER_COLOR = "white"
LAND_COLOR = "#e3e1da"
COAST_COLOR = "#9a978c"
COUNTY_COLOR = "#c7c4b8"
MOTORWAY_COLOR = "#8FB8E0"  # pastel blue -- interstates / primary roads
TRUNK_COLOR = "#F2B880"     # pastel orange -- secondary state highways
ISLAND_LABEL_COLOR = "#8a877c"

# ---------- extent / projection ----------
# Ni'ihau (W) to the Big Island (E). The Northwestern Hawaiian Islands in
# the Honolulu County polygon fall outside this box and get clipped off.
EXTENT = [-160.75, -154.45, 18.75, 22.45]
CENTER_LON, CENTER_LAT = -157.60, 20.6

proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON,
                                 central_latitude=CENTER_LAT,
                                 satellite_height=4_000_000)
pc = ccrs.PlateCarree()

fig = plt.figure(figsize=(12, 8.3), dpi=200)
fig.patch.set_facecolor(BG_COLOR)
ax = fig.add_axes([0.04, 0.045, 0.92, 0.80], projection=proj)
ax.set_facecolor(WATER_COLOR)
ax.set_extent(EXTENT, crs=pc)

MAPS_DIR = "../maps"
clip_box = box(EXTENT[0] - 1, EXTENT[2] - 1, EXTENT[1] + 1, EXTENT[3] + 1)

# ---------- land + county lines ----------
# Census cartographic-boundary (1:500k) counties double as the land layer:
# they're much finer than the Natural Earth outlines in countries_slim.json
# (~540 vertices for the whole island chain there), which look blocky at
# this zoom.
counties = json.load(open(f"{MAPS_DIR}/counties_hawaii.geojson"))
co_geoms = [shape(f["geometry"]).intersection(clip_box) for f in counties["features"]]
co_geoms = [g for g in co_geoms if not g.is_empty]
ax.add_geometries(co_geoms, crs=pc, facecolor=LAND_COLOR, edgecolor="none", zorder=1)
ax.add_geometries(co_geoms, crs=pc, facecolor="none", edgecolor=COUNTY_COLOR,
                   linewidth=0.6, zorder=4)
# Coastline drawn last over the county lines so shared coastal edges read
# as coast, not county line.
coast = [g.boundary for g in co_geoms]
ax.add_geometries(coast, crs=pc, facecolor="none", edgecolor=COAST_COLOR,
                   linewidth=0.9, zorder=4.5)

# ---------- roads ----------
roads = json.load(open(f"{MAPS_DIR}/hawaii_roads.geojson"))
motorway_geoms, trunk_geoms = [], []
for f in roads["features"]:
    g = shape(f["geometry"])
    if f["properties"]["mtfcc"] == "S1100":
        motorway_geoms.append(g)
    else:
        trunk_geoms.append(g)
ax.add_geometries(trunk_geoms, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR,
                   linewidth=1.0, zorder=5)
ax.add_geometries(motorway_geoms, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR,
                   linewidth=1.3, zorder=6)

def label_offset(side, dx, dy):
    """(x offset, y offset, ha, va) for a label placed `side` of its marker:
    "right"/"left" beside it, "above"/"below" centered over/under it."""
    return {
        "right": (dx, 0, "left", "center"),
        "left": (-dx, 0, "right", "center"),
        "above": (0, dy, "center", "bottom"),
        "below": (0, -dy, "center", "top"),
    }[side]


# ---------- island labels (offshore, letter-spaced caps) ----------
islands = [
    (f"NI{OK}IHAU", -160.42, 22.18, "center"),
    (f"KAUA{OK}I", -159.52, 22.37, "center"),
    (f"O{OK}AHU", -158.00, 21.82, "center"),
    (f"MOLOKA{OK}I", -157.02, 21.28, "center"),
    (f"LĀNA{OK}I", -157.08, 20.68, "center"),
    ("MAUI", -156.10, 21.12, "center"),
    (f"KAHO{OK}OLAWE", -156.62, 20.44, "center"),
    (f"HAWAI{OK}I", -156.35, 19.35, "center"),
]
for name, lon, lat, ha in islands:
    t = ax.text(lon, lat, " ".join(name), transform=pc, ha=ha, va="center",
                fontproperties=f_med, fontsize=10.5, color=ISLAND_LABEL_COLOR,
                zorder=7)
    t.set_path_effects([pe.withStroke(linewidth=2.2, foreground=WATER_COLOR)])

# ---------- summits ----------
peaks = [
    (f"Mauna Kea", 13803, -155.4681, 19.8207, "right"),
    (f"Mauna Loa", 13679, -155.6030, 19.4756, "left"),
    (f"Haleakalā", 10023, -156.2533, 20.7097, "below"),
    (f"Wai{OK}ale{OK}ale", 5148, -159.4975, 22.0750, "left"),
]
for name, elev, lon, lat, side in peaks:
    ax.plot(lon, lat, marker="^", markersize=6, color="#6b675c",
            markeredgecolor="white", markeredgewidth=0.6, transform=pc, zorder=8)
    ox, oy, ha, va = label_offset(side, 0.05, 0.04)
    t = ax.text(lon + ox, lat + oy, f"{name}\n{elev:,} ft", transform=pc, ha=ha,
                va=va, multialignment="center" if side in ("above", "below") else ha, fontproperties=f_reg, fontsize=8, color="#5a584f",
                linespacing=1.0, zorder=9)
    t.set_path_effects([pe.withStroke(linewidth=1.65, foreground="white", alpha=0.6)])

# ---------- city labels ----------
cities = [
    # Kaua'i
    (f"Līhu{OK}e", -159.3711, 21.9789, "right"),
    (f"Kapa{OK}a", -159.3188, 22.0881, "right"),
    ("Waimea", -159.6703, 21.9572, "left"),
    # O'ahu
    ("Honolulu", -157.8583, 21.3069, "right"),
    ("Kailua", -157.7394, 21.4022, "right"),
    ("Kapolei", -158.0865, 21.3354, "left"),
    (f"Hale{OK}iwa", -158.1048, 21.5928, "left"),
    # Moloka'i / Lana'i
    ("Kaunakakai", -157.0226, 21.0906, "left"),
    (f"Lāna{OK}i City", -156.9227, 20.8275, "left"),
    # Maui
    ("Kahului", -156.4729, 20.8893, "right"),
    ("Lahaina", -156.6825, 20.8783, "above"),
    ("Kihei", -156.4469, 20.7644, "left"),
    ("Hāna", -155.9903, 20.7575, "right"),
    # Hawai'i (Big Island)
    ("Hilo", -155.0868, 19.7241, "right"),
    ("Kailua-Kona", -155.9969, 19.6400, "left"),
    ("Waimea", -155.6713, 20.0230, "left"),
    (f"Nā{OK}ālehu", -155.5874, 19.0631, "left"),
    ("Pāhoa", -154.9445, 19.4945, "right"),
]
for name, lon, lat, side in cities:
    ax.plot(lon, lat, marker="o", markersize=4, color="black",
            transform=pc, zorder=8)
    ox, oy, ha, va = label_offset(side, 0.05, 0.035)
    txt = ax.text(lon + ox, lat + oy, name, transform=pc, ha=ha, va=va,
                  fontproperties=f_med, fontsize=11, color="black", zorder=9)
    txt.set_path_effects([pe.withStroke(linewidth=1.65, foreground="white", alpha=0.6)])

# ---------- frame ----------
ax.spines["geo"].set_edgecolor("black")
ax.spines["geo"].set_linewidth(1.6)

# Cartopy shrinks the axes box to preserve the projection's aspect ratio;
# read back where it actually landed so the title/legend/logo align to it.
fig.canvas.draw()
map_pos = ax.get_position()
left_x, right_x, top_y = map_pos.x0, map_pos.x1, map_pos.y1
center_x = (map_pos.x0 + map_pos.x1) / 2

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

# ---------- title / subtitle ----------
subtitle_y = top_y + 0.018
title_y = subtitle_y + 0.035
fig.text(left_x, title_y, f"Hawai{OK}i", fontproperties=f_bold, fontsize=22,
         color="#2b2a26")
fig.text(left_x, subtitle_y, "The main Hawaiian Islands", fontproperties=f_reg,
         fontsize=12, color="#5a584f")

# ---------- legend ----------
legend_handles = [
    Line2D([], [], color=MOTORWAY_COLOR, linewidth=2.2, label="Interstate / primary road"),
    Line2D([], [], color=TRUNK_COLOR, linewidth=2.0, label="State highway"),
    Line2D([], [], color=COUNTY_COLOR, linewidth=1.2, label="County line"),
    Line2D([], [], marker="^", linestyle="none", markersize=7, color="#6b675c",
           markeredgecolor="white", label="Summit"),
]
leg = fig.legend(handles=legend_handles, loc="lower left",
                 bbox_to_anchor=(left_x + 0.012, map_pos.y0 + 0.012),
                 bbox_transform=fig.transFigure,
                 frameon=True, facecolor="white", edgecolor="#d8d5cc",
                 framealpha=1.0, prop=f_reg, fontsize=10, borderpad=0.8)
leg.get_frame().set_linewidth(0.8)

# ---------- attribution ----------
fig.text(center_x, 0.02, "US Census (coastline, counties, roads) — Ingalls Weather",
         fontproperties=f_reg, fontsize=9, color="#5a584f", ha="center")

os.makedirs("output", exist_ok=True)
plt.savefig("output/hawaii_map.png", facecolor=fig.get_facecolor(),
            bbox_inches="tight", pad_inches=0.15)
print("saved output/hawaii_map.png")
