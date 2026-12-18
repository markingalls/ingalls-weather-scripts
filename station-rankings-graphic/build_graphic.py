"""Ingalls Weather station rankings card (1920 x 1080): the top places for
one value -- coldest or warmest temperature, rain total, peak wind gust,
snow depth or snowfall -- from a small JSON file (see README.md).

Each row is a place name, a detail line (source, time), a thick bar shaded
through the metric's color table from the bar's start value to the place's
value, and the value on the right.
"""
import argparse
import json
import math
import os

import numpy as np
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"


def _font(name):
    path = os.path.join(FONT_DIR, f"Poppins-{name}.ttf")
    if not os.path.exists(path):
        raise SystemExit(f"missing {path} -- run ./setup.sh")
    return fm.FontProperties(fname=path)


f_bold, f_semi, f_reg = _font("Bold"), _font("SemiBold"), _font("Regular")

# ---------- palette (shared with hermiston-station-graphics) ----------
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
CARD_FILL = "#ffffff"
CARD_EDGE = "#d8d5cc"
ROW_RULE = "#eeebe4"
TRACK = "#ece9e1"
KICKER = "#164f29"  # forest green, the logo's pine tree

# ---------- color tables ----------
# Each is (value in the table's native unit, [R, G, B]), interpolated
# linearly in value, so the same color always means the same amount.

# Temperature, K: TEMP_COLOR_TABLE from columbia-basin-temps/build_map.py.
TEMP_TABLE_K = [
    (205.53962824635747, [20, 1, 11]), (220.54105933801642, [72, 2, 42]),
    (223.30970412365585, [114, 5, 69]), (226.07834890929527, [156, 7, 95]),
    (228.8469936949347, [190, 31, 133]), (231.61563848057412, [216, 33, 184]),
    (234.38428326621354, [224, 94, 226]), (237.15292805185297, [208, 143, 208]),
    (239.9215728374924, [198, 174, 206]), (242.71111221757047, [177, 149, 200]),
    (245.48274194527255, [153, 122, 186]), (248.25437167297463, [120, 90, 160]),
    (251.02600140067673, [95, 67, 136]), (253.7976311283788, [75, 44, 128]),
    (256.5692608560809, [52, 34, 130]), (259.2740222360249, [44, 54, 150]),
    (262.11252031148507, [62, 73, 174]), (264.88415003918715, [79, 90, 198]),
    (267.13811875987665, [90, 128, 206]), (269.1251668409579, [100, 165, 214]),
    (271.1122149220392, [94, 194, 212]), (273.0992630031204, [40, 142, 160]),
    (275.0863110842017, [24, 105, 120]), (279.0604072463642, [28, 108, 79]),
    (283.03450340852675, [39, 132, 85]), (286.97216346781227, [60, 150, 83]),
    (289.741977590991, [112, 172, 91]), (292.5117917141697, [159, 190, 91]),
    (295.2816058373485, [208, 200, 84]), (298.0514199605272, [204, 172, 70]),
    (300.8212340837059, [212, 146, 61]), (303.5910482068847, [218, 121, 35]),
    (306.3608623300634, [208, 90, 31]), (309.13067645324213, [216, 59, 32]),
    (311.9004905764209, [182, 32, 7]), (314.6703046995996, [142, 36, 19]),
    (317.44011882277835, [102, 23, 10]), (320.20993294595706, [142, 15, 54]),
    (322.9797470691358, [194, 50, 94]), (325.74956119231456, [216, 120, 149]),
    (332.71070543555834, [204, 16, 171]),
]

# Rain, inches: RAIN_RGB_COLORS from wm6-synoptic-maps/build_pnw_mslp_precip_map.py,
# with the stops stretched from 3-hour amounts to event/daily totals.
RAIN_TABLE_IN = list(zip(
    [0.0, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0],
    [[220, 240, 208], [196, 234, 178], [126, 204, 112], [52, 160, 72], [22, 112, 52],
     [244, 222, 64], [246, 152, 40], [218, 52, 40], [156, 22, 92]],
))

