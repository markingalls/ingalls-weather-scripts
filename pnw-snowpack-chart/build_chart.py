import argparse
import json
import os
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.dates as mdates
import matplotlib.patheffects as pe
import numpy as np

# ---------- fonts ----------
# Poppins comes from setup.sh (it isn't packaged for apt); fall back to
# Montserrat, same as droplet/tri-cities-7day-forecast, so a bare environment still
# renders instead of crashing.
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

# ---------- palette (same canvas/style as droplet/850-700-temp-chart / tri-cities-temp-chart) ----------
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
GRID_COLOR = "#000000"
AXIS_COLOR = "#000000"

# Forest green for "this year" -- the same primary-data-line hue the other
# charts use (the pine tree in the Ingalls Weather logo).
SWE_COLOR = "#164f29"

# Warm amber for the climatology (median) line, as in the other charts.
# Both curves are drawn as lines only, with no fill underneath.
CLIMO_LINE = "#c9531c"

# z-order layering, back to front: gridlines -> median line -> this year's line -> labels.
Z_GRID = 2
Z_MEDIAN = 4
Z_SWE = 5


def parse_args():
    ap = argparse.ArgumentParser(description="Render the Pacific Northwest snowpack chart.")
    ap.add_argument("--input", default="snowpack.json")
    ap.add_argument("--output", default="pnw_snowpack_chart.png")
    ap.add_argument("--width-px", type=int, default=None,
                    help="Exact output size for a slide (e.g. 1236); type and lines scale to fit. "
                         "Default: the standard 12x8.3 in Instagram chart.")
    ap.add_argument("--height-px", type=int, default=None)
    ap.add_argument("--square", action="store_true",
                    help="2160x2160 square for social posts, with larger type.")
    args = ap.parse_args()
    if args.square:
        if args.width_px or args.height_px:
            ap.error("--square can't be combined with --width-px/--height-px")
        args.width_px = args.height_px = 2160
    return args


