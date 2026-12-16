"""
Tropical Pacific weekly SST anomaly map
Ingalls Weather

The last 7 days' mean sea surface temperature anomaly across the tropical
Pacific (120°E-80°W, 34°S-34°N), relative to the 1991-2020 daily normal,
with the Niño-3.4 box (5°S-5°N, 170°W-120°W) outlined and labeled with
its own 7-day mean anomaly.

Data: NOAA OISST v2.1 daily (0.25°), via NOAA PSL's THREDDS NetCDF Subset
Service -- sst.day.mean.<year>.nc for the week, and
sst.day.mean.ltm.1991-2020.nc for the matching days of the normal. Only
the map's box is downloaded. The newest ~2 weeks are preliminary.

Canvas defaults to 1234x750 px, a 2x render of a 617x375 slide
placeholder.

USAGE
    python3 build_sst_map.py                    # week ending on the latest day available
    python3 build_sst_map.py --end 2026-12-12   # week ending on a given day
"""

import argparse
import io
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.transforms import offset_copy
import numpy as np
import requests
import xarray as xr

import cartopy.crs as ccrs
from shapely.geometry import shape

REPO_ROOT = Path(__file__).resolve().parent.parent
THIS_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = THIS_DIR / "output"
COUNTRIES_FILE = REPO_ROOT / "maps" / "world_countries_50m.json"
LOGO_FILE = REPO_ROOT / "assets" / "ingalls_weather_logo.png"
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"

NCSS = "https://psl.noaa.gov/thredds/ncss/grid/Datasets/noaa.oisst.v2.highres"
HEADERS = {"User-Agent": "(ingallswx.com, contact@ingallswx.com)"}

LON_W, LON_E = 120.0, 280.0   # 120°E .. 80°W, 0-360
LAT_S, LAT_N = -34.0, 34.0  # a bit past 30° so the map fills the slide box
NINO34 = (190.0, 240.0, -5.0, 5.0)  # lon0, lon1, lat0, lat1
DAYS = 7

# Diverging anomaly scale, 0.5 °C steps out to ±5 °C (a super El Niño
# runs well past +4 °C off South America), white across ±0.5 °C.
LEVELS = np.arange(-5.0, 5.01, 0.5)
_neg = ["#053061", "#2166ac", "#4393c3", "#92c5de", "#d1e5f0"]
_pos = ["#fddbc7", "#f4a582", "#d6604d", "#b2182b", "#67001f", "#3d0012"]
CMAP = mcolors.ListedColormap(
    [mcolors.to_hex(mcolors.LinearSegmentedColormap.from_list("n", _neg)(t)) for t in np.linspace(0, 1, 9)]
    + ["#ffffff", "#ffffff"]
    + [mcolors.to_hex(mcolors.LinearSegmentedColormap.from_list("p", _pos)(t)) for t in np.linspace(0, 1, 9)])
CMAP.set_under("#021a3a")
CMAP.set_over("#26000b")
NORM = mcolors.BoundaryNorm(LEVELS, CMAP.N)

DPI = 200
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"
LAND = "#d9d6cc"

# House label style (see CLAUDE.md / blue-mountains-downslope-map).
NAME_FONTSIZE, VALUE_FONTSIZE, VALUE_GAP_PT = 12.5, 20, 7.0


def ncss(fname, t0, t1, decode_times=True):
    url = (f"{NCSS}/{fname}?var=sst&north={LAT_N}&south={LAT_S}&west={LON_W}&east={LON_E}"
           f"&horizStride=1&time_start={t0}&time_end={t1}&accept=netcdf")
    r = requests.get(url, headers=HEADERS, timeout=300)
    r.raise_for_status()
    return xr.open_dataset(io.BytesIO(r.content), engine="scipy", decode_times=decode_times)


def latest_day(year):
    """Newest day in PSL's file for this year (one grid cell, every day)."""
    url = (f"{NCSS}/sst.day.mean.{year}.nc?var=sst&north=0.2&south=0&west=200&east=200.2"
           f"&time_start={year}-01-01&time_end={year}-12-31&accept=netcdf")
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    t = xr.open_dataset(io.BytesIO(r.content), engine="scipy")["time"].values[-1]
    return datetime.fromisoformat(str(np.datetime_as_string(t, unit="D"))).date()


