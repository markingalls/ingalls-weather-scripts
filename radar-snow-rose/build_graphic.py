"""Ingalls Weather radar snow level rose (1080 x 1080): snow level and
freezing level in eight 45-degree sectors around one radar, as estimated by
the radar-snow skill from dual-pol correlation coefficient. Reads a small
JSON file (see README.md).

Each wedge shows F (freezing level) above S (snow level) in ft MSL and is
shaded by confidence: clean, low confidence, or no usable data.
"""
import argparse
import json
import math
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import Circle, FancyBboxPatch, Wedge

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

# ---------- palette (shared with station-rankings-graphic) ----------
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
CARD_EDGE = "#d8d5cc"
KICKER = "#164f29"  # forest green, the logo's pine tree

# status -> (wedge fill, text color, legend label)
STATUS = {
    "clean": ("#dcebd8", "#1f5a2e", "Clean"),
    "low": ("#f9eacb", "#80530d", "Low confidence"),
    "none": ("#e7e5df", "#6b6a63", "No usable data"),
}
STATUS_ALIASES = {"teal": "clean", "green": "clean", "amber": "low", "low confidence": "low",
                  "gray": "none", "grey": "none", "no data": "none"}

SECTOR_NAMES = ["N–NE", "NE–E", "E–SE", "SE–S", "S–SW", "SW–W", "W–NW", "NW–N"]


def fmt_height(v):
    """4800 -> '4,800'; '<=2700' -> '≤2,700'; '>= 4400' -> '≥4,400'; other text as is."""
    if v is None:
        return "no data"
    if isinstance(v, (int, float)):
        return f"{int(round(v / 100.0) * 100):,}"
    s = str(v).strip()
    m = re.fullmatch(r"(<=|>=|≤|≥|<|>)?\s*([\d,]+)", s)
    if not m:
        return s
    sign = {"<=": "≤", "<": "≤", ">=": "≥", ">": "≥"}.get(m.group(1), m.group(1) or "")
    return sign + fmt_height(float(m.group(2).replace(",", "")))


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data", help="rose JSON (see README.md)")
    p.add_argument("-o", "--output", help="PNG path (default: output/<json name>.png)")
    return p.parse_args()