# Wind, m/s: WIND_COLOR_TABLE from rrfs-wind-cross-section/build_chart.py.
WIND_TABLE_MS = [
    (0, [101, 99, 99]), (3.0023985091248635, [89, 89, 89]),
    (6.004797018249727, [167, 157, 81]), (9.00719552737459, [124, 105, 39]),
    (14.763362259768375, [86, 69, 13]), (15.645832230884011, [185, 140, 44]),
    (24.549356223175963, [225, 24, 33]), (32.13733905579399, [137, 33, 33]),
    (33.922746781115876, [62, 0, 71]), (44.77275228348189, [165, 71, 179]),
    (66.86709040243753, [225, 209, 227]), (89.29880316110201, [187, 199, 118]),
    (134.10713340757724, [223, 251, 68]),
]

# Snow, inches: DEPTH_COLORS from i84-snow-depth-map/build_map.py, each
# color placed at its bin's lower edge (smooth here rather than stepped).
SNOW_TABLE_IN = list(zip(
    [0, 1, 2, 3, 4, 6, 8, 12, 18, 24, 36, 48],
    [[212, 234, 246], [169, 209, 238], [124, 179, 227], [79, 146, 210], [47, 111, 189],
     [42, 76, 158], [74, 55, 150], [122, 47, 152], [170, 47, 147], [216, 65, 143],
     [239, 122, 122], [246, 178, 107]],
))

# metric -> kicker, table, {unit: (to-table-unit fn, value suffix, decimals)}, default unit, default order
METRICS = {
    "temperature": dict(
        kicker="TEMPERATURE", table=TEMP_TABLE_K, default_unit="F", default_order="desc",
        units={"F": (lambda v: (v - 32) * 5 / 9 + 273.15, "°", 0),
               "C": (lambda v: v + 273.15, "°C", 1)}),
    "rain": dict(
        kicker="RAINFALL", table=RAIN_TABLE_IN, default_unit="in", default_order="desc",
        units={"in": (lambda v: v, '"', 2), "mm": (lambda v: v / 25.4, " mm", 0)}),
    "wind_gust": dict(
        kicker="WIND GUSTS", table=WIND_TABLE_MS, default_unit="mph", default_order="desc",
        units={"mph": (lambda v: v / 2.23694, " mph", 0), "km/h": (lambda v: v / 3.6, " km/h", 0),
               "kt": (lambda v: v / 1.94384, " kt", 0)}),
    "snow_depth": dict(
        kicker="SNOW DEPTH", table=SNOW_TABLE_IN, default_unit="in", default_order="desc",
        units={"in": (lambda v: v, '"', 0), "cm": (lambda v: v / 2.54, " cm", 0)}),
    "snowfall": dict(
        kicker="SNOWFALL", table=SNOW_TABLE_IN, default_unit="in", default_order="desc",
        units={"in": (lambda v: v, '"', 1), "cm": (lambda v: v / 2.54, " cm", 0)}),
}

MAX_ROWS_PER_COLUMN = 5  # 132 px rows; a sixth would crowd them


def table_rgb(table, x):
    """Linear interpolation of an (x, RGB) table, 0-1 floats; x can be an array."""
    xs = [p[0] for p in table]
    return np.stack([np.interp(x, xs, [p[1][i] for p in table]) for i in range(3)], axis=-1) / 255


def readable(rgb):
    """Darken a light table color until it reads on the white card."""
    rgb = np.asarray(rgb, float)
    for _ in range(20):
        lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        if lum <= 0.42:
            break
        rgb = rgb * 0.88
    return tuple(rgb)


def fmt(v, suffix, decimals):
    s = f"{abs(v):.{decimals}f}"
    return ("−" if v < 0 and float(s) != 0 else "") + s + suffix


def nice_step(span):
    for step in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100):
        if span / step <= 8:
            return step
    return 200


