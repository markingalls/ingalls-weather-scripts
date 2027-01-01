"""Ingalls Weather state extremes map (2160 x 2160): a year's hottest,
coldest, wettest, snowiest and driest spots in Washington, Oregon or British Columbia, from a
small JSON file (see README.md)."""
import argparse
import io
import json
import math
import os
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import shapefile
from matplotlib.colors import LightSource, LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch, PathPatch
from matplotlib.path import Path
from PIL import Image
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")
COUNTIES = os.path.join(HERE, "data", "counties.zip")
COUNTIES_URL = "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip"
TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"

# Statistics Canada census divisions (BC's regional districts), clipped to the shoreline.
STATCAN = ("https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/"
           "MapServer/4/query?")


def _font(name):
    path = os.path.join(FONT_DIR, f"Poppins-{name}.ttf")
    if not os.path.exists(path):
        raise SystemExit(f"missing {path} -- run ./setup.sh")
    return fm.FontProperties(fname=path)


f_bold, f_semi, f_reg = _font("Bold"), _font("SemiBold"), _font("Regular")

# Palette shared with station-rankings-graphic.
BG, INK, INK_SECONDARY = "#f7f6f2", "#2b2a26", "#5a584f"
CARD_FILL, CARD_EDGE, KICKER = "#ffffff", "#d8d5cc", "#164f29"
# From the repo's temperature, rain and snow color tables.
KINDS = {"hottest": "#b62007", "coldest": "#3e49ae", "wettest": "#167034",
         "snowiest": "#7a2f98", "driest": "#a8661f"}
TERRAIN = LinearSegmentedColormap.from_list("t", [
    (0.0, "#6f8f68"), (0.18, "#8fa277"), (0.4, "#b3aa83"), (0.7, "#a48f74"), (1.0, "#e9e6df")])
WATER = (0.49, 0.64, 0.74)

W, H, DPI = 2160, 2160, 200
PT = 72 / DPI  # points per pixel


def load_counties(fips):
    """County or regional district polygons, clipped to the shoreline. `fips` is a
    US state FIPS code, or "CA-" plus a Statistics Canada province code."""
    if fips.startswith("CA-"):
        path = os.path.join(HERE, "data", f"divisions_{fips}.json")
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            q = urllib.parse.urlencode(dict(where=f"PRUID='{fips[3:]}'", outFields="CDUID,CDNAME", outSR=4326,
                                            maxAllowableOffset=0.003, geometryPrecision=5, f="geojson"))
            with urllib.request.urlopen(STATCAN + q, timeout=100) as r:
                d = json.load(r)
            if not d.get("features"):
                raise SystemExit(f"no boundaries from Statistics Canada: {str(d)[:200]}")
            with open(path, "w") as f:
                json.dump(d, f)
        with open(path) as f:
            return [shape(c["geometry"]) for c in json.load(f)["features"]]
    if not os.path.exists(COUNTIES):
        os.makedirs(os.path.dirname(COUNTIES), exist_ok=True)
        with urllib.request.urlopen(COUNTIES_URL, timeout=60) as r:
            blob = r.read()
        with open(COUNTIES, "wb") as f:
            f.write(blob)
    with shapefile.Reader(COUNTIES) as r:
        return [shape(s.shape.__geo_interface__).buffer(0) for s in r.iterShapeRecords()
                if s.record["STATEFP"] == fips]


def merc(lon, lat):
    """Web Mercator as 0-1 world fractions, y down."""
    lat = np.radians(lat)
    return (np.asarray(lon) + 180) / 360, (1 - np.arcsinh(np.tan(lat)) / math.pi) / 2


def terrain(x0, x1, y0, y1, Z):
    """Elevation (m) mosaic covering the box, and its world-fraction extent."""
    cache = os.path.join(HERE, "data")
    os.makedirs(cache, exist_ok=True)
    n = 2 ** Z
    xs = range(int(x0 * n), int(x1 * n) + 1)
    ys = range(int(y0 * n), int(y1 * n) + 1)

    def get(xy):
        path = os.path.join(cache, f"{Z}_{xy[0]}_{xy[1]}.png")
        if not os.path.exists(path):
            with urllib.request.urlopen(TILES.format(z=Z, x=xy[0], y=xy[1]), timeout=30) as r:
                blob = r.read()
            with open(path, "wb") as f:
                f.write(blob)
        a = np.asarray(Image.open(path).convert("RGB"), float)
        return xy, a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

    z = np.zeros((len(ys) * 256, len(xs) * 256))
    with ThreadPoolExecutor(8) as pool:
        for (x, y), a in pool.map(get, [(x, y) for x in xs for y in ys]):
            r, c = (y - ys[0]) * 256, (x - xs[0]) * 256
            z[r:r + 256, c:c + 256] = a
    return z, (xs[0] / n, (xs[-1] + 1) / n, ys[0] / n, (ys[-1] + 1) / n)


