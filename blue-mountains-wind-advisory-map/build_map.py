"""
Blue Mountains Wind Advisory Map
Ingalls Weather

Square map of the NWS Wind Advisory for the foothills of the Blue Mountains
and every other Wind Advisory in the frame. A window in the top left corner
quotes the foothills advisories' WHAT and WHEN sections, styled like the text
box on NWS alert pages, with the wind speeds and gusts highlighted. Same
design as ../tahoe-blizzard-warning-map/.

USAGE
-----
    python build_map.py                 # fetch the active advisories, then render
    python build_map.py --cached        # re-render the saved advisories
    python build_map.py --nws-times     # keep NWS's 12-hour times in the quote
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
# Foothill zones and what the text window calls them. Zones that share an
# advisory share its text; the WHAT sections are listed in this order.
FOOTHILL_ZONES = {
    "WAZ029": "WA",             # Dayton, Walla Walla
    "ORZ508": "southern OR",        # Heppner, Condon
    "ORZ507": "northern OR",        # Pendleton
}
HIGHLIGHTS = [r"winds\s+\d+\s+to\s+\d+\s+mph", r"gusts\s+(?:of|to|up\s+to)\s+\d+(?:\s+to\s+\d+)?\s+mph"]

# ---------------------------------------------------------------------------
# Layout (inches on a 10 x 10 page) and map domain
# ---------------------------------------------------------------------------
FIG_W, FIG_H, FIG_DPI = 10, 10, 200
MARGIN = 0.3
MAP_BOTTOM, MAP_TOP = 0.56, 8.65
# Text window, inset in the map's top left corner, over the Columbia Basin.
# Its height follows the text.
WINDOW_W, WINDOW_INSET, WINDOW_FONTSIZE = 3.45, 0.11, 12.5

CENTER_LON, CENTER_LAT = -119.07, 45.835
LAT_SPAN = 2.0
MAP_W, MAP_H = FIG_W - 2 * MARGIN, MAP_TOP - MAP_BOTTOM
LON_SPAN = LAT_SPAN * MAP_W / MAP_H / math.cos(math.radians(CENTER_LAT))
GRID_PAD, GRID_D = 0.12, 0.0012

LAND_COLOR = "#e3e1da"
WATER_COLOR = "#9cc3dd"
WARNING_COLOR = "#D2B48C"  # official NWS Wind Advisory color
WARNING_ALPHA = 0.85
EDGE_COLOR = "#5b3a12"
FREEWAY_COLOR, HIGHWAY_COLOR = "#8FB8E0", "#F2B880"

# Name-only labels (no value to show), repo default style from CLAUDE.md.
LABELS = [
    ("Tri-Cities", -119.1741, 46.2455),
    ("Walla Walla", -118.3430, 46.0646),
    ("Dayton", -117.9762, 46.3212),
    ("Hermiston", -119.2895, 45.8404),
    ("Pendleton", -118.7879, 45.6721),
    ("Heppner", -119.5528, 45.3554),
    ("Condon", -120.1850, 45.2343),
    ("Ukiah", -118.9320, 45.1340),
    ("La Grande", -118.0877, 45.3246),
]
# (shield png, lon, lat), placed on the road itself
SHIELDS = [
    ("i-84", -118.42, 45.50),
    ("us-395", -118.8547, 45.4688),
    ("us-12", -118.78, 46.0713),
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


def section(alert, name):
    """One bullet (WHAT, WHEN, ...) of the alert text, line wraps removed."""
    m = re.search(rf"^\* {name}\.\.\..*?(?=\n\s*\n|\n\* |\Z)", alert["description"], re.S | re.M)
    if not m:
        raise SystemExit(f"This advisory has no {name} section.")
    return " ".join(m.group(0).split())


def to_24h(text):
    """NWS clock times in 24-hour form: "4 AM" -> "04:00", "630 PM" -> "18:30"."""
    def clock(m):
        hour = int(m[1]) % 12 + (12 if m[3] == "PM" else 0)
        return f"{hour:02d}:{m[2] or '00'}"
    text = re.sub(r"\b(\d{1,2}?):?(\d{2})? (AM|PM)\b", clock, text)
    return re.sub(r"\bmidnight\b", "00:00", re.sub(r"\bnoon\b", "12:00", text))


def wrap(text, width):
    """The bullet re-wrapped to width characters."""
    text = re.sub(r"^(\* [A-Z ]+\.\.\.)", r"\1 ", text)
    # The space only lets the line break after the bullet's "..."; drop it if unused.
    return [re.sub(r"^(\* [A-Z ]+\.\.\.) ", r"\1", line)
            for line in textwrap.wrap(text, width, break_on_hyphens=False)]


def highlight_spans(lines):
    """[(line index, start col, end col)] of the wind speeds and gusts, which may wrap over lines."""
    text = "\n".join(lines)
    spans = []
    for pattern in HIGHLIGHTS:
        found = list(re.finditer(pattern, text))
        if not found:
            raise SystemExit(f"No match for {pattern!r} in: {text!r}")
        for m in found:
            pos = 0
            for i, line in enumerate(lines):
                a, b = max(m.start(), pos) - pos, min(m.end(), pos + len(line)) - pos
                if a < b:
                    spans.append((i, a, b))
                pos += len(line) + 1
    return sorted(spans)


def draw_map(fig, warned, areas):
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

    # Every advisory is outlined, so areas with different text stay distinct.
    add(areas, 3, edgecolor=EDGE_COLOR, linewidth=1.8)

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
    leg = ax.legend(handles=[Patch(facecolor=tuple(fill), edgecolor=EDGE_COLOR, linewidth=1.5, label=fetch_data.EVENT)],
                    loc="upper right", prop=fm.FontProperties(fname=F_SEMI.get_file(), size=12),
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


def draw_window(fig, mains, nws_times):
    """The alert text box: weather.gov's <pre> style (#f5f5f5 fill, #ccc
    border, #333 text), under a header strip."""
    pad, size = 0.15, WINDOW_FONTSIZE
    adv = size * 0.60205 / 72  # DejaVu Sans Mono advances 0.602 em per character
    step = size * 1.38 / 72
    head_h, sub_h, gap = 0.68, 0.29, 0.14
    W = WINDOW_W
    width = int((W - 2 * pad) / adv)
    fix = (lambda t: t) if nws_times else to_24h

    # Blocks of (subheading, lines, highlights): a WHAT per advisory, and one
    # shared WHEN if they all run at the same time.
    whens = [fix(section(a, "WHEN")) for _, a in mains]
    shared = len(set(whens)) == 1
    blocks = []
    for (name, alert), when in zip(mains, whens):
        lines = wrap(fix(section(alert, "WHAT")), width)
        spans = highlight_spans(lines)
        blocks.append((name, lines + ([] if shared else wrap(when, width)), spans))
    if shared:
        blocks.append(("All foothills" if len(mains) > 1 else None, wrap(whens[0], width), []))

    H = head_h + 0.12 + sum((sub_h if n else 0) + len(ls) * step + gap for n, ls, _ in blocks)
    ax = fig.add_axes([(MARGIN + WINDOW_INSET) / FIG_W, (MAP_TOP - WINDOW_INSET - H) / FIG_H,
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
    alert = mains[0][1]
    issued = max(datetime.fromisoformat(a["sent"]) for _, a in mains).astimezone(LOCAL_TZ)
    ax.text(pad, H - 0.24, alert["event"], fontproperties=F_SEMI, fontsize=14, color="#1d1005",
            va="center_baseline", zorder=3)
    ax.text(pad, H - 0.50, f"{alert['senderName']} • {issued:%a %d %b %H:%M %Z}", fontproperties=F_REG,
            fontsize=10, color="#1d1005", va="center_baseline", zorder=3)

    top = H - head_h - 0.12
    for name, lines, spans in blocks:
        if name:
            ax.text(pad, top - 0.12, name, fontproperties=F_SEMI, fontsize=11.5, color=EDGE_COLOR,
                    va="center_baseline", zorder=4)
            top -= sub_h
        for i, a, b in spans:
            ax.add_patch(Rectangle((pad + a * adv - 0.03, top - step * (i + 1)), (b - a) * adv + 0.06, step,
                                   facecolor="#ffe600", edgecolor="none", zorder=3))
        for i, line in enumerate(lines):
            y = top - step * (i + 0.5) - size * 0.26 / 72
            pos = 0
            for a, b in [(a, b) for j, a, b in spans if j == i] + [(len(line), len(line))]:
                ax.text(pad + pos * adv, y, line[pos:a], fontproperties=F_MONO, fontsize=size,
                        color="#333333", va="baseline", zorder=4)
                ax.text(pad + a * adv, y, line[a:b], fontproperties=F_MONO_BOLD, fontsize=size,
                        color="#000000", va="baseline", zorder=4)
                pos = b
        top -= len(lines) * step + gap


def foothill_advisories(alerts):
    """[(subheading, alert)] for each advisory that covers a foothill zone."""
    mains = []
    for a in alerts:
        names = [n for z, n in FOOTHILL_ZONES.items() if z in a["zones"]]
        if names:
            label = " and ".join(names) + " foothills"
            mains.append((label[0].upper() + label[1:], a))
    if not mains:
        raise SystemExit("No Wind Advisory for the Blue Mountains foothills.")
    order = list(FOOTHILL_ZONES)
    return sorted(mains, key=lambda m: min(order.index(z) for z in m[1]["zones"] if z in order))


def build_map(title, nws_times, out):
    alerts = load_json("alerts.json")
    zones = {k: shape(g).buffer(0) for k, g in load_json("zones.json").items()}
    mains = foothill_advisories(alerts)
    # The tiny buffer closes hairline gaps where zones meet at the state line.
    merge = lambda ids: unary_union([zones[z].buffer(0.0008) for z in ids if z in zones]).buffer(-0.0008)
    warned = merge(zones)
    for a in alerts:
        print(f"{a['senderName']}: {a['areaDesc']}\n    {a['onset']} to {a['ends']}")

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=FIG_DPI, facecolor="#f7f6f2")
    times = lambda k: [datetime.fromisoformat(a[k]).astimezone(LOCAL_TZ) for _, a in mains]
    onset, ends, sent = min(times("onset")), max(times("ends")), max(times("sent"))
    # Once an advisory has begun, NWS sets its onset to the latest issuance.
    if onset <= sent:
        when = f"until {ends:%H:%M %Z %A} ({ends:%d %b %Y})"
    else:
        when = f"{onset:%H:%M %A} to {ends:%H:%M %A} {ends:%Z} ({onset:%d %b} – {ends:%d %b %Y})"
    fig.text(MARGIN / FIG_W, 9.72 / FIG_H, title, fontsize=24, fontproperties=F_REG, color="#2b2a26", va="top")
    fig.text(MARGIN / FIG_W, 9.17 / FIG_H, f"In effect for the foothills {when}",
             fontsize=13, fontproperties=F_REG, color="#5a584f", va="top")
    draw_map(fig, warned, [merge(a["zones"]) for a in alerts])
    draw_window(fig, mains, nws_times)
    note = "" if nws_times else " (times shown in 24-hour form)"
    fig.text(0.5, 0.27 / FIG_H, f"National Weather Service advisory text and areas{note} — Ingalls Weather",
             fontsize=9, fontproperties=F_REG, color="#8a887e", ha="center", va="center")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=fig.get_facecolor())
    print(f"Saved {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Blue Mountains foothills Wind Advisory map with the advisory text.")
    p.add_argument("--cached", action="store_true", help="Re-render the saved advisories without checking for new ones.")
    p.add_argument("--title", default="Wind Advisory for the Blue Mountains Foothills")
    p.add_argument("--nws-times", action="store_true", help="Quote NWS's 12-hour times unchanged.")
    p.add_argument("--out", type=Path, default=OUTPUT_DIR / "blue_mountains_wind_advisory.png")
    args = p.parse_args()

    half_lon, half_lat = LON_SPAN / 2 + GRID_PAD, LAT_SPAN / 2 + GRID_PAD
    grid_lon = np.arange(CENTER_LON - half_lon, CENTER_LON + half_lon, GRID_D)
    grid_lat = np.arange(CENTER_LAT - half_lat, CENTER_LAT + half_lat, GRID_D)
    fetch_data.fetch_all(grid_lon, grid_lat, alerts=not args.cached)
    build_map(args.title, args.nws_times, args.out)