def main():
    args = parse_args()
    with open(args.data) as f:
        d = json.load(f)
    sectors = d["sectors"]
    if len(sectors) != 8:
        raise SystemExit(f"need 8 sectors clockwise from north (0-45 first), got {len(sectors)}")
    for i, s in enumerate(sectors):
        st = str(s.get("status", "clean")).lower()
        st = STATUS_ALIASES.get(st, st)
        if st not in STATUS:
            raise SystemExit(f"sector {i}: unknown status {s.get('status')!r}; use clean, low or none")
        s["status"] = st

    # ---------- figure: 1080 x 1080, pixel coordinates, y down ----------
    W = H = 1080
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.set_aspect("equal")
    ax.axis("off")
    LEFT, RIGHT = 60, W - 60

    # ---------- header: logo, kicker, title, subtitle ----------
    tx = LEFT
    if os.path.exists(LOGO_PATH):
        logo = plt.imread(LOGO_PATH)
        LOGO_TOP, LOGO_H = 44, 132
        lw = LOGO_H * logo.shape[1] / logo.shape[0]
        logo_im = ax.imshow(logo, extent=(LEFT, LEFT + lw, LOGO_TOP + LOGO_H, LOGO_TOP),
                            zorder=5, interpolation="lanczos")
        logo_clip = FancyBboxPatch((LEFT, LOGO_TOP), lw, LOGO_H, facecolor="none", edgecolor="none",
                                   boxstyle="round,pad=0,rounding_size=18")
        ax.add_patch(logo_clip)
        logo_im.set_clip_path(logo_clip)
        tx = LEFT + lw + 26
    else:
        print(f"NOTE: no logo at {LOGO_PATH} -- skipping it.")
    site = d["site"].upper()
    kicker = d.get("kicker", site + (f" · {d['place'].upper()}" if d.get("place") else ""))
    ax.text(tx, 70, kicker, fontproperties=f_semi, fontsize=13, color=KICKER, va="center")
    ax.text(tx, 112, d.get("title", "Radar derived snow & freezing levels"), fontproperties=f_bold,
            fontsize=28, color=INK, va="center")
    subtitle = d.get("subtitle") or " · ".join(x for x in (d.get("date"), d.get("time")) if x)
    if subtitle:
        ax.text(tx, 154, subtitle, fontproperties=f_reg, fontsize=14,
                color=INK_SECONDARY, va="center")

    # ---------- rose ----------
    CX, CY, R_OUT, R_IN = W / 2, 578, 335, 92
    ax.add_patch(Circle((CX, CY), R_OUT + 6, facecolor="white", edgecolor=CARD_EDGE,
                        linewidth=1.4, zorder=1))
    for i, s in enumerate(sectors):
        fill, ink, _ = STATUS[s["status"]]
        # Bearing b (clockwise from N) -> matplotlib angle with y flipped: theta = b - 90.
        ax.add_patch(Wedge((CX, CY), R_OUT, 45 * i - 90, 45 * (i + 1) - 90, width=R_OUT - R_IN,
                           facecolor=fill, edgecolor="white", linewidth=5, zorder=2))
        b = math.radians(45 * i + 22.5)
        r_txt = 0.555 * (R_OUT + R_IN) + 10
        x, y = CX + r_txt * math.sin(b), CY - r_txt * math.cos(b)
        if s.get("flag"):
            words = str(s["flag"]).split(" ", 1) if len(str(s["flag"])) > 9 else [str(s["flag"])]
            for k, w in enumerate(words):
                ax.text(x, y + (k - (len(words) - 1) / 2) * 34, w, fontproperties=f_semi,
                        fontsize=21, color=ink, ha="center", va="center", zorder=3)
            continue
        for dy, letter, key in ((-24, "F", "f"), (24, "S", "s")):
            val = fmt_height(s.get(key))
            numeric = bool(re.match(r"[≤≥]?\d", val))
            ax.text(x, y + dy, f"{letter} {val}", fontproperties=(f_bold if key == "f" else f_reg) if numeric else f_semi,
                    fontsize=25 if numeric else 19, color=ink, ha="center", va="center", zorder=3)

    # center: site and scan time
    ax.add_patch(Circle((CX, CY), R_IN - 4, facecolor="white", edgecolor=CARD_EDGE,
                        linewidth=1.4, zorder=3))
    ax.text(CX, CY - 15, site, fontproperties=f_bold, fontsize=25, color=INK,
            ha="center", va="center", zorder=4)
    if d.get("time"):
        ax.text(CX, CY + 22, d["time"], fontproperties=f_reg, fontsize=15, color=INK_SECONDARY,
                ha="center", va="center", zorder=4)

    # compass letters
    for letter, b in (("N", 0), ("E", 90), ("S", 180), ("W", 270)):
        r = R_OUT + 34
        ax.text(CX + r * math.sin(math.radians(b)), CY - r * math.cos(math.radians(b)), letter,
                fontproperties=f_bold, fontsize=19, color=INK_SECONDARY,
                ha="center", va="center")

    # ---------- legend + caption ----------
    used = [k for k in STATUS if any(s["status"] == k for s in sectors)]
    sw, gap = 26, 44
    widths = [sw + 12 + 10.4 * len(STATUS[k][2]) for k in used]
    x = CX - (sum(widths) + gap * (len(used) - 1)) / 2
    LY = 990
    for k, w in zip(used, widths):
        fill, ink, label = STATUS[k]
        ax.add_patch(FancyBboxPatch((x, LY - sw / 2), sw, sw, boxstyle="round,pad=0,rounding_size=6",
                                    facecolor=fill, edgecolor=ink, linewidth=1.0))
        ax.text(x + sw + 12, LY, label, fontproperties=f_semi, fontsize=14, color=INK, va="center")
        x += w + gap

    ax.text(LEFT, 1040, d.get("footer", "NEXRAD dual-pol correlation coefficient"),
            fontproperties=f_reg, fontsize=12, color=INK_SECONDARY, va="center")
    ax.text(RIGHT, 1040, d.get("caption", "F freezing level · S snow level · ft MSL"),
            fontproperties=f_reg, fontsize=12, color=INK_SECONDARY, va="center", ha="right")

    out = args.output or os.path.join(
        HERE, "output", os.path.splitext(os.path.basename(args.data))[0] + ".png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fig.savefig(out, dpi=100, facecolor=BG)
    print(f"saved {out} ({site}, {', '.join(f'{SECTOR_NAMES[i]} {s['status']}' for i, s in enumerate(sectors))})")


if __name__ == "__main__":
    main()
