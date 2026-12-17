"""Square TV-style "This Morning's Low" graphic for the Hermiston weather
station, read from the station's daily-summary Google Sheet (exported as
.xlsx -- see README.md).
"""
import argparse
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import openpyxl
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_TZ = ZoneInfo("America/Los_Angeles")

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

# ---------- palette (shared with droplet/tri-cities-7day-forecast) ----------
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
CARD_FILL = "#ffffff"
CARD_EDGE = "#d8d5cc"
HIGHLIGHT_EDGE = "#164f29"  # forest green, in the spirit of the logo's pine tree
BAR_MUTED = "#d8d5cc"

# Big-number color by temperature band, coldest first: (upper bound °F, color).
TEMP_BANDS = [
    (10, "#5b4b8a"),   # bitter cold -- storm purple
    (32, "#2f6fb0"),   # at/below freezing -- rain blue
    (45, "#3f8f8f"),   # chilly -- wind teal
    (60, "#164f29"),   # mild -- forest green
    (75, "#e8a33d"),   # warm -- sun orange
    (999, "#c0392b"),  # hot -- severe red
]

# Sheet layout: one tab per month named e.g. "December 2026"; day number in
# column B, temperature Low/Mean/High in C/D/E; data rows start at row 4.
COL_DAY, COL_LOW = 1, 2
FIRST_DATA_ROW = 4


def temp_color(temp_f):
    for upper, color in TEMP_BANDS:
        if temp_f <= upper:
            return color
    return TEMP_BANDS[-1][1]


def read_daily_lows(xlsx_path):
    """{date: low °F} for every day with a numeric low, across every
    "<Month> <Year>" tab in the workbook."""
    wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)
    lows = {}
    for name in wb.sheetnames:
        try:
            month_start = datetime.strptime(name.strip(), "%B %Y").date()
        except ValueError:
            continue
        for row in wb[name].iter_rows(min_row=FIRST_DATA_ROW, values_only=True):
            day, low = row[COL_DAY], row[COL_LOW]
            if not isinstance(day, (int, float)) or not isinstance(low, (int, float)):
                continue
            lows[month_start.replace(day=int(day))] = float(low)
    return lows


def season_start(d):
    """Cold seasons run Jul 1 - Jun 30, so Dec 2026 is in Winter 2026-27."""
    return date(d.year if d.month >= 7 else d.year - 1, 7, 1)


def season_label(d):
    start = season_start(d).year
    return f"Winter {start}-{(start + 1) % 100:02d}"


def coldest_since(lows, target):
    """Most recent earlier date with a low at or below target's, or None if
    target's is the lowest in the whole record."""
    t = lows[target]
    earlier = [d for d, v in lows.items() if d < target and v <= t]
    return max(earlier) if earlier else None


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--xlsx", default=os.path.join(HERE, "hermiston_weather.xlsx"),
                   help="Hermiston Weather sheet exported as .xlsx")
    p.add_argument("--date", help="YYYY-MM-DD (default: today, Pacific time)")
    p.add_argument("--label", default="Hermiston")
    p.add_argument("--output", default=os.path.join(HERE, "hermiston_morning_low.png"))
    return p.parse_args()