def to_path(geom, tr):
    verts, codes = [], []
    for poly in getattr(geom, "geoms", [geom]):
        if poly.geom_type != "Polygon":
            continue
        for ring in [poly.exterior, *poly.interiors]:
            xy = np.column_stack(tr(*np.asarray(ring.coords).T[:2]))
            verts.append(xy)
            codes += [Path.MOVETO] + [Path.LINETO] * (len(xy) - 2) + [Path.CLOSEPOLY]
    return Path(np.vstack(verts), codes)


def card(ax, x, y, w, h, fc=CARD_FILL, ec=CARD_EDGE, r=26, **kw):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                       facecolor=fc, edgecolor=ec, linewidth=1.2, **kw)
    ax.add_patch(p)
    return p


def fit(ax, x, y, s, font, px, max_w, **kw):
    """Text at `px` pixels tall, shrunk only if wider than max_w."""
    t = ax.text(x, y, s, fontproperties=font, fontsize=px * PT, **kw)
    w = t.get_window_extent(ax.figure.canvas.get_renderer()).width
    if w > max_w:
        t.set_fontsize(px * PT * max_w / w)
    return t


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", help="extremes JSON (see README.md)")
    p.add_argument("-o", "--output", help="PNG path (default: output/<json name>.png)")
    args = p.parse_args()
    with open(args.data) as f:
        d = json.load(f)
    counties = load_counties(d["state"])
    if d.get("smooth"):  # drop islets and fine detail first, or smoothing takes minutes and gigabytes
        s = d["smooth"]
        counties = [unary_union([Polygon(g.exterior).simplify(s / 10).buffer(0)
                                 for g in getattr(c, "geoms", [c]) if g.area > s * s / 2]) for c in counties]
    state = unary_union(counties)
    line_w, inland = 1.3, None
    if d.get("smooth"):  # a fjord coast at this scale: close narrow inlets and gaps, drop islets
        state = state.buffer(s, quad_segs=3).buffer(-s, quad_segs=3).simplify(s / 5)
        state = unary_union([Polygon(g.exterior) for g in getattr(state, "geoms", [state]) if g.area > 2 * s])
        # Inland boundaries only: where a district meets another, not the coast.
        big = [[g for g in getattr(c, "geoms", [c]) if g.area > s / 2] for c in counties]
        near = [unary_union([g.buffer(s / 5, quad_segs=2) for g in c]) for c in big]
        inland = [g.exterior.intersection(unary_union([b for b in near[i + 1:] if b.intersects(g)]))
                  for i, c in enumerate(big[:-1]) for g in c]
        line_w = 0.9

    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI, facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    L, R = 70, W - 70

    # ---------- header ----------
    logo = plt.imread(LOGO_PATH)
    lh = 210
    lw = lh * logo.shape[1] / logo.shape[0]
    im = ax.imshow(logo, extent=(L, L + lw, 50 + lh, 50), interpolation="lanczos", aspect="auto")
    im.set_clip_path(card(ax, L, 50, lw, lh, fc="none", ec="none", r=30))
    tx = L + lw + 46
    ax.text(tx, 78, d.get("kicker", "YEAR IN REVIEW"), fontproperties=f_semi, fontsize=38 * PT,
            color=KICKER, va="center")
    fit(ax, tx, 156, d["title"], f_bold, 104, R - tx, color=INK, va="center")
    fit(ax, tx, 242, d["subtitle"], f_reg, 46, R - tx, color=INK_SECONDARY, va="center")

    # ---------- tiles ----------
    gap, top, th, head = 22, 290, 336, 66
    tw = (R - L - gap * (len(d["tiles"]) - 1)) / len(d["tiles"])
    values = []
    for i, t in enumerate(d["tiles"]):
        x, color = L + i * (tw + gap), KINDS[t["kind"]]
        cx = x + tw / 2
        body = card(ax, x, top, tw, th)
        band = ax.fill_between([x, x + tw], top, top + head, color=color, lw=0, zorder=2)
        band.set_clip_path(body)
        ax.text(cx, top + head / 2 + 2, t["kind"].upper(), fontproperties=f_bold, fontsize=40 * PT,
                color="white", ha="center", va="center", zorder=3)
        values.append(fit(ax, cx, top + 125, t["value"], f_bold, 94, tw - 36, color=color, ha="center", va="center"))
        fit(ax, cx, top + 205, t["place"], f_semi, 46, tw - 36, color=INK, ha="center", va="center")
        for k, s in enumerate(t["detail"]):
            fit(ax, cx, top + 254 + 43 * k, s, f_reg, 34, tw - 30, color=INK_SECONDARY,
                ha="center", va="center")

    for t in values:  # one size across the tiles
        t.set_fontsize(min(v.get_fontsize() for v in values))

    # ---------- map ----------
    bx0, bx1, by0, by1 = L + 10, R - 10, top + th + 28, 1862
    lo0, la0, lo1, la1 = state.bounds
    (mx0, mx1), (my1, my0) = merc(np.array([lo0, lo1]), np.array([la0, la1]))
    k = min((bx1 - bx0) / (mx1 - mx0), (by1 - by0) / (my1 - my0))
    ox = (bx0 + bx1) / 2 - k * (mx0 + mx1) / 2
    oy = (by0 + by1) / 2 - k * (my0 + my1) / 2

    def px(lon, lat):
        x, y = merc(lon, lat)
        return ox + k * x, oy + k * y

    zoom = 8 if lo1 - lo0 < 12 else 7
    cell = 40075017 / (256 * 2 ** zoom) * math.cos(math.radians((la0 + la1) / 2))
    z, (ex0, ex1, ey0, ey1) = terrain(mx0, mx1, my0, my1, zoom)
    shade = LightSource(315, 45).hillshade(z, vert_exag=2.2, dx=cell, dy=cell)
    rgb = TERRAIN(np.clip(z / 2600, 0, 1))[..., :3] * (0.45 + 0.68 * shade[..., None])
    rgb[z <= 0] = WATER
    outline = to_path(state, px)
    ax.add_patch(PathPatch(Path(outline.vertices + [10, 14], outline.codes), facecolor="black",
                           edgecolor="black", lw=3, alpha=0.18, zorder=3, joinstyle="round"))
    im = ax.imshow(np.clip(rgb, 0, 1), extent=(ox + k * ex0, ox + k * ex1, oy + k * ey1, oy + k * ey0),
                   interpolation="bicubic", aspect="auto", zorder=4)
    im.set_clip_path(PathPatch(outline, transform=ax.transData))
    for g in inland or []:
        for ln in getattr(g, "geoms", [g]):
            if ln.geom_type == "LineString":
                ax.plot(*px(*np.asarray(ln.coords).T[:2]), color="white", lw=0.6, alpha=0.55, zorder=5)
    for c in counties if inland is None else []:
        ax.add_patch(PathPatch(to_path(c, px), facecolor="none", edgecolor="white", lw=0.6,
                               alpha=0.55, zorder=5))
    ax.add_patch(PathPatch(outline, facecolor="none", edgecolor=INK, lw=line_w, joinstyle="round", zorder=6))

    # Labels -- the CLAUDE.md map label style, 1.15x for this canvas.
    S = 1.15
    boxes = []
    rend = fig.canvas.get_renderer()
    for e in d["labels"]:
        x, y = px(e["lon"], e["lat"])
        px0, py0 = x, y
        x, y = x + e.get("dx", 0), y + e.get("dy", 0)
        n = ax.text(x, y, f" {e['name']} ", fontproperties=f_semi, fontsize=12.5 * S, color="white",
                    ha="center", va="center", zorder=9,
                    path_effects=[pe.withStroke(linewidth=0.9 * S, foreground=(0, 0, 0, 0.85))],
                    bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                              alpha=0.50, edgecolor="none"))
        v = ax.text(x, y - 7 * S / PT, e["value"], fontproperties=f_bold, fontsize=20 * S, color="white",
                    ha="center", va="bottom", zorder=10,
                    path_effects=[pe.withStroke(linewidth=2.2 * S, foreground=(0, 0, 0, 0.9))])
        if e.get("leader"):  # moved well off its point: ring the point, tie it to the name box
            bb = n.get_window_extent(rend).padded(5)
            ux, uy = px0 - x, py0 - y
            f = min(bb.width / 2 / max(abs(ux), 1e-6), bb.height / 2 / max(abs(uy), 1e-6))
            ax.plot([x + ux * f, px0], [y + uy * f, py0], color="white", lw=2, zorder=7, solid_capstyle="butt",
                    path_effects=[pe.withStroke(linewidth=4.2, foreground=(0, 0, 0, 0.85))])
            ax.plot(px0, py0, "o", ms=8, mfc="white", mec="black", mew=1.4, zorder=8)
        for t in (n, v):
            b = t.get_window_extent(rend)
            for other, name in boxes:
                if name != e["name"] and b.overlaps(other):
                    print(f"WARNING: {e['name']} overlaps {name}")
            if b.x0 < 20 or b.x1 > W - 20:
                print(f"WARNING: {e['name']} runs off the image")
            boxes.append((b, e["name"]))

    # ---------- swing card and notes ----------
    card(ax, L, 1895, R - L, 120, fc=KICKER, ec=KICKER)
    a = ax.text(0, 1957, d["swing"], fontproperties=f_bold, fontsize=66 * PT, color="white", va="center")
    b = ax.text(0, 1959, d["swing_detail"], fontproperties=f_reg, fontsize=42 * PT, color="white", va="center")
    wa, wb = (t.get_window_extent(rend).width for t in (a, b))
    a.set_x((W - wa - wb - 44) / 2)
    b.set_x((W - wa - wb - 44) / 2 + wa + 44)
    for i, s in enumerate(d["notes"]):
        fit(ax, L, 2056 + 46 * i, s, f_reg, 32, R - L, color=INK_SECONDARY, va="center")

    out = args.output or os.path.join(HERE, "output", os.path.splitext(os.path.basename(args.data))[0] + ".png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fig.savefig(out, dpi=DPI, facecolor=BG)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
