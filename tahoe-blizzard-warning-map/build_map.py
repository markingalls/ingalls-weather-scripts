"""
Tahoe Blizzard Warning Map
Ingalls Weather

Square map of the Greater Lake Tahoe Area Blizzard Warning and every other
Blizzard Warning in the frame. A window in the top right corner quotes the
Tahoe warning's ADDITIONAL DETAILS section word for word, styled like the
text box on NWS alert pages, with one sentence highlighted.

USAGE
-----
    python build_map.py                    # fetch the active warning, then render
    python build_map.py --cached           # re-render the saved warning
    python build_map.py --highlight "Do not travel."   # highlight other text
"""

import argparse
import json
import math
import re
import textwrap
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.colors import to_rgb
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle
import cartopy.crs as ccrs
import numpy as np
from PIL import Image
from shapely.geometry import shape
from shapely.ops import unary_union

import fetch_data

THIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent
DATA_DIR = fetch_data.DATA_DIR
OUTPUT_DIR = THIS_DIR / "output"
ADMIN1_LINES_FILE = REPO_ROOT / "maps" / "admin1_boundary_lines.json"
LOGO_FILE = REPO_ROOT / "assets" / "ingalls_weather_logo.png"
SHIELD_DIR = REPO_ROOT / "pass-snow-graphic" / "assets" / "shields"

FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
F_REG = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
F_SEMI = fm.FontProperties(fname=FONT_DIR + "Poppins-SemiBold.ttf")
# weather.gov sets alert text in Menlo/Monaco/Consolas/Courier New. Menlo is
# derived from DejaVu Sans Mono, which is free and all but identical.
MONO_DIR = "/usr/share/fonts/truetype/dejavu/"
F_MONO = fm.FontProperties(fname=MONO_DIR + "DejaVuSansMono.ttf")
F_MONO_BOLD = fm.FontProperties(fname=MONO_DIR + "DejaVuSansMono-Bold.ttf")

LOCAL_TZ = ZoneInfo("America/Los_Angeles")

# ---------------------------------------------------------------------------
# What to show
# ---------------------------------------------------------------------------
MAIN_ZONES = {"CAZ072", "NVZ002"}  # Greater Lake Tahoe Area, CA and NV sides
HIGHLIGHT = "Where you are by Tuesday evening is where you will stay for the new year."

# ---------------------------------------------------------------------------
# Layout (inches on a 10 x 10 page) and map domain
# ---------------------------------------------------------------------------
FIG_W, FIG_H, FIG_DPI = 10, 10, 200
MARGIN = 0.3
MAP_BOTTOM, MAP_TOP = 0.56, 8.65
# Text window, inset in the map's top right corner. Its left edge stays clear
# of the Carson City label; its height follows the text.
WINDOW_W, WINDOW_INSET, WINDOW_FONTSIZE = 3.02, 0.11, 12.5

CENTER_LON, CENTER_LAT = -119.97, 38.97
LAT_SPAN = 1.42
MAP_W, MAP_H = FIG_W - 2 * MARGIN, MAP_TOP - MAP_BOTTOM
LON_SPAN = LAT_SPAN * MAP_W / MAP_H / math.cos(math.radians(CENTER_LAT))
GRID_PAD, GRID_D = 0.12, 0.0012

LAND_COLOR = "#e3e1da"
WATER_COLOR = "#9cc3dd"
WARNING_COLOR = "#FF4500"  # official NWS Blizzard Warning color
WARNING_ALPHA = 0.60
FREEWAY_COLOR, HIGHWAY_COLOR = "#8FB8E0", "#F2B880"

# Name-only labels (no value to show), repo default style from CLAUDE.md.
# Minden is left off because it crowds South Lake Tahoe.
LABELS = [
    ("Reno", -119.8138, 39.5296),
    ("Truckee", -120.1833, 39.3280),
    ("Incline Village", -119.9530, 39.2513),
    ("Tahoe City", -120.1410, 39.1677),
    ("Carson City", -119.7674, 39.1638),
    ("South Lake Tahoe", -119.9772, 38.9332),
    ("Markleeville", -119.7802, 38.6949),
    ("Kirkwood", -120.0655, 38.6850),
    ("Placerville", -120.7985, 38.7296),
]
# (shield png, lon, lat), placed on the road itself
SHIELDS = [
    ("i-80", -120.62, 39.317),
    ("us-50", -120.42, 38.768),
    ("us-395", -119.55, 38.775),
]


