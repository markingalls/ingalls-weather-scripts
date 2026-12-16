"""
Daily Niño-3.4 SST chart -- render
Ingalls Weather

Every year's daily Niño-3.4 SST from nino34_daily.csv (see
fetch_nino34.py) on a Jan 1 - Dec 31 axis: earlier years as thin gray
lines, the current year as a bold red line, and the 1991-2020 daily
normal dashed. The latest day is labeled with its value and its departure
from normal. The strongest earlier years (by peak daily SST) get a darker
gray line and a small label for context.

Canvas defaults to 2304x748 px, a 2x render of a 1152x374 slide
placeholder; --width-px/--height-px change it.

USAGE
    python3 build_nino34_chart.py
    python3 build_nino34_chart.py --end 2026-12-12   # stop the current year early
"""

import argparse
import os
from datetime import datetime, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(THIS_DIR, "..", "assets", "ingalls_weather_logo.png")
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_semi = fm.FontProperties(fname=FONT_DIR + "Poppins-SemiBold.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")

# Same canvas/ink as pnw-snowpack-chart / tri-cities-temp-chart.
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
CLIMO_LINE = "#c9531c"      # amber dashed normal, as in the other charts
THIS_YEAR = "#c62828"       # bold red, current year
PAST_YEAR = "#b9b6ac"       # light warm gray
STRONG_YEAR = "#7d7a70"     # darker gray for the labeled record years
N_STRONG = 2                # how many earlier years to call out
DPI = 200

PLOT_YEAR = 2001  # non-leap dummy year that every series is plotted onto