def weekly_anomaly(end):
    start = end - timedelta(days=DAYS - 1)
    obs = ncss(f"sst.day.mean.{end.year}.nc", start.isoformat(), end.isoformat())["sst"]
    if start.year != end.year:  # week straddles New Year
        prev = ncss(f"sst.day.mean.{start.year}.nc", start.isoformat(), f"{start.year}-12-31")["sst"]
        obs = xr.concat([prev, obs], dim="time")
    # Normal: the same days of year from the 365-day 1991-2020 mean
    # (Feb 29 maps onto Feb 28).
    doys = sorted({min((start + timedelta(days=i)).timetuple().tm_yday
                       - (1 if (start + timedelta(days=i)).month > 2
                          and (start + timedelta(days=i)).year % 4 == 0 else 0), 365)
                   for i in range(DAYS)})
    clim = ncss("sst.day.mean.ltm.1991-2020.nc", "0001-01-01", "0001-12-31", decode_times=False)["sst"]
    clim = clim.isel(time=[d - 1 for d in doys])
    anom = obs.mean("time") - clim.mean("time").values
    return anom, obs["time"].values


def nino34_mean(anom):
    lon0, lon1, lat0, lat1 = NINO34
    box = anom.sel(lat=slice(lat0, lat1), lon=slice(lon0, lon1))
    return float(box.weighted(np.cos(np.deg2rad(box["lat"]))).mean())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--end", default=None, help="Last day of the 7-day window (YYYY-MM-DD).")
    ap.add_argument("--width-px", type=int, default=1234)
    ap.add_argument("--height-px", type=int, default=750)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    end = date.fromisoformat(args.end) if args.end else latest_day(date.today().year)
    print(f"7-day window ending {end} ...")
    anom, times = weekly_anomaly(end)
    start = end - timedelta(days=DAYS - 1)
    n34 = nino34_mean(anom)
    print(f"Niño-3.4 7-day mean anomaly: {n34:+.2f} °C; domain range {float(anom.min()):+.1f} to {float(anom.max()):+.1f}")

    fp_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
    fp_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")
    fp_semi = fm.FontProperties(fname=FONT_DIR + "Poppins-SemiBold.ttf")
    fp_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")

    Wpx, Hpx = args.width_px, args.height_px
    fig = plt.figure(figsize=(Wpx / DPI, Hpx / DPI), dpi=DPI)
    fig.patch.set_facecolor(BG)
    pc = ccrs.PlateCarree()
    proj = ccrs.PlateCarree(central_longitude=180)

    left_px, right_px, top_px, bottom_px = 50, 22, 100, 150
    map_w = Wpx - left_px - right_px
    map_h = map_w * (LAT_N - LAT_S) / (LON_E - LON_W)
    if map_h > Hpx - top_px - bottom_px:
        map_h = Hpx - top_px - bottom_px
        map_w = map_h * (LON_E - LON_W) / (LAT_N - LAT_S)
    x0 = left_px
    bottom_px = Hpx - top_px - map_h  # map sits right under the title block
    ax = fig.add_axes([x0 / Wpx, bottom_px / Hpx, map_w / Wpx, map_h / Hpx], projection=proj)
    ax.set_extent([LON_W, LON_E, LAT_S, LAT_N], crs=pc)
    ax.patch.set_facecolor("white")

    lon = anom["lon"].values
    lat = anom["lat"].values
    ax.contourf(lon, lat, anom.values, levels=LEVELS, cmap=CMAP, norm=NORM, extend="both",
                transform=pc, zorder=1)

    countries = json.loads(COUNTRIES_FILE.read_text())
    geoms = [shape(f["geometry"]) for f in countries["features"] if f.get("geometry")]
    ax.add_geometries(geoms, crs=pc, facecolor=LAND, edgecolor="#8a877d", linewidth=0.35, zorder=3)

    # Equator + Niño-3.4 box
    ax.plot([LON_W, LON_E], [0, 0], color="#2b2a26", linewidth=0.5, alpha=0.35, linestyle=(0, (4, 3)),
            transform=pc, zorder=4)
    lon0, lon1, lat0, lat1 = NINO34
    ax.plot([lon0, lon1, lon1, lon0, lon0], [lat0, lat0, lat1, lat1, lat0], color="black",
            linewidth=1.3, transform=pc, zorder=5)

    # Light graticule, labeled along the bottom/left edges
    ax.gridlines(crs=pc, draw_labels=False, linewidth=0.3, color="#2b2a26", alpha=0.25,
                 xlocs=range(120, 290, 30), ylocs=range(-30, 31, 10), zorder=2)
    xt = list(range(120, 290, 30))
    ax.set_xticks(xt, crs=pc)
    ax.set_xticklabels([f"{x}°E" if x < 180 else ("180°" if x == 180 else f"{360 - x}°W") for x in xt])
    yt = list(range(-30, 31, 10))
    ax.set_yticks(yt, crs=pc)
    ax.set_yticklabels([f"{abs(y)}°{'S' if y < 0 else 'N'}" if y else "0°" for y in yt])
    ax.tick_params(length=2.5, width=0.6, pad=2)
    for tl in ax.get_xticklabels() + ax.get_yticklabels():
        tl.set_fontproperties(fp_reg)
        tl.set_fontsize(6.5)
        tl.set_color(INK_SECONDARY)
    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.2)

    # Niño-3.4 label in the house style: name on a 50% black box centered
    # on the box's center, value above it.
    cx, cy = (lon0 + lon1) / 2, (lat0 + lat1) / 2
    geo_tr = pc._as_mpl_transform(ax)
    t = ax.text(cx, cy, " Niño 3.4 ", fontsize=NAME_FONTSIZE, fontproperties=fp_semi, color="white",
                ha="center", va="center", zorder=101, transform=geo_tr,
                bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                          alpha=0.50, edgecolor="none"))
    t.set_path_effects([pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))])
    v = ax.text(cx, cy, f"{n34:+.1f}°", fontsize=VALUE_FONTSIZE, fontproperties=fp_bold, color="white",
                ha="center", va="bottom", zorder=102,
                transform=offset_copy(geo_tr, fig=fig, x=0, y=VALUE_GAP_PT, units="points"))
    v.set_path_effects([pe.withStroke(linewidth=2.2, foreground=(0, 0, 0, 0.9))])

    # Title block
    left = x0 / Wpx
    fig.text(left, 1 - 14 / Hpx, "Tropical Pacific Sea Surface Temperature Anomaly",
             fontsize=13.5, fontproperties=fp_reg, color=INK, ha="left", va="top")
    when = (f"{start.day}–{end.day} {end.strftime('%b %Y')}" if start.month == end.month
            else f"{start.day} {start.strftime('%b')}–{end.day} {end.strftime('%b %Y')}")
    fig.text(left, 1 - 58 / Hpx, f"7-day mean, {when}, vs 1991–2020 • NOAA OISST v2.1 (preliminary)",
             fontsize=8, fontproperties=fp_reg, color=INK_SECONDARY, ha="left", va="top")

    # Colorbar, centered below the map
    cb_w = 0.56 * map_w
    cb_y = bottom_px - 80
    cax = fig.add_axes([(Wpx - cb_w) / 2 / Wpx, cb_y / Hpx, cb_w / Wpx, 16 / Hpx])
    sm = matplotlib.cm.ScalarMappable(cmap=CMAP, norm=NORM)
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal", extend="both", ticks=np.arange(-5, 5.1, 1),
                      drawedges=False)
    cb.outline.set_linewidth(0.6)
    cb.ax.tick_params(length=2.5, width=0.6, pad=1.5)
    cb.ax.set_xticklabels([f"{t:+.0f}" if t else "0" for t in np.arange(-5, 5.1, 1)])
    for tl in cb.ax.get_xticklabels():
        tl.set_fontproperties(fp_reg)
        tl.set_fontsize(7)
        tl.set_color(INK_SECONDARY)
    fig.text((Wpx - cb_w) / 2 / Wpx - 0.012, (cb_y + 8) / Hpx, "Anomaly (°C)", fontsize=7.2,
             fontproperties=fp_med, color=INK_SECONDARY, ha="right", va="center")
    fig.text(0.5, 8 / Hpx, "NOAA OISST v2.1 via NOAA PSL — Ingalls Weather", fontsize=6.5,
             fontproperties=fp_reg, color="#8a887e", ha="center", va="bottom")

    if LOGO_FILE.exists():
        img = plt.imread(LOGO_FILE)
        lh = top_px - 26
        lw = lh * img.shape[1] / img.shape[0]
        lax = fig.add_axes([(x0 + map_w - lw) / Wpx, 1 - (12 + lh) / Hpx, lw / Wpx, lh / Hpx])
        lax.imshow(img)
        lax.axis("off")

    out = args.out or OUTPUT_DIR / f"tropical_pacific_sst_anom_{end.isoformat()}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=BG, dpi=DPI)
    print(f"Saved {out} ({Wpx}x{Hpx})")


if __name__ == "__main__":
    main()
