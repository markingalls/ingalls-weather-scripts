"""Render a square monthly weather summary graphic for the Hermiston, OR
station from the "Hermiston Weather" Google Sheet (exported as .xlsx).

The figures shown are the same set Ingalls Weather posts as text each month
(temperature, dew point, humidity, wind, pressure, solar radiation,
precipitation, lightning, snow, AQI), and each tile is filled with the exact
cell color the sheet itself uses for that value -- read straight out of the
.xlsx, not re-derived -- so the graphic and the sheet always agree.

Values are shown in the sheet's own units (F, mph, mb, in), unconverted.
"""
import argparse
import os
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch
import openpyxl

# ---------- fonts (same Poppins -> Montserrat fallback as droplet/tri-cities-7day-forecast) ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
FALLBACK_FONT_DIR = "/usr/share/fonts/truetype/montserrat/"


def _load_font(poppins_name, fallback_name):
    poppins_path = FONT_DIR + poppins_name
    if os.path.exists(poppins_path):
        return fm.FontProperties(fname=poppins_path)
    return fm.FontProperties(fname=FALLBACK_FONT_DIR + fallback_name)


f_bold = _load_font("Poppins-Bold.ttf", "Montserrat-Bold.ttf")
f_reg = _load_font("Poppins-Regular.ttf", "Montserrat-Regular.ttf")
f_med = _load_font("Poppins-Medium.ttf", "Montserrat-Medium.ttf")

# ---------- palette (shared with the other Ingalls Weather graphics) ----------
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
CARD_EDGE = "#d8d5cc"
HIGHLIGHT_EDGE = "#164f29"

# ---------- sheet layout ----------
# Row 2 = group header, row 3 = sub-header, rows 4..34 = days 1..31, and a
# "Summary" row below the days (found by label, not hardcoded, in case the
# sheet grows a row). Columns (1-based) for each field:
COL = {
    "day": 2,
    "t_lo": 3, "t_mean": 4, "t_hi": 5,
    "dp_lo": 6, "dp_mean": 7, "dp_hi": 8,
    "rh_lo": 9, "rh_mean": 10, "rh_hi": 11,
    "w_lo": 12, "w_mean": 13, "w_hi": 14,
    "p_lo": 15, "p_mean": 16, "p_hi": 17,
    "solar": 18,
    "pr_rate": 19, "pr_total": 20,
    "ltg": 21,
    "sn_new": 22, "sn_depth": 23,
    "aqi_lo": 24, "aqi_mean": 25, "aqi_hi": 26,
}
FIRST_DAY_ROW = 4


def argb_to_hex(argb):
    if not isinstance(argb, str) or len(argb) != 8 or argb == "00000000":
        return None
    return "#" + argb[2:]


def numeric(v):
    """Sheet cells are numbers, blanks, or 'T' (trace precip). Trace counts
    as 0 for picking extremes -- it never wins a max."""
    if isinstance(v, (int, float)):
        return float(v)
    return None


class Sheet:
    def __init__(self, ws):
        self.ws = ws
        self.days = []  # [(day_number, row_index)]
        self.summary_row = None
        for r in range(FIRST_DAY_ROW, ws.max_row + 1):
            label = ws.cell(r, COL["day"]).value
            if isinstance(label, (int, float)):
                self.days.append((int(label), r))
            elif isinstance(label, str) and label.strip().lower() == "summary":
                self.summary_row = r

    def cell_style(self, row, key):
        cell = self.ws.cell(row, COL[key])
        fill = argb_to_hex(cell.fill.fgColor.rgb) if cell.fill.fill_type else None
        font = cell.font.color.rgb if cell.font and cell.font.color else None
        font = argb_to_hex(font) if isinstance(font, str) else None
        return fill, font

    def daily(self, key):
        out = []
        for day, r in self.days:
            v = numeric(self.ws.cell(r, COL[key]).value)
            if v is not None:
                out.append((day, r, v))
        return out

    def extreme(self, key, mode):
        """(value, [days it occurred on], fill, font) for the month's min or
        max of a daily column; colored by the (first) day cell it came from."""
        vals = self.daily(key)
        pick = min if mode == "min" else max
        target = pick(v for _, _, v in vals)
        hits = [(d, r) for d, r, v in vals if v == target]
        fill, font = self.cell_style(hits[0][1], key)
        return target, [d for d, _ in hits], fill, font

    def summary(self, key):
        """(value, fill, font) straight from the sheet's own Summary row --
        used for means and totals so the graphic matches the sheet exactly."""
        cell = self.ws.cell(self.summary_row, COL[key])
        v = numeric(cell.value)
        fill, font = self.cell_style(self.summary_row, key)
        return v, fill, font

    def total(self, key):
        """Monthly sum of a daily column. Falls back to computing it when the
        Summary cell is a formula openpyxl can't evaluate (e.g. =SUM(V4:V34)),
        colored by the Summary cell either way."""
        v, fill, font = self.summary(key)
        if v is None:
            v = sum(x for _, _, x in self.daily(key))
        return v, fill, font


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def days_label(month_abbr, days, n_days_in_month):
    if not days:
        return ""
    if len(days) == 1:
        return f"{month_abbr} {days[0]}"
    if len(days) == 2:
        return f"{month_abbr} {days[0]} & {days[1]}"
    return f"{len(days)} days"


