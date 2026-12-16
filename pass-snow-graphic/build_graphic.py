#!/usr/bin/env python3
"""Ingalls Weather pass-snow graphic (rebuild of the Canva "New Cascade Snow" card).

Usage:
    python build_graphic.py example.json                # -> output/<slug>.png
    python build_graphic.py example.json -o card.png --scale 1
    python build_graphic.py --list-presets
    python build_graphic.py --show-preset cascade-passes   # pass points for mountain-snow

A forecast JSON names a preset (presets/<name>.json: title, region,
background and the passes with their shields and lat/lon) and gives the
dates and one value per pass id. A value is either a ready-made string
("Some Mix") or a low/high pair in inches, shown as 17-24". A JSON with its
own "rows" list works without a preset. See README.md, including how to
fill it from a mountain-snow forecast (on-ground snow depth at pass level).
"""
import argparse
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
FONT_DIR = Path("/usr/share/fonts/truetype/google-fonts")
ROBOTO = FONT_DIR / "Roboto[wdth,wght].ttf"   # variable font: weight set per use
LOGO = REPO / "assets" / "ingalls_weather_logo.png"

# Layout in 1x pixels, measured from the Canva file (940 x 788 slide).
W, H = 940, 788
CREAM = (254, 246, 231)              # FEF6E7 text
TEAL = (16, 50, 57)                  # 103239 panels
STEEL = (115, 133, 153)              # 738599 header fade end
BOX_X0, BOX_X1 = 80.0, 861.0         # row and header panel edges
HEADER_Y0, HEADER_H = 46.8, 92.2
TITLE_PX, SUB_PX = 45.3, 20.0        # 34 pt and 15 pt
ROW_Y0, ROW_H, ROW_PITCH = 175.3, 83.8, 82.8
ROW_FILL_A, ROW_LINE_A, ROW_LINE_W = 0.62, 0.62, 3.0
SHIELD_X, SHIELD_PX, SHIELD_GAP, NAME_GAP = 94.3, 56.0, 9.0, 13.0
VALUE_RIGHT = 826.0
ROW_TEXT_PX = 45.3
LOGO_X, LOGO_Y, LOGO_PX = 859.2, 674.7, 70.7
BRAND_CX, BRAND_Y, BRAND_PX, BRAND_LEAD = 894.6, 745.7, 16.0, 18.9


def font(px, weight):
    f = ImageFont.truetype(str(ROBOTO), max(1, round(px)))
    f.set_variation_by_axes([weight, 100])
    return f


def fmt_range(low, high):
    """Inches -> label: 17-24", 5", <1", 0"."""
    lo, hi = round(low), round(high)
    if high < 0.5:
        return '<1"' if high > 0.05 else '0"'
    lo = max(lo, 0)
    if lo == hi:
        return f'{hi}"'
    return f'{lo}-{hi}"'


def row_value(row):
    if "value" in row:
        return str(row["value"])
    return fmt_range(row["low"], row["high"])


def cover(img, w, h):
    """Scale to fill w x h, crop the overflow evenly (like Canva's fill)."""
    s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def header_panel(w, h):
    """Horizontal fade: solid teal (79.5%) at center to clear steel at both ends."""
    panel = Image.new("RGBA", (w, h))
    px = panel.load()
    half = w / 2
    for x in range(w):
        t = min(abs(x + 0.5 - half) / half, 1.0)
        c = tuple(round(a + (b - a) * t) for a, b in zip(TEAL, STEEL)) + (round(255 * 0.795 * (1 - t)),)
        for y in range(h):
            px[x, y] = c
    return panel


