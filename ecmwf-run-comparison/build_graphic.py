"""
Side-by-side comparison of successive ECMWF runs for one valid time, built
from SatelliteWx precipitation-type screenshots.

Each input is a SatelliteWx "ECMWF PRECIP TYPE" PNG named like
    IFS_prcp_type_mslp_ctr_tmp_850_ctr_YYYYMMDD_HH00_fNNN.png
The init time and lead are read from the filename, the valid time is
init + lead, and every panel gets the exact same crop (CROP_BOX) so the
runs line up. Panels run oldest -> newest, left to right.

The crop removes SatelliteWx's header, watermark and colorbar, so the
graphic credits SatelliteWx (and ECMWF's CC BY 4.0 notice) in the footer
and redraws a small precip-type key.

Usage:
    python build_graphic.py [input_dir] [--title ...] [--out ...]
"""
import argparse
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from PIL import Image

HERE = Path(__file__).resolve().parent
ASSETS_DIR = HERE.parent / "assets"
LOGO_FILE = ASSETS_DIR / "ingalls_weather_logo.png"

FONT_DIR = Path("/usr/share/fonts/truetype/google-fonts")
f_reg = fm.FontProperties(fname=FONT_DIR / "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR / "Poppins-Medium.ttf")
f_sb = fm.FontProperties(fname=FONT_DIR / "Poppins-SemiBold.ttf")

# Same crop on every panel, in source-image pixels (left, top, right, bottom).
# Centered on the Tri-Cities (~785, 414 in the 1368x845 SatelliteWx frame):
# Yakima, The Dalles, Boardman, Spokane, Lewiston, La Grande, Bend in view,
# with edges chosen so no town label is cut in half.
CROP_BOX = (598, 282, 1052, 626)

PT = ZoneInfo("America/Los_Angeles")
NAME_RE = re.compile(r"_(\d{8})_(\d{2})00_f(\d{3})\.png$")

BG = "#f7f6f2"
INK = "#2b2a26"
INK2 = "#5a584f"
INK3 = "#8a887e"

# Approximate SatelliteWx precip-type colors (mid-intensity) for the key.
KEY = [("Rain", "#4fb35a"), ("Snow", "#5b7fd9"), ("Sleet", "#b97a4e"), ("Freezing rain", "#d65aa6")]


def parse_run(path):
    m = NAME_RE.search(path.name)
    if not m:
        raise SystemExit(f"Can't read init/lead from filename: {path.name}")
    init = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H").replace(tzinfo=timezone.utc)
    return init, int(m.group(3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_dir", nargs="?", default=HERE / "input", type=Path)
    ap.add_argument("--title", default="Tri-Cities snow? Possible, but too soon to be sure")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    runs = sorted((parse_run(p) + (p,) for p in args.input_dir.glob("IFS_*.png")), key=lambda r: r[0])
    if not runs:
        raise SystemExit(f"No IFS_*.png files in {args.input_dir}")
    valids = {init + timedelta(hours=lead) for init, lead, _ in runs}
    if len(valids) != 1:
        raise SystemExit(f"Inputs are not all for one valid time: {sorted(valids)}")
    valid_pt = valids.pop().astimezone(PT)

    n = len(runs)
    cw, ch = CROP_BOX[2] - CROP_BOX[0], CROP_BOX[3] - CROP_BOX[1]

    # Geometry (inches)
    margin, gap = 0.60, 0.40
    fig_w = 10.5
    panel_w = (fig_w - 2 * margin - (n - 1) * gap) / n
    panel_h = panel_w * ch / cw
    top_h, cap_h, foot_h = 1.55, 0.55, 1.25
    fig_h = top_h + panel_h + cap_h + foot_h
    dpi = 200

    fig = plt.figure(figsize=(fig_w, fig_h), dpi=dpi)
    fig.patch.set_facecolor(BG)

    panel_bottom = foot_h + cap_h
    for i, (init, lead, path) in enumerate(runs):
        img = Image.open(path).convert("RGB").crop(CROP_BOX)
        x0 = margin + i * (panel_w + gap)
        ax = fig.add_axes([x0 / fig_w, panel_bottom / fig_h, panel_w / fig_w, panel_h / fig_h])
        ax.imshow(img, interpolation="lanczos")
        ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values():
            s.set_edgecolor("#3a3a36"); s.set_linewidth(1.0)
        fig.text((x0 + panel_w / 2) / fig_w, (panel_bottom - 0.12) / fig_h,
                 f"ECMWF Init: {init:%Y-%m-%d %H}z", fontproperties=f_sb, fontsize=11.5,
                 color=INK, ha="center", va="top")

    # Title & subtitle
    fig.text(margin / fig_w, 1 - 0.30 / fig_h, args.title, fontproperties=f_reg, fontsize=22,
             color=INK, ha="left", va="top")
    fig.text(margin / fig_w, 1 - 0.86 / fig_h, f"Valid time {valid_pt:%Y-%m-%d %H:%M} PT",
             fontproperties=f_reg, fontsize=13, color=INK2, ha="left", va="top")

    # Precip-type key, centered in the footer
    kax = fig.add_axes([0, 0, 1, foot_h / fig_h])
    kax.set_xlim(0, fig_w); kax.set_ylim(0, foot_h); kax.axis("off")
    sw, item_gap = 0.32, 0.38
    widths = [sw + 0.10 + len(lbl) * 0.085 for lbl, _ in KEY]
    lead_w = 1.30
    total = lead_w + sum(widths) + item_gap * (len(KEY) - 1)
    x = fig_w / 2 - total / 2
    ky = 0.88
    kax.text(x, ky, "Precip type:", fontproperties=f_med, fontsize=11, color=INK2, ha="left", va="center")
    x += lead_w
    for (lbl, col), w in zip(KEY, widths):
        kax.add_patch(FancyBboxPatch((x, ky - 0.09), sw, 0.18, boxstyle="round,pad=0,rounding_size=0.04",
                                     facecolor=col, edgecolor="none"))
        kax.text(x + sw + 0.10, ky, lbl, fontproperties=f_reg, fontsize=11, color=INK2, ha="left", va="center")
        x += w + item_gap

    kax.text(fig_w / 2, 0.57, "Contours: sea-level pressure (black, hPa) and 850 hPa temperature "
             "(blue ≤ 0 °C, red > 0 °C)", fontproperties=f_reg, fontsize=9, color=INK2,
             ha="center", va="center")
    kax.text(fig_w / 2, 0.30, "Maps: SatelliteWx (satellitewx.com)  •  Based on data and products of "
             "ECMWF (ecmwf.int), CC BY 4.0, modified  •  Ingalls Weather",
             fontproperties=f_reg, fontsize=8.5, color=INK3, ha="center", va="center")

    out = args.out or HERE / "output" / f"ecmwf_runs_valid_{valid_pt:%Y%m%d_%H%M}PT.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=BG, dpi=dpi)
    plt.close(fig)

    # Logo, top-right in the title band
    if LOGO_FILE.exists():
        base = Image.open(out).convert("RGB")
        bw, bh = base.size
        logo = Image.open(LOGO_FILE).convert("RGB")
        lh = int(0.95 * dpi)
        logo = logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS)
        pad = int(0.25 * dpi)
        base.paste(logo, (bw - int(margin * dpi) - logo.width, pad))
        base.save(out)
    else:
        print(f"NOTE: logo not found at {LOGO_FILE}, skipping.")

    print(f"Valid {valid_pt:%Y-%m-%d %H:%M} PT; panels: "
          + ", ".join(f"{i:%Y-%m-%d %H}z F{l:03d}" for i, l, _ in runs))
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