def to_plot_date(ts):
    return datetime(PLOT_YEAR, ts.month, ts.day)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--daily", default=os.path.join(THIS_DIR, "nino34_daily.csv"))
    ap.add_argument("--normal", default=os.path.join(THIS_DIR, "nino34_normal.csv"))
    ap.add_argument("--end", default=None, help="Last date to show for the current year (YYYY-MM-DD).")
    ap.add_argument("--width-px", type=int, default=2304)
    ap.add_argument("--height-px", type=int, default=748)
    ap.add_argument("--out", default=os.path.join(THIS_DIR, "output", "nino34_daily_chart.png"))
    args = ap.parse_args()

    d = pd.read_csv(args.daily, parse_dates=["date"])
    if args.end:
        d = d[d["date"] <= pd.Timestamp(args.end)]
    d = d[~((d["date"].dt.month == 2) & (d["date"].dt.day == 29))]  # 365-day axis
    d["year"] = d["date"].dt.year
    d["pdate"] = d["date"].map(to_plot_date)
    cur_year = int(d["year"].max())
    first_year = int(d["year"].min())

    normal = pd.read_csv(args.normal)
    norm_dates = [datetime(PLOT_YEAR, 1, 1) + timedelta(days=int(i) - 1) for i in normal["day_of_year"]]
    norm_vals = normal["sst_c"].to_numpy()

    past = d[d["year"] < cur_year]
    strongest = past.groupby("year")["sst_c"].max().sort_values(ascending=False).head(N_STRONG)
    cur = d[d["year"] == cur_year]
    last = cur.iloc[-1]
    last_norm = norm_vals[last["pdate"].timetuple().tm_yday - 1]
    anom = last["sst_c"] - last_norm

    W, H = args.width_px / DPI, args.height_px / DPI
    fig = plt.figure(figsize=(W, H), dpi=DPI)
    fig.patch.set_facecolor(BG)
    top_px, bottom_px, left_px, right_px = 150, 104, 92, 40
    ax = fig.add_axes([left_px / args.width_px, bottom_px / args.height_px,
                       1 - (left_px + right_px) / args.width_px,
                       1 - (top_px + bottom_px) / args.height_px])
    ax.set_facecolor("white")

    for yr, g in past.groupby("year"):
        strong = yr in strongest.index
        ax.plot(g["pdate"], g["sst_c"], color=STRONG_YEAR if strong else PAST_YEAR,
                linewidth=1.3 if strong else 0.75, alpha=1.0 if strong else 0.8,
                zorder=3 if strong else 2, solid_capstyle="round")
    ax.plot(norm_dates, norm_vals, color=CLIMO_LINE, linewidth=2.0, linestyle="--", dashes=(6, 3), zorder=4)
    ax.plot(cur["pdate"], cur["sst_c"], color=THIS_YEAR, linewidth=3.2, zorder=6, solid_capstyle="round")
    ax.plot([last["pdate"]], [last["sst_c"]], marker="o", markersize=7.5, color=THIS_YEAR,
            markeredgecolor="white", markeredgewidth=1.5, zorder=7)

    stroke = [pe.withStroke(linewidth=3, foreground="white")]
    # Latest-value label: up and to the left of the point (the line ends
    # near the right edge in December).
    when = f"{last['date'].day} {last['date'].strftime('%b')}"
    t = ax.annotate(f"{when}: {last['sst_c']:.2f} °C\n{anom:+.2f} °C vs 1991–2020",
                    xy=(last["pdate"], last["sst_c"]), xytext=(-14, 9), textcoords="offset points",
                    ha="right", va="bottom", fontproperties=f_semi, fontsize=10.5, color=THIS_YEAR,
                    linespacing=1.2, zorder=8)
    t.set_path_effects(stroke)

    # Record-year callouts, at each year's own peak.
    for yr in strongest.index:
        g = past[past["year"] == yr]
        pk = g.loc[g["sst_c"].idxmax()]
        near_end = pk["pdate"] > datetime(PLOT_YEAR, 12, 15)  # keep the label inside the frame
        t = ax.annotate(f"{yr}", xy=(pk["pdate"], pk["sst_c"]), xytext=(0, -5), textcoords="offset points",
                        ha="right" if near_end else "center", va="top", fontproperties=f_med, fontsize=8.5, color=STRONG_YEAR, zorder=5)
        t.set_path_effects(stroke)

    # Normal label, in the gap under the lines in early spring.
    nd = datetime(PLOT_YEAR, 9, 15)
    nv = norm_vals[nd.timetuple().tm_yday - 1]
    t = ax.annotate("1991–2020 normal", xy=(nd, nv), xytext=(0, -6), textcoords="offset points",
                    ha="center", va="top", fontproperties=f_med, fontsize=8.5, color=CLIMO_LINE, zorder=5)
    t.set_path_effects(stroke)

    lo = float(np.floor(min(d["sst_c"].min(), norm_vals.min()) - 0.2))
    hi = float(np.ceil(d["sst_c"].max() + 1.0))  # headroom for the latest-value label
    ax.set_ylim(lo, hi)
    ax.set_xlim(datetime(PLOT_YEAR, 1, 1), datetime(PLOT_YEAR, 12, 31))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(1))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f} °C"))
    ax.grid(axis="y", color="#000000", alpha=0.18, linewidth=0.8, zorder=1)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#000000")
        ax.spines[s].set_linewidth(1.0)
    ax.tick_params(axis="both", length=4, colors="#000000")
    for tick in ax.get_xticklabels() + ax.get_yticklabels():
        tick.set_fontproperties(f_reg)
        tick.set_fontsize(9.5)
        tick.set_color(INK_SECONDARY)

    left = left_px / args.width_px
    fig.text(left, 1 - 22 / args.height_px, "Daily Niño-3.4 Sea Surface Temperature",
             fontproperties=f_bold, fontsize=17, color=INK, ha="left", va="top")
    fig.text(left, 1 - 82 / args.height_px,
             f"{cur_year} (red) vs {first_year}–{cur_year - 1} (gray) • 5°S–5°N, 170°W–120°W",
             fontproperties=f_reg, fontsize=10, color=INK_SECONDARY, ha="left", va="top")
    fig.text(1 - right_px / args.width_px, 12 / args.height_px,
             f"Data: NOAA OISST v2.1 (via NOAA PSL), preliminary through "
             f"{last['date'].day} {last['date'].strftime('%B %Y')} — Ingalls Weather",
             fontproperties=f_reg, fontsize=8, color="#8a887e", ha="right", va="bottom")

    if os.path.exists(LOGO_PATH):
        img = plt.imread(LOGO_PATH)
        lh_px = top_px - 36
        lw_px = lh_px * img.shape[1] / img.shape[0]
        lax = fig.add_axes([1 - (right_px + lw_px) / args.width_px, 1 - (18 + lh_px) / args.height_px,
                            lw_px / args.width_px, lh_px / args.height_px])
        lax.imshow(img)
        lax.axis("off")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fig.savefig(args.out, facecolor=BG, dpi=DPI)
    print(f"saved {args.out}: {when} {last['sst_c']:.2f} °C ({anom:+.2f} °C vs 1991–2020 normal "
          f"{last_norm:.2f} °C); strongest earlier peaks: "
          + ", ".join(f"{y} {v:.2f} °C" for y, v in strongest.items()))


if __name__ == "__main__":
    main()