def load_json(name):
    return json.loads((DATA_DIR / name).read_text())


def hillshade(dem, azimuth=315, altitude=45):
    dx = GRID_D * 111_320 * math.cos(math.radians(CENTER_LAT))
    gy, gx = np.gradient(dem, GRID_D * 111_320, dx)
    slope = np.arctan(np.hypot(gx, gy) * 1.4)
    aspect = np.arctan2(-gx, -gy)
    az, alt = math.radians(azimuth), math.radians(altitude)
    return np.clip(np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect), 0, 1)


def details_lines(alert, width):
    """The ADDITIONAL DETAILS bullet, word for word, re-wrapped to width characters."""
    m = re.search(r"^\* ADDITIONAL DETAILS\.\.\..*?(?=\n\s*\n|\n\* |\Z)", alert["description"], re.S | re.M)
    if not m:
        raise SystemExit("This warning has no ADDITIONAL DETAILS section.")
    text = re.sub(r"(\* ADDITIONAL DETAILS\.\.\.)", r"\1 ", " ".join(m.group(0).split()))
    lines = textwrap.wrap(text, width, break_on_hyphens=False)
    # The space only lets the line break after the bullet's "..."; drop it if unused.
    return [line.replace("DETAILS... ", "DETAILS...") for line in lines]


def highlight_spans(lines, phrase):
    """[(line index, start col, end col)] of phrase, which may wrap over lines."""
    text = "\n".join(lines)
    m = re.search(r"\s+".join(map(re.escape, phrase.split())), text)
    if not m:
        raise SystemExit(f"Highlight text is not in the warning: {phrase!r}")
    spans, pos = [], 0
    for i, line in enumerate(lines):
        a, b = max(m.start(), pos) - pos, min(m.end(), pos + len(line)) - pos
        if a < b:
            spans.append((i, a, b))
        pos += len(line) + 1
    return spans


