"""
Render tide.json (from fetch_tide.py) as an observed vs. forecast tide chart.

    python build_chart.py            # -> output/seattle_tide_2026-12-28.png
"""
import argparse
import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")

FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# ---------- palette (same canvas/style as tri-cities-temp-chart) ----------
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
AXIS_COLOR = "#000000"
OBS_COLOR = "#164f29"
FCST_COLOR = "#c9531c"
FLOOD_COLOR = "#a3242b"


def turning_points(v, window=20, edge=5):
    """Indices of highs and lows: extremes within +/-window samples (2 h of
    6-minute data), skipping the first/last half hour, where the day's edge
    rather than the tide would make the extreme."""
    out = []
    for i in range(edge, len(v) - edge):
        lo = max(0, i - window)
        seg = v[lo:i + window + 1]
        if i - lo in (np.argmax(seg), np.argmin(seg)):
            out.append(i)
    return out


def main():
    ap = argparse.ArgumentParser(description="Render the tide gauge chart.")
    ap.add_argument("--input", default=os.path.join(HERE, "tide.json"))
    ap.add_argument("--output", help="default: output/<station>_tide_<date>.png")
    args = ap.parse_args()
    d = json.load(open(args.input))
    tz = ZoneInfo(d["tz"])

    def series(key):
        # naive local times, so matplotlib draws the axis on the local clock
        return ([datetime.fromisoformat(p["t"]).astimezone(tz).replace(tzinfo=None)
                 for p in d[key]], np.array([p["ft"] for p in d[key]]))

    obs_t, obs_v = series("observed")
    fc_t, fc_v = series("predicted")
    day = datetime.strptime(d["date"], "%Y-%m-%d")

    fig = plt.figure(figsize=(12, 8.3), dpi=200)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0.075, 0.10, 0.87, 0.70])
    ax.set_facecolor("white")
    ax.set_xlim(day, day + timedelta(days=1))
    top = max(obs_v.max(), fc_v.max(), *d["flood_ft"].values())
    ax.set_ylim(np.floor(min(obs_v.min(), fc_v.min()) - 1.9), np.ceil(top + 1.9))

    halo = [pe.withStroke(linewidth=2.5, foreground="white")]
    for name, ft in d["flood_ft"].items():
        ax.axhline(ft, color=FLOOD_COLOR, linewidth=1.0, linestyle=":", zorder=2)
        ax.annotate(f"{name.capitalize()} flood {ft:.1f} ft", xy=(1, ft),
                    xycoords=("axes fraction", "data"), xytext=(-4, 2 if name == "major" else -2),
                    textcoords="offset points", ha="right",
                    va="bottom" if name == "major" else "top",
                    fontproperties=f_reg, fontsize=9.5, color=INK_SECONDARY,
                    path_effects=halo, zorder=3)

    ax.plot(fc_t, fc_v, color=FCST_COLOR, linewidth=2.2, linestyle="--", dashes=(5, 2.5),
            zorder=4, label="Forecast tide (astronomical)")
    ax.plot(obs_t, obs_v, color=OBS_COLOR, linewidth=2.8, zorder=5, label="Observed water level")

    # Label each high and low. Observed runs outside at whichever end it is
    # beyond the forecast; the two labels go on opposite sides of the pair.
    for t, v, other_t, other_v, color, z in (
            (obs_t, obs_v, fc_t, fc_v, OBS_COLOR, 7), (fc_t, fc_v, obs_t, obs_v, FCST_COLOR, 6)):
        num = mdates.date2num(t)
        for i in turning_points(v):
            above = v[i] >= np.interp(num[i], mdates.date2num(other_t), other_v)
            ax.plot(t[i], v[i], "o", color=color, markersize=7, markeredgecolor="white",
                    markeredgewidth=1.4, zorder=z)
            ax.annotate(f"{v[i]:.1f} ft\n{t[i]:%H:%M}", xy=(t[i], v[i]),
                        xytext=(0, 9 if above else -9), textcoords="offset points",
                        ha="center", va="bottom" if above else "top",
                        fontproperties=f_med, fontsize=10.5, linespacing=0.95,
                        color=color, path_effects=halo, zorder=z + 2)

    # ---------- axes ----------
    ax.set_ylabel("Water Level (feet above MLLW)", fontproperties=f_med, fontsize=12, color=INK)
    ax.grid(axis="y", color="#000000", alpha=0.18, linewidth=0.8, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.set_major_locator(plt.MultipleLocator(2))
    ax.set_xticks([day + timedelta(hours=h) for h in range(0, 25, 3)])
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 25, 3)])
    ax.tick_params(axis="both", colors=AXIS_COLOR, length=4)
    for tick in ax.get_xticklabels() + ax.get_yticklabels():
        tick.set_fontproperties(f_reg)
        tick.set_color(INK_SECONDARY)
        tick.set_fontsize(10)

    pos = ax.get_position()
    handles, labels = ax.get_legend_handles_labels()
    leg = fig.legend(handles[::-1], labels[::-1], loc="lower left",
                     bbox_to_anchor=(pos.x0 - 0.006, pos.y1 + 0.008), ncol=2, frameon=False,
                     prop=f_reg, handlelength=2.6, columnspacing=1.8)
    for text in leg.get_texts():
        text.set_color(INK_SECONDARY)
        text.set_fontsize(10.5)

    # ---------- logo (bottom-right inside the plot) ----------
    if os.path.exists(LOGO_PATH):
        img = plt.imread(LOGO_PATH)
        w_in, h_in = fig.get_size_inches()
        w = 0.08 * pos.width
        h = w * w_in * img.shape[0] / img.shape[1] / h_in
        logo = fig.add_axes([pos.x1 - 0.009 - w, pos.y0 + 0.013, w, h], zorder=20)
        logo.imshow(img)
        logo.axis("off")
    else:
        print(f"NOTE: no logo found at {LOGO_PATH} -- skipping logo placement.")

    # ---------- text ----------
    fig.text(pos.x0, pos.y1 + 0.093, f"{d['name']} Tide: Observed vs. Forecast",
             fontproperties=f_bold, fontsize=22, color=INK)
    fig.text(pos.x0, pos.y1 + 0.058,
             f"{day:%A, %B} {day.day}, {day.year} • NOAA tide gauge {d['station']} • "
             f"Local time ({day.replace(hour=12, tzinfo=tz):%Z})",
             fontproperties=f_reg, fontsize=12, color=INK_SECONDARY)
    how = ("from NOAA tide predictions" if d["prediction_source"] == "api"
           else "computed from NOAA harmonic constituents")
    flood = " / NWS flood stages" if d["flood_ft"] else ""
    fig.text(pos.x0 + pos.width / 2, 0.02,
             f"NOAA CO-OPS (preliminary observations; forecast {how}){flood} — Ingalls Weather",
             fontproperties=f_reg, fontsize=9, color=INK_SECONDARY, ha="center")

    out = args.output or os.path.join(
        HERE, "output", f"{d['name'].lower().replace(' ', '_')}_tide_{d['date']}.png")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fig.savefig(out, facecolor=BG, bbox_inches="tight", pad_inches=0.15)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
