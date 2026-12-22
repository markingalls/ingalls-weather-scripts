"""
Square chart of the WM-6 snow level and freezing level for one site over a
range of local dates, with every 3-hourly value labelled. Reads the same
forecast_<site>.json as build_chart.py.
"""
import argparse
import json
import os
from datetime import date, datetime, time, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
import matplotlib.ticker as mticker
import numpy as np

from build_chart import (BG, G, INK, INK_SECONDARY, LOCAL_TZ, M_TO_FT, REF_LINE,
                         SNOW_FILL, SNOW_FILL_ALPHA, SNOW_LINE, f_bold, f_med,
                         f_reg, parse_time, snow_level_m)
from sites import SITES

HERE = os.path.dirname(os.path.abspath(__file__))
FREEZE_LINE = "#c0392b"   # 0 C freezing level


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--site", choices=sorted(SITES), required=True)
    ap.add_argument("--start", type=date.fromisoformat, required=True, help="First local date")
    ap.add_argument("--end", type=date.fromisoformat, required=True, help="Last local date (inclusive)")
    ap.add_argument("--forecast", default=None, help="Defaults to forecast_<site>.json")
    ap.add_argument("--output", default=None, help="Defaults to snow_level_<site>_square.png")
    return ap.parse_args()


def main():
    args = parse_args()
    site = SITES[args.site]
    path = args.forecast or os.path.join(HERE, f"forecast_{args.site}.json")
    output = args.output or os.path.join(HERE, f"snow_level_{args.site}_square.png")
    with open(path) as f:
        fdata = json.load(f)

    t0 = datetime.combine(args.start, time(), LOCAL_TZ)
    t1 = datetime.combine(args.end + timedelta(days=1), time(), LOCAL_TZ)

    # ---------- WM-6 profile -> snow level + freezing level ----------
    levels = sorted(fdata["levels"], key=int)
    all_times = [parse_time(p["time"]) for p in fdata["levels"][levels[0]]]
    if all_times[0] > t0 or all_times[-1] < t1 - timedelta(hours=3):
        raise SystemExit("Forecast file doesn't cover those dates -- re-run "
                         "fetch_forecast.py with a larger --max-hour.")
    times, snow, frz = [], [], []
    for i, t in enumerate(all_times):
        z = [fdata["levels"][L][i]["geopotential"] / G for L in levels]
        tc = [fdata["levels"][L][i]["temperature"] for L in levels]
        times.append(t.astimezone(LOCAL_TZ))
        snow.append(snow_level_m(z, tc) * M_TO_FT)
        frz.append(snow_level_m(z, tc, threshold=0.0) * M_TO_FT)
    snow, frz = np.array(snow), np.array(frz)
    # the full run is drawn so lines and shading reach the plot edges; only
    # the steps inside the requested dates get markers and values
    keep = [i for i, t in enumerate(times) if t0 <= t < t1]
    ticks = [times[i] for i in keep]

    # ---------- figure: 2160x2160 square ----------
    fig = plt.figure(figsize=(10.8, 10.8), dpi=200)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0.09, 0.125, 0.86, 0.665])
    ax.set_facecolor("white")
    ref_max = max((r["elev_ft"] for r in site["refs"]), default=0)
    y_top = np.ceil((max(ref_max, frz[keep].max()) + 700) / 1000) * 1000
    ax.set_ylim(0, y_top)
    ax.set_xlim(ticks[0] - timedelta(hours=1.5), ticks[-1] + timedelta(hours=1.5))

    ax.fill_between(times, snow, y_top, color=SNOW_FILL, alpha=SNOW_FILL_ALPHA,
                    linewidth=0, zorder=1)
    for ref in site["refs"]:
        ax.axhline(ref["elev_ft"], color=REF_LINE, linewidth=1.3,
                   linestyle=(0, (1, 2.2)), zorder=3)
        ax.annotate(f"{ref['label']} ({ref['elev_ft']:,} ft)",
                    xy=(0.01, ref["elev_ft"]), xycoords=ax.get_yaxis_transform(),
                    xytext=(0, -4), textcoords="offset points", ha="left", va="top",
                    fontproperties=f_med, fontsize=11, color=INK, zorder=5)

    # freezing level values sit above their line, snow level values below
    halo = [pe.withStroke(linewidth=2.5, foreground="white")]
    for vals, color, label, dy, va in (
            (frz, FREEZE_LINE, "Freezing level (32°F)", 9, "bottom"),
            (snow, SNOW_LINE, "Snow level", -9, "top")):
        ax.plot(times, vals, color=color, linewidth=2.8, marker="o", markevery=keep, markersize=6,
                markeredgecolor="white", markeredgewidth=1, zorder=4, label=label)
        for i in keep:
            v = vals[i]
            # slide the value sideways, away from a neighbouring segment steep
            # enough to run through it (rising toward it above, falling below)
            side = np.sign(dy)
            left = max(side * (vals[max(i - 1, 0)] - v), 0)
            right = max(side * (vals[min(i + 1, len(vals) - 1)] - v), 0)
            dx = float(np.clip((left - right) / 50, -9, 9))
            drop = 0
            if min(left, right) > 150:  # both sides close in: center it, further out
                dx, drop = 0, side * 7
            ax.annotate(f"{round(v, -2):,.0f}", (times[i], v), xytext=(dx, dy + drop),
                        textcoords="offset points", ha="center", va=va,
                        fontproperties=f_bold, fontsize=10, color=color,
                        path_effects=halo, zorder=6)

    # ---------- axes styling ----------
    ax.set_ylabel("Elevation (ft)", fontproperties=f_med, fontsize=12, color=INK)
    ax.yaxis.set_major_locator(mticker.MultipleLocator(1000))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax.grid(axis="y", color="black", alpha=0.18, linewidth=0.9, zorder=2)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.set_xticks(ticks, [t.strftime("%H:%M") for t in ticks])
    ax.tick_params(axis="both", colors="black", length=4)
    n_days = (args.end - args.start).days + 1
    for tick in ax.get_xticklabels() + ax.get_yticklabels():
        tick.set_fontproperties(f_reg)
        tick.set_color(INK_SECONDARY)
        tick.set_fontsize(10)
    # day names under the hours, with a divider at each local midnight
    for d in range(n_days):
        day = args.start + timedelta(days=d)
        ax.text((d + 0.5) / n_days, -0.052, day.strftime("%A, %b %-d"),
                transform=ax.transAxes, ha="center", va="top",
                fontproperties=f_med, fontsize=13, color=INK)
        if d:
            ax.axvline(datetime.combine(day, time(), LOCAL_TZ), color="black",
                       alpha=0.35, linewidth=1, zorder=2)

    leg = ax.legend(loc="lower left", bbox_to_anchor=(-0.008, 1.0), ncol=2,
                    frameon=False, prop=f_med, fontsize=12, columnspacing=1.8)
    for text in leg.get_texts():
        text.set_fontsize(12)
        text.set_color(INK_SECONDARY)

    # ---------- logo (bottom-right of the plot) ----------
    logo_path = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")
    if os.path.exists(logo_path):
        logo = plt.imread(logo_path)
        w = 0.095
        h = w * logo.shape[0] / logo.shape[1]  # square figure, no aspect fix-up
        logo_ax = fig.add_axes([0.95 - w - 0.01, 0.125 + 0.01, w, h], zorder=20)
        logo_ax.imshow(logo)
        logo_ax.axis("off")
    else:
        print(f"NOTE: no logo found at {logo_path} -- skipping logo placement.")

    # ---------- title / subtitle / attribution ----------
    init = parse_time(fdata["initialization_time"])
    span = args.start.strftime("%b %-d")
    if n_days > 1:
        span += "–" + args.end.strftime("%-d" if args.end.month == args.start.month else "%b %-d")
    lat, lon = fdata["lat"], fdata["lon"]
    fig.text(0.09, 0.915, f"{site['title']} Snow & Freezing Levels", fontproperties=f_bold,
             fontsize=27, color=INK)
    fig.text(0.09, 0.875, f"{span}, {args.end.year} • Every 3 hours, Pacific time • "
             "Shading: cold enough for snow",
             fontproperties=f_reg, fontsize=13.5, color=INK_SECONDARY)
    fig.text(0.52, 0.03, f"WindBorne WeatherMesh-6 Init {init:%Y-%m-%d %H}z • "
             f"{abs(lat):.2f}°{'N' if lat >= 0 else 'S'}, {abs(lon):.2f}°{'E' if lon >= 0 else 'W'}"
             " — Ingalls Weather",
             fontproperties=f_reg, fontsize=10, color=INK_SECONDARY, ha="center")

    fig.savefig(output, facecolor=fig.get_facecolor())
    print(f"saved {output}")
    for t, s, f0 in zip(ticks, snow[keep], frz[keep]):
        print(f"  {t:%a %b %-d %H:%M}  snow level {s:6,.0f} ft  freezing level {f0:6,.0f} ft")


if __name__ == "__main__":
    main()
