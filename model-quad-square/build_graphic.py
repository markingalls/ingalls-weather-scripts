"""
Square (1:1) posting graphic from a SatelliteWx four-model "quad" screenshot.

SatelliteWx quads are wide (about 2.1:1): four maps in a 2x2 grid, each with
a dark header bar (model, init, valid, lead) and a colorbar on its right
edge. This script finds the four maps, removes the headers and colorbars, and
lays the maps out 2x2 on a square canvas in the house style: title and
subtitle on top, a caption under each map (model, init, lead), and a footer
with a redrawn precip-type key, a contour note and the credits (SatelliteWx,
plus ECMWF's CC BY 4.0 notice and ECCC for the Canadian models).

The models' init times differ and are not all in the filename, so each run
is described by a small JSON file (see input/example_*.json):

    {
      "image": "quad_....png",            # relative to the JSON file
      "title": "Headline",
      "valid": "2026-12-20T15:00Z",
      "panels": [                         # top-left, top-right, bottom-left, bottom-right
        {"model": "ECMWF", "init": "2026-12-18T00Z", "t850": false},
        ...
      ]
    }

"t850": true marks panels that also carry 850 hPa temperature contours.

Usage:
    python build_graphic.py input/your_run.json [--out ...] [--size 2160]
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ASSETS_DIR = HERE.parent / "assets"
LOGO_FILE = ASSETS_DIR / "ingalls_weather_logo.png"

FONT_DIR = Path("/usr/share/fonts/truetype/google-fonts")
f_reg = fm.FontProperties(fname=FONT_DIR / "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR / "Poppins-Medium.ttf")
f_sb = fm.FontProperties(fname=FONT_DIR / "Poppins-SemiBold.ttf")

PT = ZoneInfo("America/Los_Angeles")

BG = "#f7f6f2"
INK = "#2b2a26"
INK2 = "#5a584f"
INK3 = "#8a887e"

# Approximate SatelliteWx precip-type colors (mid-intensity) for the key.
KEY = [("Rain", "#4fb35a"), ("Snow", "#5b7fd9"), ("Sleet", "#b97a4e"), ("Freezing rain", "#d65aa6")]

# The colorbar starts ~94.4% of the way across each panel (774 of 817 px in
# the 1638x768 quad). Cut just left of it.
COLORBAR_FRAC = 0.940
# Default east-west trim, as fractions of each panel's full width (colorbar
# included). The full maps run from well out in the Pacific to western
# Montana; this keeps a strip of ocean, all of Washington and Oregon and the
# Idaho panhandle, and the ECMWF/ECCC notices along the bottom. North-south
# is never trimmed. Override per run with "crop_x": [left, right].
CROP_X = (0.159, 0.790)

# The satellitewx.com badge sits in the bottom-left map's lower-left corner
# (fractions of panel width / map height). A left trim cuts into it, so it
# is lifted out first and pasted back into the trimmed map's corner.
BADGE = (0.007, 0.868, 0.196, 0.983)

CANADIAN = {"RDPS", "HRDPS", "GDPS", "GEM", "CMC"}


def parse_utc(s):
    s = s.strip().upper().rstrip("Z")
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    raise SystemExit(f"Can't read time {s!r}; use e.g. 2026-12-20T15:00Z")


def runs(mask):
    """Contiguous True runs in a 1-D mask, joining gaps of up to 10 px."""
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    out, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - prev > 10:
            out.append((start, prev))
            start = i
        prev = i
    out.append((start, prev))
    return out


def find_maps(img, crop_x=CROP_X):
    """Return the four map boxes (l, t, r, b), TL, TR, BL, BR, and the
    bottom-left panel's untrimmed box (for the badge)."""
    a = np.asarray(img).astype(int)
    h, w, _ = a.shape
    dark = a.sum(2) < 120

    # Vertical divider: dark columns in the middle third.
    cols = dark.mean(0) > 0.3
    cols[: w // 3] = False
    cols[2 * w // 3:] = False
    div = runs(cols)
    if not div:
        raise SystemExit("Couldn't find the divider between left and right maps.")
    dl, dr = min(div, key=lambda r: abs((r[0] + r[1]) / 2 - w / 2))
    halves = [(0, dl), (dr + 1, w)]

    # Header bars: thick bands of dark rows (thin ones are map lines).
    heads = [r for r in runs(dark[:, :dl].mean(1) > 0.6) if r[1] - r[0] >= 15]
    if len(heads) != 2:
        raise SystemExit(f"Expected 2 header bars, found {len(heads)}: {heads}")
    rows = [(heads[0][1] + 1, heads[1][0]), (heads[1][1] + 1, h)]

    lf, rf = crop_x
    if not 0 <= lf < rf <= COLORBAR_FRAC:
        raise SystemExit(f"crop_x must satisfy 0 <= left < right <= {COLORBAR_FRAC}")
    boxes = []
    for t, b in rows:
        for l, r in halves:
            boxes.append((int(l + (r - l) * lf), int(t), int(l + (r - l) * rf), int(b)))
    bl_full = (int(halves[0][0]), int(rows[1][0]), int(halves[0][1]), int(rows[1][1]))
    return boxes, bl_full


def badge_patch(img, bl_full):
    """Cut the satellitewx.com badge out of the untrimmed bottom-left panel,
    with a rounded-corner mask so the old background doesn't show."""
    l, t, r, b = bl_full
    pw, ph = r - l, b - t
    box = (l + round(BADGE[0] * pw), t + round(BADGE[1] * ph),
           l + round(BADGE[2] * pw), t + round(BADGE[3] * ph))
    patch = img.crop(box)
    mask = Image.new("L", patch.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, patch.width - 1, patch.height - 1),
                                           radius=max(3, patch.height // 4), fill=255)
    inset = (box[0] - l, box[3] - b)  # left inset, bottom inset (negative)
    return patch, mask, inset, box


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--size", type=int, default=2160, help="output width = height, px")
    args = ap.parse_args()

    cfg = json.loads(args.config.read_text())
    img_path = (args.config.parent / cfg["image"]).resolve()
    img = Image.open(img_path).convert("RGB")
    panels = cfg["panels"]
    if len(panels) != 4:
        raise SystemExit("'panels' needs four entries: TL, TR, BL, BR.")
    valid = parse_utc(cfg["valid"])
    valid_pt = valid.astimezone(PT)

    boxes, bl_full = find_maps(img, tuple(cfg.get("crop_x", CROP_X)))
    crops = [img.crop(b) for b in boxes]
    if boxes[2][0] > bl_full[0]:  # left trim cuts the badge: put it back
        patch, mask, (ix, iy), bbox = badge_patch(img, bl_full)
        bl = crops[2]
        y = bl.height + iy - patch.height
        # The trim leaves a sliver of the old badge at the left edge: cover
        # it with the map just right of the badge, then paste the badge.
        sliver = bbox[2] - boxes[2][0]
        if sliver > 0:
            fill = img.crop((bbox[2] + 2, bbox[1], bbox[2] + 2 + sliver, bbox[3]))
            bl.paste(fill, (0, y))
        bl.paste(patch, (ix, y), mask)
    cw = boxes[0][2] - boxes[0][0]
    ch = boxes[0][3] - boxes[0][1]

    # Geometry (inches, square)
    S, dpi = 10.8, args.size / 10.8
    margin, gap_x = 0.45, 0.22
    panel_w = (S - 2 * margin - gap_x) / 2
    panel_h = panel_w * ch / cw
    top_h, cap_h, row_gap, foot_h = 1.75, 0.46, 0.18, 1.35
    grid_h = 2 * (panel_h + cap_h) + row_gap
    # Spread any spare height evenly above and below the grid.
    spare = S - top_h - grid_h - foot_h
    pad = max(spare, 0) / 2

    fig = plt.figure(figsize=(S, S), dpi=dpi)
    fig.patch.set_facecolor(BG)

    grid_top = S - top_h - pad
    for i, (crop, p) in enumerate(zip(crops, panels)):
        row, col = divmod(i, 2)
        x0 = margin + col * (panel_w + gap_x)
        y_top = grid_top - row * (panel_h + cap_h + row_gap)
        y0 = y_top - cap_h - panel_h
        ax = fig.add_axes([x0 / S, y0 / S, panel_w / S, panel_h / S])
        ax.imshow(crop, interpolation="lanczos")
        ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values():
            s.set_edgecolor("#3a3a36"); s.set_linewidth(1.0)

        init = parse_utc(p["init"])
        lead = round((valid - init).total_seconds() / 3600)
        cy = (y_top - cap_h / 2 + 0.02) / S
        fig.text(x0 / S, cy, p["model"], fontproperties=f_sb, fontsize=15,
                 color=INK, ha="left", va="center")
        fig.text((x0 + panel_w) / S, cy, f"Init {init:%a %Y-%m-%d %H}z  ·  +{lead} h",
                 fontproperties=f_reg, fontsize=11.5, color=INK2, ha="right", va="center")

    # Title & subtitle
    # Title shrinks if needed so it clears the logo (1.15 in tall, ~1.15 in wide).
    title_max_w = (S - 2 * margin - 1.15 - 0.25) * dpi
    fs = 25
    while True:
        t = fig.text(margin / S, 1 - 0.38 / S, cfg["title"], fontproperties=f_reg,
                     fontsize=fs, color=INK, ha="left", va="top")
        if t.get_window_extent(fig.canvas.get_renderer()).width <= title_max_w or fs <= 16:
            break
        t.remove()
        fs -= 0.5
    fig.text(margin / S, 1 - 1.02 / S,
             f"Precipitation type, four models  ·  Valid {valid_pt:%a %Y-%m-%d %H:%M} "
             f"{valid_pt.tzname()}", fontproperties=f_reg, fontsize=14, color=INK2,
             ha="left", va="top")

    # Footer: precip-type key, contour note, credits
    kax = fig.add_axes([0, 0, 1, foot_h / S])
    kax.set_xlim(0, S); kax.set_ylim(0, foot_h); kax.axis("off")
    sw, item_gap = 0.36, 0.42
    widths = [sw + 0.11 + len(lbl) * 0.098 for lbl, _ in KEY]
    lead_w = 1.48
    total = lead_w + sum(widths) + item_gap * (len(KEY) - 1)
    x = S / 2 - total / 2
    ky = 1.00
    kax.text(x, ky, "Precip type:", fontproperties=f_med, fontsize=12.5, color=INK2,
             ha="left", va="center")
    x += lead_w
    for (lbl, colr), w in zip(KEY, widths):
        kax.add_patch(FancyBboxPatch((x, ky - 0.10), sw, 0.20,
                                     boxstyle="round,pad=0,rounding_size=0.04",
                                     facecolor=colr, edgecolor="none"))
        kax.text(x + sw + 0.11, ky, lbl, fontproperties=f_reg, fontsize=12.5, color=INK2,
                 ha="left", va="center")
        x += w + item_gap

    t850 = [p["model"] for p in panels if p.get("t850")]
    note = "Contours: sea-level pressure (black, hPa)"
    if t850:
        names = " and ".join(t850) if len(t850) <= 2 else ", ".join(t850[:-1]) + " and " + t850[-1]
        note += f"; {names} add 850 hPa temperature (blue ≤ 0 °C, red > 0 °C)"
    kax.text(S / 2, 0.66, note, fontproperties=f_reg, fontsize=10.5, color=INK2,
             ha="center", va="center")

    credits = ["Maps: SatelliteWx (satellitewx.com)"]
    models = {p["model"].upper() for p in panels}
    if models & {"ECMWF", "IFS", "AIFS"}:
        credits.append("ECMWF data (ecmwf.int), CC BY 4.0, modified")
    if models & CANADIAN:
        credits.append("Canadian data: ECCC")
    credits.append("Ingalls Weather")
    kax.text(S / 2, 0.36, "  •  ".join(credits), fontproperties=f_reg, fontsize=10,
             color=INK3, ha="center", va="center")

    out = args.out or HERE / "output" / f"model_quad_valid_{valid_pt:%Y%m%d_%H%M}PT.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=BG, dpi=dpi)
    plt.close(fig)

    # Logo, top-right in the title band
    if LOGO_FILE.exists():
        base = Image.open(out).convert("RGB")
        bw, _ = base.size
        logo = Image.open(LOGO_FILE).convert("RGB")
        lh = int(1.15 * dpi)
        logo = logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS)
        base.paste(logo, (bw - int(margin * dpi) - logo.width, int(0.28 * dpi)))
        base.save(out)
    else:
        print(f"NOTE: logo not found at {LOGO_FILE}, skipping.")

    src_w = img.width
    if src_w < 2000:
        print(f"NOTE: source is only {src_w}px wide; maps are upscaled. "
              "A full-size SatelliteWx PNG will look sharper.")
    print(f"Valid {valid_pt:%Y-%m-%d %H:%M} {valid_pt.tzname()}; map crops: {boxes}")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