def main():
    args = parse_args()
    target = (date.fromisoformat(args.date) if args.date
              else datetime.now(LOCAL_TZ).date())

    lows = read_daily_lows(args.xlsx)
    if target not in lows:
        raise SystemExit(f"no low temperature for {target} in {args.xlsx}")

    low = lows[target]
    since = coldest_since(lows, target)
    yesterday = lows.get(target - timedelta(days=1))

    # ---------- figure: 1080x1080 square ----------
    fig = plt.figure(figsize=(7.2, 7.2), dpi=150)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    LEFT, RIGHT = 0.06, 0.94

    # ---------- logo + title / subtitle (same arrangement as the 7-day graphic) ----------
    TITLE_BLOCK_TOP, TITLE_BLOCK_BOTTOM = 0.955, 0.855
    title_x = LEFT
    logo_path = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")
    if os.path.exists(logo_path):
        logo_img = plt.imread(logo_path)
        h = TITLE_BLOCK_TOP - TITLE_BLOCK_BOTTOM
        w = h * logo_img.shape[1] / logo_img.shape[0]  # square fig, so no aspect fix-up
        logo_ax = fig.add_axes([LEFT, TITLE_BLOCK_BOTTOM + 0.004, w, h], zorder=20)
        logo_ax.imshow(logo_img)
        logo_ax.axis("off")
        title_x = LEFT + w + 0.025
    else:
        print(f"NOTE: no logo found at {logo_path} -- skipping logo placement.")

    fig.text(title_x, 0.912, f"{args.label} Morning Low",
             fontproperties=f_bold, fontsize=22, color=INK)
    fig.text(title_x, 0.872, target.strftime("%A, %B %-d, %Y"),
             fontproperties=f_reg, fontsize=12, color=INK_SECONDARY)

    # ---------- main card ----------
    CARD_TOP, CARD_BOTTOM = 0.815, 0.095
    ax.add_patch(FancyBboxPatch(
        (LEFT, CARD_BOTTOM), RIGHT - LEFT, CARD_TOP - CARD_BOTTOM,
        boxstyle="round,pad=0,rounding_size=0.02",
        facecolor=CARD_FILL, edgecolor=CARD_EDGE, linewidth=1.0, zorder=2))
    cx = (LEFT + RIGHT) / 2

    ax.text(cx, 0.765, "THIS MORNING'S LOW", ha="center", va="center",
            fontproperties=f_bold, fontsize=15, color=INK_SECONDARY, zorder=3)

    color = temp_color(low)
    ax.text(cx + 0.02, 0.625, f"{low:.1f}°", ha="center", va="center",
            fontproperties=f_bold, fontsize=104, color=color, zorder=3)

    # ---------- context pill ----------
    if since is None or since < season_start(target):
        context = f"Coldest morning so far this season ({season_label(target)})"
    elif (target - since).days > 1:
        context = f"Coldest morning since {since.strftime('%b %-d')}"
    else:
        context = None
    if context:
        pill_w, pill_h, pill_y = 0.72, 0.058, 0.405
        ax.add_patch(FancyBboxPatch(
            (cx - pill_w / 2, pill_y - pill_h / 2), pill_w, pill_h,
            boxstyle="round,pad=0,rounding_size=0.029",
            facecolor=HIGHLIGHT_EDGE, edgecolor="none", zorder=3))
        ax.text(cx, pill_y, context, ha="center", va="center",
                fontproperties=f_med, fontsize=12, color="white", zorder=4)

    # ---------- last-7-days strip ----------
    STRIP_LEFT, STRIP_RIGHT = LEFT + 0.06, RIGHT - 0.06
    BAR_BASE, BAR_MAX_H = 0.175, 0.11
    days = [target - timedelta(days=i) for i in range(6, -1, -1)]
    vals = [lows.get(d) for d in days]
    present = [v for v in vals if v is not None]
    vmin, vmax = min(present), max(present)
    floor = vmin - max(4, (vmax - vmin) * 0.6)   # leave the coldest bar some height
    slot = (STRIP_RIGHT - STRIP_LEFT) / len(days)
    bar_w = slot * 0.56

    ax.text(cx, 0.335, "LAST 7 MORNINGS", ha="center", va="center",
            fontproperties=f_bold, fontsize=10, color=INK_SECONDARY, zorder=3)
    for i, (d, v) in enumerate(zip(days, vals)):
        bx = STRIP_LEFT + slot * (i + 0.5)
        is_today = d == target
        ax.text(bx, BAR_BASE - 0.028, d.strftime("%a").upper(), ha="center", va="center",
                fontproperties=f_bold if is_today else f_reg, fontsize=9.5,
                color=INK if is_today else INK_SECONDARY, zorder=3)
        if v is None:
            ax.text(bx, BAR_BASE + 0.02, "—", ha="center", va="center",
                    fontproperties=f_reg, fontsize=10, color=INK_SECONDARY, zorder=3)
            continue
        h = BAR_MAX_H * (v - floor) / (vmax - floor) if vmax > floor else BAR_MAX_H
        ax.add_patch(FancyBboxPatch(
            (bx - bar_w / 2, BAR_BASE), bar_w, h,
            boxstyle="round,pad=0,rounding_size=0.006",
            facecolor=temp_color(v) if is_today else BAR_MUTED,
            edgecolor="none", zorder=3))
        ax.text(bx, BAR_BASE + h + 0.008, f"{v:.1f}°", ha="center", va="bottom",
                fontproperties=f_bold if is_today else f_med, fontsize=10.5,
                color=temp_color(v) if is_today else INK_SECONDARY, zorder=3)

    if yesterday is not None:
        diff = round(low - yesterday, 1)
        if diff:
            word = "colder" if diff < 0 else "warmer"
            ax.text(cx, 0.478, f"{abs(diff):.1f}° {word} than yesterday morning",
                    ha="center", va="center", fontproperties=f_reg, fontsize=11.5,
                    color=INK_SECONDARY, zorder=3)

    # ---------- attribution ----------
    fig.text(cx, 0.05, f"{args.label} station observations • Ingalls Weather",
             fontproperties=f_reg, fontsize=9, color=INK_SECONDARY, ha="center")

    plt.savefig(args.output, facecolor=fig.get_facecolor())
    print(f"saved {args.output} ({low:.1f}°F on {target})")


if __name__ == "__main__":
    main()