def logo_tile(size):
    """Repo logo on its own pale square, zoomed out to match the Canva crop."""
    src = Image.open(LOGO).convert("RGBA")
    m = 8   # the source has a dark 1-px line on its right edge: trim the border
    src = src.crop((m, m, src.width - m, src.height - m))
    tile = Image.new("RGBA", (size, size), src.getpixel((4, 4))[:3] + (255,))
    inner = round(size * 0.76)
    tile.alpha_composite(src.resize((inner, inner), Image.LANCZOS),
                         ((size - inner) // 2, (size - inner) // 2))
    return tile


def shield(name, size):
    key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")   # "US 2" -> us-2
    path = HERE / "assets" / "shields" / f"{key}.png"
    if not path.exists():
        raise SystemExit(f"No shield image for {name!r}: run  python fetch_shield.py {name}")
    return Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)


def text_mid(draw, xy, text, f, anchor_x):
    """Draw text with its cap height centered on y (anchor_x is 'l', 'm' or 'r')."""
    x, y = xy
    cap = f.getbbox("H", anchor="ls")
    draw.text((x, y - (cap[1] + cap[3]) / 2), text, font=f, fill=CREAM, anchor=anchor_x + "s")


def load_preset(name):
    path = HERE / "presets" / f"{name}.json"
    if not path.exists():
        have = ", ".join(sorted(p.stem for p in (HERE / "presets").glob("*.json")))
        raise SystemExit(f"No preset {name!r}. Have: {have}")
    return json.loads(path.read_text())


def resolve(cfg):
    """Merge a forecast JSON with its preset into title/subtitle/background/rows.

    Rows follow the preset's pass order; a pass with no entry in "values" is
    left off (noted on the console). Keys in the forecast JSON override the
    preset's title/background. Without "preset", cfg must hold its own rows.
    """
    if "preset" not in cfg:
        return cfg
    pre = load_preset(cfg["preset"])
    vals = cfg.get("values", {})
    ids = [p["id"] for p in pre["passes"]]
    unknown = set(vals) - set(ids)
    if unknown:
        raise SystemExit(f"Unknown pass id(s) {sorted(unknown)} for preset {cfg['preset']!r}; ids: {ids}")
    rows = []
    for p in pre["passes"]:
        if p["id"] not in vals:
            print(f"  (no value for {p['id']}: left off)")
            continue
        rows.append({"name": p["name"], "shields": p.get("shields", []), **vals[p["id"]]})
    subtitle = cfg.get("subtitle") or " – ".join(x for x in (pre.get("region"), cfg.get("dates")) if x)
    return {"title": cfg.get("title", pre["title"]), "subtitle": subtitle,
            "background": cfg.get("background", pre.get("background")), "rows": rows}


def build(cfg, scale=2):
    S = lambda v: round(v * scale)
    bg_path = HERE / (cfg.get("background") or "assets/backgrounds/snowy-gorge-road.jpg")
    im = cover(Image.open(bg_path).convert("RGB"), S(W), S(H)).convert("RGBA")

    # Header: faded panel, title, subtitle
    im.alpha_composite(header_panel(S(BOX_X1) - S(BOX_X0), S(HEADER_H)), (S(BOX_X0), S(HEADER_Y0)))
    d = ImageDraw.Draw(im)
    title_f = font(TITLE_PX * scale, 700)
    sub_f = font(SUB_PX * scale, 400)
    d.text((S(W / 2), S(HEADER_Y0 + 7.5)), cfg["title"], font=title_f, fill=CREAM, anchor="ma")
    d.text((S(W / 2), S(HEADER_Y0 + 61)), cfg.get("subtitle", ""), font=sub_f, fill=CREAM, anchor="ma")

    # Rows
    rows = cfg["rows"]
    last_bottom = ROW_Y0 + (len(rows) - 1) * ROW_PITCH + ROW_H
    if last_bottom > LOGO_Y:
        print(f"Warning: {len(rows)} rows run into the logo area; use 6 or fewer.")
    for i, row in enumerate(rows):
        y0 = ROW_Y0 + i * ROW_PITCH
        cy = y0 + ROW_H / 2 + 1.5   # Canva sits row text slightly low
        panel = Image.new("RGBA", im.size)
        ImageDraw.Draw(panel).rectangle(
            (S(BOX_X0), S(y0), S(BOX_X1), S(y0 + ROW_H)),
            fill=TEAL + (round(255 * ROW_FILL_A),),
            outline=(255, 255, 255, round(255 * ROW_LINE_A)), width=S(ROW_LINE_W))
        im.alpha_composite(panel)

        x = SHIELD_X
        for sh in row.get("shields", []):
            im.alpha_composite(shield(sh, S(SHIELD_PX)), (S(x), S(cy - SHIELD_PX / 2)))
            x += SHIELD_PX + SHIELD_GAP
        name_x = (x - SHIELD_GAP + NAME_GAP) if row.get("shields") else SHIELD_X

        d = ImageDraw.Draw(im)
        value = row_value(row)
        val_f = font(ROW_TEXT_PX * scale, 400)
        val_left = S(VALUE_RIGHT) - d.textlength(value, font=val_f)
        # Shrink a long name until it clears the value by 24 px
        px = ROW_TEXT_PX
        while px > 24:
            name_f = font(px * scale, 700)
            if S(name_x) + d.textlength(row["name"], font=name_f) <= val_left - S(24):
                break
            px -= 1
        text_mid(d, (S(name_x), S(cy)), row["name"], name_f, "l")
        text_mid(d, (S(VALUE_RIGHT), S(cy)), value, val_f, "r")

    # Brand mark, bottom right
    im.alpha_composite(logo_tile(S(LOGO_PX)), (S(LOGO_X), S(LOGO_Y)))
    d = ImageDraw.Draw(im)
    brand_f = font(BRAND_PX * scale, 700)
    for j, word in enumerate(("INGALLS", "WEATHER")):
        d.text((S(BRAND_CX), S(BRAND_Y + j * BRAND_LEAD)), word, font=brand_f, fill=CREAM, anchor="ma")
    return im.convert("RGB")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", nargs="?", help="forecast JSON (preset + values, or its own rows)")
    ap.add_argument("-o", "--out", help="output PNG (default output/<title>.png)")
    ap.add_argument("--scale", type=float, default=2, help="2 = 1880x1576 (default), 1 = 940x788")
    ap.add_argument("--list-presets", action="store_true", help="list presets and exit")
    ap.add_argument("--show-preset", metavar="NAME", help="print a preset's pass points (for mountain-snow) and exit")
    a = ap.parse_args()

    if a.list_presets:
        for p in sorted((HERE / "presets").glob("*.json")):
            pre = json.loads(p.read_text())
            print(f"{p.stem:<20} {pre['title']}  ({', '.join(x['id'] for x in pre['passes'])})")
        return
    if a.show_preset:
        pre = load_preset(a.show_preset)
        print(f"{a.show_preset}: {pre['title']} (pass level, on-ground snow depth)")
        for x in pre["passes"]:
            print(f"  {x['id']:<12} {x['name']:<16} {x['lat']:.4f},{x['lon']:.4f}  ~{x['elev_ft']} ft  {' '.join(x.get('shields', []))}")
        return
    if not a.config:
        ap.error("give a forecast JSON, --list-presets or --show-preset NAME")

    cfg = resolve(json.loads(Path(a.config).read_text()))
    out = Path(a.out) if a.out else HERE / "output" / (re.sub(r"[^a-z0-9]+", "-", cfg["title"].lower()).strip("-") + ".png")
    out.parent.mkdir(parents=True, exist_ok=True)
    build(cfg, a.scale).save(out, optimize=True)
    for r in cfg["rows"]:
        print(f"  {r['name']:<16} {row_value(r)}")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