def build_rows(sheet, month_abbr):
    """Each row: (group label, [tile, ...]); each tile is a dict with
    caption / main (value in the sheet's own units) / sub (date) / fill / font."""
    n = len(sheet.days)
    when = lambda days: days_label(month_abbr, days, n)

    def tile(caption, key, mode, fmt, unit, show_date=True):
        if mode == "mean":
            v, fill, font = sheet.summary(key)
            days = []
        elif mode == "total":
            v, fill, font = sheet.total(key)
            days = []
        else:
            v, days, fill, font = sheet.extreme(key, mode)
        # a date on a zero extreme (no rain, no snow, no lightning) is noise
        sub = when(days) if (days and show_date and (mode == "min" or v > 0)) else ""
        return dict(caption=caption, main=f"{fmt.format(v)}{unit}", sub=sub, fill=fill, font=font)

    def lo_mean_hi(key_prefix, fmt, unit, captions=("LOW", "MEAN", "HIGH")):
        return [tile(captions[0], key_prefix + "_lo", "min", fmt, unit),
                tile(captions[1], key_prefix + "_mean", "mean", fmt, unit),
                tile(captions[2], key_prefix + "_hi", "max", fmt, unit)]

    lightning_days = sum(1 for _, _, v in sheet.daily("ltg") if v > 0)
    lightning = [tile("MOST IN A DAY", "ltg", "max", "{:.0f}", ""),
                 tile("TOTAL STRIKES", "ltg", "total", "{:.0f}", "")]
    lightning[1]["sub"] = (plural(lightning_days, "day") + " with lightning") if lightning_days else ""

    return [
        ("Temperature", lo_mean_hi("t", "{:.1f}", "°F")),
        ("Dew Point", lo_mean_hi("dp", "{:.1f}", "°F")),
        ("Humidity", lo_mean_hi("rh", "{:.0f}", "%")),
        ("Wind Speed", lo_mean_hi("w", "{:.1f}", " mph")),
        ("Pressure", lo_mean_hi("p", "{:.1f}", " mb")),
        ("Solar Rad", [tile("PEAK", "solar", "max", "{:.0f}", " W/m²")]),
        ("Precip", [tile("MAX RATE", "pr_rate", "max", "{:.2f}", " in/hr"),
                    tile("WETTEST DAY", "pr_total", "max", "{:.2f}", " in"),
                    tile("TOTAL", "pr_total", "total", "{:.2f}", " in")]),
        ("Lightning", lightning),
        ("Snow", [tile("SNOWIEST DAY", "sn_new", "max", "{:.1f}", " in"),
                  tile("MAX DEPTH", "sn_depth", "max", "{:.1f}", " in"),
                  tile("TOTAL NEW", "sn_new", "total", "{:.1f}", " in")]),
        ("Air Quality", lo_mean_hi("aqi", "{:.0f}", "", ("BEST AQI", "MEAN AQI", "WORST AQI"))),
    ]


def default_sheet_name():
    today = date.today()
    first = today.replace(day=1)
    prev = date(first.year - 1, 12, 1) if first.month == 1 else first.replace(month=first.month - 1)
    return prev.strftime("%B %Y")


def parse_args():
    ap = argparse.ArgumentParser(description="Render the Hermiston monthly weather summary graphic.")
    ap.add_argument("--xlsx", default="hermiston_weather.xlsx",
                    help="the 'Hermiston Weather' Google Sheet, downloaded as .xlsx (see README)")
    ap.add_argument("--sheet", default=None,
                    help="tab to summarize, e.g. 'November 2026' (default: last month)")
    ap.add_argument("--label", default="Hermiston, OR")
    ap.add_argument("--output", default=None,
                    help="default: hermiston_summary_<month>_<year>.png")
    return ap.parse_args()