def draw_map(fig, warned):
    pc = ccrs.PlateCarree()
    proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                    satellite_height=4_000_000)
    ax = fig.add_axes([MARGIN / FIG_W, MAP_BOTTOM / FIG_H, MAP_W / FIG_W, MAP_H / FIG_H], projection=proj)
    # Limits set directly in projected meters so the map fills its box exactly.
    _, y0 = proj.transform_point(CENTER_LON, CENTER_LAT - LAT_SPAN / 2, pc)
    _, y1 = proj.transform_point(CENTER_LON, CENTER_LAT + LAT_SPAN / 2, pc)
    half_w = (y1 - y0) / 2 * MAP_W / MAP_H
    ax.set_xlim(-half_w, half_w)
    ax.set_ylim(y0, y1)

    z = np.load(DATA_DIR / "terrain.npz")
    lon, lat = z["lon"], z["lat"]
    shade = hillshade(z["dem"]) / math.sin(math.radians(45))  # 1.0 on flat ground
    rgb = np.clip(np.array(to_rgb(LAND_COLOR)) * np.clip(0.42 + 0.58 * shade, 0, 1.12)[..., None], 0, 1)
    ax.imshow(rgb, transform=pc, origin="lower", interpolation="bilinear", zorder=1,
              extent=[lon[0], lon[-1], lat[0], lat[-1]], regrid_shape=2000)
    ax.set_xlim(-half_w, half_w)
    ax.set_ylim(y0, y1)

    def add(geoms, z, **kw):
        ax.add_geometries(geoms, crs=pc, zorder=z, **{"facecolor": "none", **kw})

    add([warned], 2, facecolor=(*to_rgb(WARNING_COLOR), WARNING_ALPHA))
    lakes = unary_union([shape(f["geometry"]).buffer(0) for f in load_json("lakes.json")])
    add([lakes], 2.3, facecolor=WATER_COLOR, edgecolor="#5f8fae", linewidth=0.5)
    with open(ADMIN1_LINES_FILE) as f:
        add([shape(x["geometry"]) for x in json.load(f)["features"]], 2.4, edgecolor="#5a4632", linewidth=1.2)

    major, minor = [], []
    for f in load_json("roads.json"):
        p = f["properties"]
        is_major = p["MTFCC"] == "S1100" or (p["NAME"] or "").startswith(("US Hwy", "I-"))
        (major if is_major else minor).append(shape(f["geometry"]))
    add(minor, 2.6, edgecolor=HIGHWAY_COLOR, linewidth=0.9)
    add(major, 2.7, edgecolor=(0.08, 0.1, 0.14, 0.75), linewidth=2.9)
    add(major, 2.8, edgecolor=FREEWAY_COLOR, linewidth=1.7)

    add([warned], 3, edgecolor="#7a2100", linewidth=1.8)

    for name, x, y in SHIELDS:
        img = Image.open(SHIELD_DIR / f"{name}.png").convert("RGBA")
        img = img.crop(img.getbbox())
        ax.add_artist(AnnotationBbox(OffsetImage(np.asarray(img), zoom=22 / img.height, dpi_cor=True),
                                     proj.transform_point(x, y, pc), frameon=False, zorder=90))

    tr = pc._as_mpl_transform(ax)
    for name, x, y in LABELS:
        t = ax.text(x, y, f" {name} ", fontsize=12.5, fontproperties=F_SEMI, color="white",
                    ha="center", va="center", zorder=101, transform=tr,
                    bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                              alpha=0.50, edgecolor="none"))
        t.set_path_effects([pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))])

    # The swatch shows the fill as it looks over the land color.
    fill = WARNING_ALPHA * np.array(to_rgb(WARNING_COLOR)) + (1 - WARNING_ALPHA) * np.array(to_rgb(LAND_COLOR))
    leg = ax.legend(handles=[Patch(facecolor=tuple(fill), edgecolor="#7a2100", linewidth=1.5, label="Blizzard Warning")],
                    loc="upper left", prop=fm.FontProperties(fname=F_SEMI.get_file(), size=12),
                    facecolor="#f7f6f2", edgecolor="#8a887e", framealpha=0.94, borderpad=0.6)
    leg.set_zorder(110)

    logo = Image.open(LOGO_FILE).convert("RGB")
    w = 0.8 / FIG_W
    h = 0.8 * logo.height / logo.width / FIG_H
    lax = fig.add_axes([(FIG_W - MARGIN - 0.11) / FIG_W - w, (MAP_BOTTOM + 0.11) / FIG_H, w, h], zorder=5)
    lax.imshow(logo, interpolation="lanczos")
    lax.set_axis_off()
    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.6)


def draw_window(fig, alert, phrase):
    """The alert text box: weather.gov's <pre> style (#f5f5f5 fill, #ccc
    border, #333 text), under a header strip."""
    pad, size = 0.15, WINDOW_FONTSIZE
    adv = size * 0.60205 / 72  # DejaVu Sans Mono advances 0.602 em per character
    step = size * 1.38 / 72
    head_h = 0.68
    W = WINDOW_W
    lines = details_lines(alert, int((W - 2 * pad) / adv))
    spans = highlight_spans(lines, phrase)
    H = head_h + len(lines) * step + 0.24
    ax = fig.add_axes([(FIG_W - MARGIN - WINDOW_INSET - W) / FIG_W, (MAP_TOP - WINDOW_INSET - H) / FIG_H,
                       W / FIG_W, H / FIG_H], zorder=6)
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_axis_off()

    box = FancyBboxPatch((0.02, 0.02), W - 0.04, H - 0.04, boxstyle="round,pad=0,rounding_size=0.08",
                         facecolor="#f5f5f5", edgecolor="none", zorder=1)
    ax.add_patch(box)
    head = Rectangle((0, H - head_h), W, head_h, facecolor=WARNING_COLOR, edgecolor="none", zorder=2)
    ax.add_patch(head)
    head.set_clip_path(box)
    ax.add_patch(FancyBboxPatch((0.02, 0.02), W - 0.04, H - 0.04, boxstyle="round,pad=0,rounding_size=0.08",
                                facecolor="none", edgecolor="#8a887e", linewidth=1.2, zorder=6))
    issued = datetime.fromisoformat(alert["sent"]).astimezone(LOCAL_TZ)
    ax.text(pad, H - 0.24, alert["event"], fontproperties=F_SEMI, fontsize=14, color="#1d1005",
            va="center_baseline", zorder=3)
    ax.text(pad, H - 0.50, f"{alert['senderName']} • {issued:%a %d %b %H:%M %Z}", fontproperties=F_REG,
            fontsize=10, color="#1d1005", va="center_baseline", zorder=3)

    top = H - head_h - 0.12
    base = lambda i: top - step * (i + 0.5) - size * 0.26 / 72
    for i, a, b in spans:
        ax.add_patch(Rectangle((pad + a * adv - 0.03, top - step * (i + 1)), (b - a) * adv + 0.06, step,
                               facecolor="#ffe600", edgecolor="none", zorder=3))
    for i, line in enumerate(lines):
        marks = [(a, b) for j, a, b in spans if j == i]
        pos = 0
        for a, b in marks + [(len(line), len(line))]:
            ax.text(pad + pos * adv, base(i), line[pos:a], fontproperties=F_MONO, fontsize=size,
                    color="#333333", va="baseline", zorder=4)
            ax.text(pad + a * adv, base(i), line[a:b], fontproperties=F_MONO_BOLD, fontsize=size,
                    color="#000000", va="baseline", zorder=4)
            pos = b