def auto_scale(metric, values, order):
    """(start, end): the bar's left (start) and full-track right (end) values."""
    lo, hi = min(values), max(values)
    if metric != "temperature":
        step = nice_step(hi)
        return 0.0, math.ceil(hi * 1.04 / step) * step or step
    # Temperature: start a bit past the least extreme value so the shortest
    # bar still shows, end just past the most extreme one.
    span = max(hi - lo, 5)
    step = 5 if span <= 30 else 10
    if order == "asc":   # coldest first: warm on the left, cold on the right
        return math.ceil((hi + span) / step) * step, math.floor((lo - 0.05 * span) / step) * step
    return math.floor((lo - span) / step) * step, math.ceil((hi + 0.05 * span) / step) * step


def competition_ranks(values):
    ranks, prev = [], None
    for i, v in enumerate(values):
        ranks.append(ranks[-1] if prev is not None and v == prev else i + 1)
        prev = v
    return ranks


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data", help="rankings JSON (see README.md)")
    p.add_argument("-o", "--output", help="PNG path (default: output/<json name>.png)")
    return p.parse_args()


def main():
    args = parse_args()
    with open(args.data) as f:
        d = json.load(f)

    metric = d.get("metric", "temperature")
    if metric not in METRICS:
        raise SystemExit(f"unknown metric {metric!r}; use one of {', '.join(METRICS)}")
    m = METRICS[metric]
    unit = d.get("units", m["default_unit"])
    if unit not in m["units"]:
        raise SystemExit(f"unknown units {unit!r} for {metric}; use one of {', '.join(m['units'])}")
    to_table, suffix, decimals = m["units"][unit]
    decimals = d.get("decimals", decimals)
    order = d.get("order", m["default_order"])

    entries = [e for e in d["entries"] if e.get("value") is not None]
    entries.sort(key=lambda e: e["value"], reverse=(order == "desc"))
    limit = d.get("limit", 2 * MAX_ROWS_PER_COLUMN)
    entries = entries[:min(limit, 2 * MAX_ROWS_PER_COLUMN)]
    if not entries:
        raise SystemExit("no entries with a value")
    values = [round(e["value"], decimals) for e in entries]
    ranks = competition_ranks(values)

    start, end = d.get("scale") or auto_scale(metric, values, order)

    # ---------- figure: 1920 x 1080, pixel coordinates, y down ----------
    W, H = 1920, 1080
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    LEFT, RIGHT = 100, W - 100

    # ---------- header: logo, kicker, title, subtitle ----------
    tx = LEFT
    if os.path.exists(LOGO_PATH):
        logo = plt.imread(LOGO_PATH)
        LOGO_TOP, LOGO_H = 50, 180
        lw = LOGO_H * logo.shape[1] / logo.shape[0]
        logo_im = ax.imshow(logo, extent=(LEFT, LEFT + lw, LOGO_TOP + LOGO_H, LOGO_TOP),
                            zorder=5, interpolation="lanczos")
        logo_clip = FancyBboxPatch((LEFT, LOGO_TOP), lw, LOGO_H, facecolor="none", edgecolor="none",
                                   boxstyle="round,pad=0,rounding_size=22")
        ax.add_patch(logo_clip)
        logo_im.set_clip_path(logo_clip)
        tx = LEFT + lw + 34
    else:
        print(f"NOTE: no logo at {LOGO_PATH} -- skipping it.")
    ax.text(tx, 86, d.get("kicker", m["kicker"]).upper(), fontproperties=f_semi,
            fontsize=17, color=KICKER, va="center")
    ax.text(tx, 146, d["title"], fontproperties=f_bold, fontsize=46, color=INK, va="center")
    if d.get("subtitle"):
        ax.text(tx, 204, d["subtitle"], fontproperties=f_reg, fontsize=17,
                color=INK_SECONDARY, va="center")

    # ---------- cards ----------
    n = len(entries)
    cols = 1 if n <= 5 else 2
    rows = math.ceil(n / cols)
    CARD_TOP, CARD_BOT, GAP, PAD_X = 268, 968, 40, 44
    col_w = (RIGHT - LEFT - GAP * (cols - 1)) / cols
    ROW_CONTENT_H = 132  # name, detail and bar
    row_h = (CARD_BOT - CARD_TOP - 40) / rows  # rows spread to fill the card
    used_h = CARD_BOT - CARD_TOP
    BAR_LW = 26

    for c in range(cols):
        cx0 = LEFT + c * (col_w + GAP)
        ax.add_patch(FancyBboxPatch((cx0, CARD_TOP), col_w, used_h,
                                    boxstyle="round,pad=0,rounding_size=22",
                                    facecolor=CARD_FILL, edgecolor=CARD_EDGE, linewidth=1.4, zorder=1))
        x0 = cx0 + PAD_X
        x_val = cx0 + col_w - PAD_X
        nx = x0 + 56 if n >= 10 else x0 + 44
        for r in range(rows):
            i = c * rows + r
            if i >= n:
                break
            e, v = entries[i], values[i]
            y_rule = CARD_TOP + 20 + row_h * r
            y = y_rule + (row_h - ROW_CONTENT_H) / 2  # center the row's content
            if r:
                ax.plot([x0, x_val], [y_rule, y_rule], color=ROW_RULE, lw=1.2, zorder=2)
            ax.text(x0, y + 34, str(ranks[i]), fontproperties=f_bold, fontsize=21,
                    color=INK_SECONDARY, va="center")
            ax.text(nx, y + 34, e["name"], fontproperties=f_semi, fontsize=21, color=INK, va="center")
            detail = e.get("detail") or " · ".join(str(e[k]) for k in ("source", "time") if e.get(k))
            if detail:
                ax.text(nx, y + 66, detail, fontproperties=f_reg, fontsize=13.5,
                        color=INK_SECONDARY, va="center")

            # Value on the right; the bar track ends far enough left to clear it.
            label = fmt(v, suffix, decimals)
            ax.text(x_val, y + 105, label, fontproperties=f_bold, fontsize=30,
                              color=readable(table_rgb(m["table"], to_table(v))),
                              ha="right", va="center", zorder=4)
            by = y + 104
            bar_x1 = x_val - 210
            track_w = bar_x1 - nx
            ax.add_patch(FancyBboxPatch((nx, by - BAR_LW / 2), track_w, BAR_LW,
                                        boxstyle=f"round,pad=0,rounding_size={BAR_LW / 2}",
                                        facecolor=TRACK, edgecolor="none", zorder=2))
            frac = min(max((v - start) / (end - start), 0), 1)
            bw = max(track_w * frac, BAR_LW)  # always at least a dot
            ramp = to_table(np.linspace(start, start + (end - start) * frac, 400))
            clip = FancyBboxPatch((nx, by - BAR_LW / 2), bw, BAR_LW,
                                  boxstyle=f"round,pad=0,rounding_size={BAR_LW / 2}",
                                  facecolor="none", edgecolor="none")
            ax.add_patch(clip)
            im = ax.imshow(table_rgb(m["table"], ramp)[None, :, :], aspect="auto",
                           extent=(nx, nx + bw, by + BAR_LW / 2, by - BAR_LW / 2),
                           zorder=3, interpolation="bilinear")
            im.set_clip_path(clip)

    # ---------- footer ----------
    ax.text(LEFT, 1016, d.get("footer", "Ingalls Weather"), fontproperties=f_reg,
            fontsize=13.5, color=INK_SECONDARY, va="center")
    scale_note = d.get("scale_note", f"Bar: {fmt(start, suffix, 0)} (left) to {fmt(end, suffix, 0)} (right)")
    if scale_note:
        ax.text(RIGHT, 1016, scale_note, fontproperties=f_reg, fontsize=13.5,
                color=INK_SECONDARY, va="center", ha="right")

    out = args.output or os.path.join(
        HERE, "output", os.path.splitext(os.path.basename(args.data))[0] + ".png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fig.savefig(out, dpi=100, facecolor=BG)
    print(f"saved {out} ({n} places, {metric}, {unit}, bar {start:g} to {end:g})")


if __name__ == "__main__":
    main()