def main():
    args = parse_args()
    sheet_name = args.sheet or default_sheet_name()
    wb = openpyxl.load_workbook(args.xlsx)
    if sheet_name not in wb.sheetnames:
        raise SystemExit(f"no tab named {sheet_name!r} in {args.xlsx} (have: {', '.join(wb.sheetnames)})")
    sheet = Sheet(wb[sheet_name])
    if sheet.summary_row is None:
        raise SystemExit(f"tab {sheet_name!r} has no 'Summary' row")

    month_name = sheet_name.split()[0]
    rows = build_rows(sheet, month_name[:3])

    # notes from the Summary row (e.g. "Days w/o data: 0, ...") -- surfaced in
    # the footer only when something's actually missing.
    summary_note = sheet.ws.cell(sheet.summary_row, COL["aqi_hi"] + 1).value or ""
    data_gaps = any(ch.isdigit() and ch != "0" for ch in summary_note)

    SIZE = 8
    fig = plt.figure(figsize=(SIZE, SIZE), dpi=200)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    LEFT, RIGHT = 0.045, 0.955
    LABEL_W = 0.155
    GRID_LEFT = LEFT + LABEL_W
    GRID_TOP, GRID_BOTTOM = 0.835, 0.075
    ROW_GAP = 0.009
    TILE_GAP = 0.010
    n_rows = len(rows)
    row_h = (GRID_TOP - GRID_BOTTOM - (n_rows - 1) * ROW_GAP) / n_rows

    for i, (group, tiles) in enumerate(rows):
        y1 = GRID_TOP - i * (row_h + ROW_GAP)
        y0 = y1 - row_h
        cy = (y0 + y1) / 2

        ax.text(LEFT, cy, group, ha="left", va="center",
                fontproperties=f_bold, fontsize=10.5, color=INK)

        n = len(tiles)
        tile_w = (RIGHT - GRID_LEFT - (n - 1) * TILE_GAP) / n
        for j, t in enumerate(tiles):
            x0 = GRID_LEFT + j * (tile_w + TILE_GAP)
            fill = t["fill"] or "#ffffff"
            ink = t["font"] or INK
            ax.add_patch(FancyBboxPatch(
                (x0, y0), tile_w, row_h, boxstyle="round,pad=0,rounding_size=0.008",
                facecolor=fill, edgecolor=CARD_EDGE if fill.lower() in ("#ffffff", "#f7f6f2") else fill,
                linewidth=0.8, zorder=2))
            ax.text(x0 + 0.010, y1 - 0.007, t["caption"], ha="left", va="top",
                    fontproperties=f_med, fontsize=6.2, color=ink, alpha=0.85, zorder=3)
            ax.text(x0 + tile_w / 2, cy + 0.000, t["main"], ha="center", va="center",
                    fontproperties=f_bold, fontsize=13.5 if n == 3 else 14.5, color=ink, zorder=3)
            if t["sub"]:
                ax.text(x0 + tile_w / 2, y0 + 0.0055, t["sub"], ha="center", va="bottom",
                        fontproperties=f_reg, fontsize=6.6, color=ink, alpha=0.9, zorder=3)

    # ---------- logo + title (same treatment as droplet/tri-cities-7day-forecast) ----------
    TITLE_BLOCK_TOP, TITLE_BLOCK_BOTTOM = 0.965, 0.865
    title_x = LEFT
    LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "ingalls_weather_logo.png")
    if os.path.exists(LOGO_PATH):
        logo_img = plt.imread(LOGO_PATH)
        img_h, img_w = logo_img.shape[0], logo_img.shape[1]
        logo_h = TITLE_BLOCK_TOP - TITLE_BLOCK_BOTTOM
        logo_w = logo_h * (img_w / img_h)  # square canvas: fig fractions are isotropic
        logo_ax = fig.add_axes([LEFT, TITLE_BLOCK_BOTTOM + 0.004, logo_w, logo_h], zorder=20)
        logo_ax.imshow(logo_img)
        logo_ax.axis("off")
        title_x = LEFT + logo_w + 0.02
    else:
        print(f"NOTE: no logo found at {LOGO_PATH} -- skipping logo placement.")

    fig.text(title_x, 0.922, f"{args.label} · {sheet_name}",
             fontproperties=f_bold, fontsize=21, color=INK)
    fig.text(title_x, 0.884, "Monthly weather summary",
             fontproperties=f_reg, fontsize=11.5, color=INK_SECONDARY)

    footer = "Hermiston station observations • Ingalls Weather"
    if data_gaps:
        footer = f"{summary_note} • " + footer
    fig.text((LEFT + RIGHT) / 2, 0.035, footer,
             fontproperties=f_reg, fontsize=8, color=INK_SECONDARY, ha="center")

    output = args.output or f"hermiston_summary_{sheet_name.lower().replace(' ', '_')}.png"
    # No bbox_inches="tight" here -- it would trim the canvas and break the
    # exact square aspect this graphic is meant to have.
    plt.savefig(output, facecolor=fig.get_facecolor())
    print(f"saved {output}")


if __name__ == "__main__":
    main()