def build_map(title, phrase, out):
    alerts = load_json("alerts.json")
    zones = {k: shape(g).buffer(0) for k, g in load_json("zones.json").items()}
    main = next((a for a in alerts if MAIN_ZONES & set(a["zones"])), None)
    if main is None:
        raise SystemExit("No Blizzard Warning for the Greater Lake Tahoe Area.")
    # The tiny buffer closes hairline gaps where zones meet at the state line.
    merge = lambda ids: unary_union([zones[z].buffer(0.0008) for z in ids]).buffer(-0.0008)
    warned = merge(zones)
    for a in alerts:
        print(f"{a['senderName']}: {a['areaDesc']}\n    {a['onset']} to {a['ends']}")

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=FIG_DPI, facecolor="#f7f6f2")
    onset, ends = (datetime.fromisoformat(main[k]).astimezone(LOCAL_TZ) for k in ("onset", "ends"))
    fig.text(MARGIN / FIG_W, 9.72 / FIG_H, title, fontsize=24, fontproperties=F_REG, color="#2b2a26", va="top")
    fig.text(MARGIN / FIG_W, 9.17 / FIG_H,
             f"In effect for the Tahoe area {onset:%H:%M %A} to {ends:%H:%M %A} {ends:%Z} ({onset:%d %b %Y} – {ends:%d %b %Y})",
             fontsize=13, fontproperties=F_REG, color="#5a584f", va="top")
    draw_map(fig, warned)
    draw_window(fig, main, phrase)
    fig.text(0.5, 0.27 / FIG_H, "National Weather Service warning text and areas — Ingalls Weather",
             fontsize=9, fontproperties=F_REG, color="#8a887e", ha="center", va="center")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=fig.get_facecolor())
    print(f"Saved {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Greater Lake Tahoe Area Blizzard Warning map with the warning text.")
    p.add_argument("--cached", action="store_true", help="Re-render the saved warning without checking for a new one.")
    p.add_argument("--title", default="Blizzard Warning for Lake Tahoe")
    p.add_argument("--highlight", default=HIGHLIGHT, help="Text in ADDITIONAL DETAILS to highlight.")
    p.add_argument("--out", type=Path, default=OUTPUT_DIR / "tahoe_blizzard_warning.png")
    args = p.parse_args()

    half_lon, half_lat = LON_SPAN / 2 + GRID_PAD, LAT_SPAN / 2 + GRID_PAD
    grid_lon = np.arange(CENTER_LON - half_lon, CENTER_LON + half_lon, GRID_D)
    grid_lat = np.arange(CENTER_LAT - half_lat, CENTER_LAT + half_lat, GRID_D)
    fetch_data.fetch_all(grid_lon, grid_lat, alerts=not args.cached)
    build_map(args.title, args.highlight, args.out)