def main():
    args = parse_args()
    data = json.load(open(args.input))

    norm_dates = [datetime.fromisoformat(r["date"]) for r in data["median"]]
    median_vals = np.array([r["median_swe_in"] for r in data["median"]])

    obs = data["observed"]
    obs_dates = [datetime.fromisoformat(r["date"]) for r in obs]
    obs_vals = np.array([np.nan if r["swe_in"] is None else r["swe_in"] for r in obs])

    wy = data["water_year"]

    # Show Oct 1 .. Aug 1 only -- by August the median is effectively zero,
    # so the last two months of the water year are just a flat line.
    x_end = datetime(wy, 8, 1)
    keep = [i for i, d in enumerate(norm_dates) if d <= x_end]
    norm_dates = [norm_dates[i] for i in keep]
    median_vals = median_vals[keep]
    obs_keep = [i for i, d in enumerate(obs_dates) if d <= x_end]
    obs = [obs[i] for i in obs_keep]
    obs_dates = [obs_dates[i] for i in obs_keep]
    obs_vals = obs_vals[obs_keep]

    latest = obs[-1]
    latest_date = obs_dates[-1]
    peak = data["median_peak"]
    peak_date = datetime.fromisoformat(peak["date"])

    # ---------- figure (same footprint as the other charts) ----------
    sized = args.width_px is not None
    if sized:
        fig_w_in = args.width_px / 200
        fig_h_in = (args.height_px or round(args.width_px * 8.3 / 12)) / 200
        # Type scales less than the canvas so it stays readable on a slide.
        FS = 1.2 if args.square else max(0.62, (fig_w_in / 12) ** 0.55)
    else:
        fig_w_in, fig_h_in, FS = 12, 8.3, 1.0
    fig = plt.figure(figsize=(fig_w_in, fig_h_in), dpi=200)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0.095, 0.085, 0.865, 0.765] if args.square else
                      [0.10, 0.10, 0.86, 0.64] if sized else [0.075, 0.10, 0.87, 0.65])
    ax.set_facecolor("white")

    median_label = f"Median ({data['normals_period']})"
    obs_label = f"WY{wy} (Oct 1 – {latest_date.strftime('%b %-d')})"

    ax.plot(norm_dates, median_vals, color=CLIMO_LINE, linewidth=2.2 * FS, linestyle="--",
            dashes=(6, 3), zorder=Z_MEDIAN, label=median_label)

    ax.plot(obs_dates, obs_vals, color=SWE_COLOR, linewidth=2.8 * FS, zorder=Z_SWE,
            solid_capstyle="round", label=obs_label)
    ax.plot([latest_date], [obs_vals[-1]], marker="o", markersize=7 * FS, color=SWE_COLOR,
            markeredgecolor="white", markeredgewidth=1.4, zorder=Z_SWE + 1)

    # ---------- y-axis: 0 .. a bit above the taller of the two curves ----------
    ymax = float(np.nanmax(np.concatenate([median_vals, obs_vals])))
    ax.set_ylim(0, ymax * 1.14)

    # ---------- labels ----------
    label_stroke = [pe.withStroke(linewidth=3 * FS, foreground="white")]

    # latest value + percent of median, offset up-and-right of the point
    # (flipped to the left once the season is far enough along that the
    # label would run off the right edge)
    pct = latest.get("pct_of_median")
    latest_text = f"{obs_vals[-1]:.1f}\" SWE"
    if pct is not None:
        latest_text += f"\n{pct:.0f}% of median"
    season_frac = (latest_date - norm_dates[0]) / (norm_dates[-1] - norm_dates[0])
    on_right = season_frac < 0.8
    # While the snowpack is building (first ~80% of the season), sit the
    # label just right of the point, centered on it -- in the open space
    # under the rising median curve. Later in the season, when the point
    # is near the right edge, hang it left of the point instead, above or
    # below depending on where the line is.
    above = obs_vals[-1] < 0.5 * ymax
    if on_right:
        offset, ha, va = (12 * FS, -8 * FS), "left", "center"
    else:
        offset, ha, va = (-10 * FS, (100 if above else -60) * FS), "right", ("bottom" if above else "top")
    txt = ax.annotate(latest_text, xy=(latest_date, obs_vals[-1]),
                       xytext=offset, textcoords="offset points", ha=ha, va=va,
                       fontproperties=f_med, fontsize=11.5 * FS, color=SWE_COLOR,
                       linespacing=1.25, zorder=Z_SWE + 2,
                       # a leader line only when the label sits away from the point
                       arrowprops=None if on_right else
                       dict(arrowstyle="-", color=SWE_COLOR, lw=0.9 * FS, shrinkA=2, shrinkB=5))
    txt.set_path_effects(label_stroke)

    # median-peak callout
    ax.plot([peak_date], [peak["median_swe_in"]], marker="o", markersize=5.5 * FS, color=CLIMO_LINE,
            markeredgecolor="white", markeredgewidth=1.2, zorder=Z_MEDIAN + 0.5)
    ptxt = ax.annotate(f"Median peak {peak['median_swe_in']:.1f}\" ({peak_date.strftime('%b %-d')})",
                        xy=(peak_date, peak["median_swe_in"]), xytext=(0, 10), textcoords="offset points",
                        ha="center", va="bottom", fontproperties=f_med, fontsize=10 * FS,
                        color=CLIMO_LINE, zorder=Z_MEDIAN + 0.5)
    ptxt.set_path_effects(label_stroke)

    # ---------- axes styling ----------
    ax.set_ylabel("Snow Water Equivalent (in)", fontproperties=f_med, fontsize=12 * FS, color=INK)
    ax.set_axisbelow(False)
    ax.grid(axis="y", color=GRID_COLOR, alpha=0.25, linewidth=0.9 * FS, zorder=Z_GRID)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(AXIS_COLOR)
        ax.spines[spine].set_linewidth(1.0)

    # full water year on the x-axis, Oct 1 .. Sep 30, month ticks
    ax.set_xlim(norm_dates[0], norm_dates[-1])
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    ax.tick_params(axis="both", colors=AXIS_COLOR, labelsize=10 * FS, length=4)
    for tick in ax.get_xticklabels():
        tick.set_fontproperties(f_reg)
        tick.set_color(INK_SECONDARY)
        tick.set_fontsize(10 * FS)
        tick.set_rotation(0)
    for tick in ax.get_yticklabels():
        tick.set_fontproperties(f_reg)
        tick.set_color(INK_SECONDARY)
        tick.set_fontsize(10 * FS)

    fig.canvas.draw()
    axpos = ax.get_position()
    left_x, top_y = axpos.x0, axpos.y1
    center_x = (axpos.x0 + axpos.x1) / 2

    # ---------- legend (horizontal strip above the plot, out of the data's way) ----------
    handles, labels = ax.get_legend_handles_labels()
    order = [obs_label, median_label]
    by_label = dict(zip(labels, handles))
    leg = fig.legend([by_label[l] for l in order], order,
                      loc="lower left", bbox_to_anchor=(left_x, top_y + 0.012),
                      bbox_transform=fig.transFigure, ncol=len(order), frameon=False,
                      prop=f_reg, fontsize=10.5 * FS, handlelength=1.6, columnspacing=1.6)
    for text in leg.get_texts():
        text.set_color(INK_SECONDARY)
        text.set_fontsize(10.5 * FS)  # prop= overrides fontsize=, so set it here

    # ---------- logo (top-right inside the plot, clear of the median peak) ----------
    LOGO_PATH = "../assets/ingalls_weather_logo.png"
    if os.path.exists(LOGO_PATH):
        logo_img = plt.imread(LOGO_PATH)
        img_h, img_w = logo_img.shape[0], logo_img.shape[1]
        fig_w_in, fig_h_in = fig.get_size_inches()
        dpi = fig.get_dpi()
        inset_px = 22 * FS
        inset_x = inset_px / (fig_w_in * dpi)
        inset_y = inset_px / (fig_h_in * dpi)

        logo_width_fig = 0.08 * (axpos.x1 - axpos.x0)
        logo_width_in = logo_width_fig * fig_w_in
        logo_height_in = logo_width_in * (img_h / img_w)
        logo_height_fig = logo_height_in / fig_h_in

        logo_x0 = axpos.x1 - inset_x - logo_width_fig
        logo_y0 = axpos.y1 - inset_y - logo_height_fig
        logo_ax = fig.add_axes([logo_x0, logo_y0, logo_width_fig, logo_height_fig], zorder=20)
        logo_ax.imshow(logo_img)
        logo_ax.axis("off")
    else:
        print(f"NOTE: no logo found at {LOGO_PATH} -- skipping logo placement.")

    # ---------- title / subtitle ----------
    subtitle_y = top_y + (0.064 if args.square else 0.088 if sized else 0.058)
    title_y = subtitle_y + (0.034 if args.square else 0.05 if sized else 0.035)
    title = f"{data['label']} Snowpack — Water Year {wy}"
    fig.text(left_x, title_y, title, fontproperties=f_bold, fontsize=22 * FS, color=INK)
    states = data.get("states", [])
    where = (" in " + ", ".join(states[:-1]) + " & " + states[-1]) if len(states) > 1 else ""
    subtitle = f"{data['n_stations']} stations{where} • Through {latest_date.strftime('%b %-d, %Y')}"
    fig.text(left_x, subtitle_y, subtitle, fontproperties=f_reg, fontsize=12 * FS, color=INK_SECONDARY)

    # ---------- attribution ----------
    sources = "NRCS SNOTEL"
    if "BC" in data["states"]:
        sources += " & BC River Forecast Centre"
    fig.text(center_x, 0.015, f"Data: {sources} — Ingalls Weather",
              fontproperties=f_reg, fontsize=9 * FS, color=INK_SECONDARY, ha="center")

    if sized:  # exact pixel size for a slide placeholder
        plt.savefig(args.output, facecolor=fig.get_facecolor())
    else:
        plt.savefig(args.output, facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.15)
    print(f"saved {args.output}")


if __name__ == "__main__":
    main()
