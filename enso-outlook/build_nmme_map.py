"""
NMME seasonal anomaly map -- Northwest
Ingalls Weather

Two side-by-side panels over Washington, Oregon and Idaho: the North
American Multi-Model Ensemble (NMME) ensemble-mean 3-month temperature
anomaly (°F) and precipitation anomaly (inches over the season), for one
season from one monthly run.

Data: NOAA CPC's realtime NMME ensemble-mean anomaly files (1° grid,
anomalies vs each model's own hindcast climatology):
    https://ftp.cpc.ncep.noaa.gov/NMME/realtime_anom/ENSMEAN/<YYYYMM>0800/
        NMME.tmp2m.<YYYYMM>.ENSMEAN.anom.nc   (K)
        NMME.prate.<YYYYMM>.ENSMEAN.anom.nc   (mm/s)
The season mean is the mean of its three target months; precipitation is
converted to a seasonal total (mm/s x seconds in each month, summed).
Contours are drawn from a bilinear 0.25° resample of the 1° grid purely
for a smoother look -- no detail is added.

Canvas defaults to 970x776 px, a 2x render of a 485x388 slide
placeholder.

USAGE
    python3 build_nmme_map.py                          # latest run, DJF (or next season)
    python3 build_nmme_map.py --run 202612 --season DJF
"""

import argparse
import calendar
import io
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import requests
import shapely
import xarray as xr
from scipy.interpolate import RegularGridInterpolator
from shapely.geometry import shape
from shapely.ops import unary_union

import cartopy.crs as ccrs

REPO_ROOT = Path(__file__).resolve().parent.parent
THIS_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = THIS_DIR / "output"
DATA_DIR = THIS_DIR / "data"
MAPS_DIR = REPO_ROOT / "maps"
LOGO_FILE = REPO_ROOT / "assets" / "ingalls_weather_logo.png"
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"

BASE = "https://ftp.cpc.ncep.noaa.gov/NMME/realtime_anom/ENSMEAN"
HEADERS = {"User-Agent": "(ingallswx.com, contact@ingallswx.com)"}

LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = -124.9, -114.2, 41.7, 49.3
CENTER_LON, CENTER_LAT = -119.5, 45.5
TARGET_COUNTRIES = {"United States of America", "Canada"}

SEASONS = {"DJF": 12, "JFM": 1, "FMA": 2, "MAM": 3, "AMJ": 4, "MJJ": 5,
           "JJA": 6, "JAS": 7, "ASO": 8, "SON": 9, "OND": 10, "NDJ": 11}  # first month

CITIES = [
    ("Seattle", -122.33, 47.61, "right"),
    ("Spokane", -117.43, 47.66, "left"),
    ("Portland", -122.68, 45.52, "right"),
    ("Boise", -116.20, 43.62, "left"),
    ("Tri-Cities", -119.28, 46.23, "right"),
]

DPI = 200
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"

TEMP_LEVELS = np.arange(-5, 5.01, 0.5)          # °F
PRCP_LEVELS = np.array([-3, -2.5, -2, -1.5, -1, -0.5, 0.5, 1, 1.5, 2, 2.5, 3])  # inches, white ±0.5


def _cmap_with_white(name, levels, white_halfwidth):
    """Discrete colormap from `name` with the bin(s) inside ±white_halfwidth white."""
    base = matplotlib.colormaps[name]
    mids = (levels[:-1] + levels[1:]) / 2
    span = max(abs(levels[0]), abs(levels[-1]))
    colors = [("#ffffff" if abs(m) < white_halfwidth else mcolors.to_hex(base(0.5 + 0.5 * m / span)))
              for m in mids]
    cmap = mcolors.ListedColormap(colors)
    cmap.set_under(mcolors.to_hex(base(0.0)))
    cmap.set_over(mcolors.to_hex(base(1.0)))
    return cmap, mcolors.BoundaryNorm(levels, cmap.N)


def latest_run():
    html = requests.get(BASE + "/", headers=HEADERS, timeout=60).text
    return sorted(re.findall(r'href="(\d{6})0800/"', html))[-1]


def models_in_run(run):
    html = requests.get(f"{BASE}/{run}0800/", headers=HEADERS, timeout=60).text
    return sorted({m for m in re.findall(rf'"([A-Za-z0-9_.]+)\.prate\.{run}\.ENSMEAN\.anom\.nc"', html)} - {"NMME"})


def fetch(var, run):
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"NMME.{var}.{run}.ENSMEAN.anom.nc"
    if not path.exists():
        url = f"{BASE}/{run}0800/NMME.{var}.{run}.ENSMEAN.anom.nc"
        print(f"Fetching {url} ...")
        r = requests.get(url, headers=HEADERS, timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    return xr.open_dataset(path, decode_times=False)["fcst"]


def season_targets(run, season):
    """(year, month) of the three target months, the first one on/after the run month."""
    ry, rm = int(run[:4]), int(run[4:])
    m0 = SEASONS[season]
    y0 = ry if m0 >= rm else ry + 1
    out = []
    for i in range(3):
        m = (m0 - 1 + i) % 12 + 1
        out.append((y0 + (m0 - 1 + i) // 12, m))
    return out


def target_index(da, year, month):
    # "months since 1960-01": 0 = Jan 1960
    want = (year - 1960) * 12 + (month - 1)
    idx = int(np.argmin(np.abs(da["target"].values - want)))
    if abs(da["target"].values[idx] - want) > 0.5:
        raise SystemExit(f"Target {year}-{month:02d} not in this run's leads.")
    return idx


def season_fields(run, season):
    targets = season_targets(run, season)
    t = fetch("tmp2m", run)
    p = fetch("prate", run)
    temp_f = np.mean([t.isel(target=target_index(t, y, m)).values for y, m in targets], axis=0) * 1.8
    prcp_in = np.sum([p.isel(target=target_index(p, y, m)).values * 86400 * calendar.monthrange(y, m)[1]
                      for y, m in targets], axis=0) / 25.4
    return t["lat"].values, t["lon"].values, temp_f, prcp_in, targets


def resample(lat, lon, field, step=0.25):
    order = np.argsort(lat)
    f = RegularGridInterpolator((lat[order], lon), field[order], method="linear")
    glat = np.arange(LAT_MIN - 2, LAT_MAX + 2, step)
    glon = np.arange(360 + LON_MIN - 2, 360 + LON_MAX + 2, step)
    gy, gx = np.meshgrid(glat, glon, indexing="ij")
    return glat, glon, f((gy, gx))


def sample(lat, lon, field, lat_c, lon_c):
    """Nearest native 1° grid point."""
    i = int(np.argmin(np.abs(lat - lat_c)))
    j = int(np.argmin(np.abs(lon - (lon_c % 360))))
    return field[i, j]


# Basemap -- same Natural Earth layers as the other PNW maps.
def load_basemap():
    land = json.loads((MAPS_DIR / "land_slim.json").read_text())
    land_geoms = [shape(f["geometry"]).simplify(0.01) for f in land["features"] if f.get("geometry")]
    lakes = json.loads((MAPS_DIR / "states_lakes_slim.json").read_text())
    lake_geoms = [shape(f["geometry"]) for f in lakes["features"]
                  if "Lake" in f["properties"].get("featurecla", "")]
    a0 = json.loads((MAPS_DIR / "admin0_boundary_lines.json").read_text())
    country = [shape(f["geometry"]).segmentize(0.5) for f in a0["features"]
               if f["properties"].get("adm0_left") in TARGET_COUNTRIES
               and f["properties"].get("adm0_right") in TARGET_COUNTRIES]
    a1 = json.loads((MAPS_DIR / "admin1_boundary_lines.json").read_text())
    buf = unary_union(country).buffer(0.08)
    land_union = unary_union(land_geoms)
    states = []
    for f in a1["features"]:
        if f["properties"].get("adm0_name") not in TARGET_COUNTRIES:
            continue
        g = shape(f["geometry"]).segmentize(0.5).difference(buf)
        if not g.is_empty and g.distance(land_union) <= 0.02:  # drop offshore maritime lines
            states.append(g)
    # Ocean mask: the anomaly fields cover the ocean too, where (especially
    # for precipitation) they're large and pull the eye off land.
    ocean = shapely.geometry.box(LON_MIN - 3, LAT_MIN - 3, LON_MAX + 3, LAT_MAX + 3).difference(land_union)
    return land_geoms, lake_geoms, states, country, ocean


def draw_panel(fig, rect, lat, lon, field, levels, ticks, cmap, norm, title, unit_fmt, cb_label, fonts, basemap):
    pc = ccrs.PlateCarree()
    proj = ccrs.LambertConformal(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                 standard_parallels=(43, 48))
    ax = fig.add_axes(rect, projection=proj)
    ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=pc)
    ax.patch.set_facecolor("white")
    glat, glon, gf = resample(lat, lon, field)
    ax.contourf(glon, glat, gf, levels=levels, cmap=cmap, norm=norm, extend="both", transform=pc, zorder=1)
    land, lakes, states, country, ocean = basemap
    ax.add_geometries([ocean], crs=pc, facecolor="#eef1f2", edgecolor="none", zorder=2)
    ax.add_geometries(land, crs=pc, facecolor="none", edgecolor="#3a3835", linewidth=0.6, zorder=3)
    ax.add_geometries(lakes, crs=pc, facecolor="none", edgecolor="#3a3835", linewidth=0.35, zorder=3)
    ax.add_geometries(states, crs=pc, facecolor="none", edgecolor="#3a3835", linewidth=0.6, zorder=3)
    ax.add_geometries(country, crs=pc, facecolor="none", edgecolor="#2b2a26", linewidth=0.8, zorder=3)
    f_reg, f_med, f_semi = fonts
    for name, lo, la, pos in CITIES:
        ax.plot(lo, la, marker="o", markersize=2.6, color="#2b2a26", mec="white", mew=0.5,
                transform=pc, zorder=10)
        kw = dict(right=dict(dx=0.12, dy=0, ha="left", va="center"),
                  left=dict(dx=-0.12, dy=0, ha="right", va="center"),
                  above=dict(dx=0, dy=0.09, ha="center", va="bottom"))[pos]
        t = ax.text(lo + kw["dx"], la + kw["dy"], name, fontsize=6.3, fontproperties=f_med, color=INK,
                    ha=kw["ha"], va=kw["va"], transform=pc, zorder=11)
        t.set_path_effects([pe.withStroke(linewidth=1.3, foreground=(1, 1, 1, 0.75))])
    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.0)

    fig.canvas.draw()
    pos = ax.get_position()
    fig.text(pos.x0, pos.y1 + 0.012, title, fontsize=9.5, fontproperties=f_semi, color=INK,
             ha="left", va="bottom")
    cax = fig.add_axes([pos.x0, pos.y0 - 0.058, pos.width, 0.022])
    sm = matplotlib.cm.ScalarMappable(cmap=cmap, norm=norm)
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal", extend="both", ticks=ticks)
    cb.outline.set_linewidth(0.5)
    cb.ax.tick_params(length=2, width=0.5, pad=1.2)
    cb.ax.set_xticklabels([unit_fmt(v) for v in ticks])
    for tl in cb.ax.get_xticklabels():
        tl.set_fontproperties(f_reg)
        tl.set_fontsize(6.2)
        tl.set_color(INK_SECONDARY)
    fig.text(pos.x0 + pos.width / 2, pos.y0 - 0.115, cb_label, fontsize=6.4, fontproperties=f_med,
             color=INK_SECONDARY, ha="center", va="top")
    return ax


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", default=None, help="Run month YYYYMM (default: latest on CPC's server).")
    ap.add_argument("--season", default="DJF", choices=list(SEASONS))
    ap.add_argument("--width-px", type=int, default=970)
    ap.add_argument("--height-px", type=int, default=776)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    run = args.run or latest_run()
    models = models_in_run(run)
    lat, lon, temp_f, prcp_in, targets = season_fields(run, args.season)
    mon = lambda y, m: calendar.month_abbr[m]
    season_label = f"{mon(*targets[0])}–{mon(*targets[-1])} {targets[0][0]}" + (
        f"–{str(targets[-1][0])[-2:]}" if targets[-1][0] != targets[0][0] else "")
    run_label = f"{calendar.month_name[int(run[4:])]} {run[:4]}"
    print(f"NMME run {run} ({len(models)} models: {', '.join(models)}), {season_label}")
    for name, lo, la, _ in CITIES:
        print(f"  {name:14s} {sample(lat, lon, temp_f, la, lo):+5.1f} °F  {sample(lat, lon, prcp_in, la, lo):+5.2f} in")

    fonts = tuple(fm.FontProperties(fname=FONT_DIR + f) for f in
                  ("Poppins-Regular.ttf", "Poppins-Medium.ttf", "Poppins-SemiBold.ttf"))
    W, H = args.width_px, args.height_px
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI)
    fig.patch.set_facecolor(BG)
    basemap = load_basemap()

    side, gap, top_px, bottom_px = 20, 22, 116, 128
    pw = (W - 2 * side - gap) / W
    ph = (H - top_px - bottom_px) / H
    tcmap, tnorm = _cmap_with_white("RdBu_r", TEMP_LEVELS, 0.5)
    pcmap, pnorm = _cmap_with_white("BrBG", PRCP_LEVELS, 0.5)
    draw_panel(fig, [side / W, bottom_px / H, pw / 2, ph], lat, lon, temp_f, TEMP_LEVELS, np.arange(-5, 6), tcmap, tnorm,
               "Temperature", lambda v: f"{v:+.0f}" if v else "0", "Anomaly (°F)", fonts, basemap)
    draw_panel(fig, [side / W + pw / 2 + gap / W, bottom_px / H, pw / 2, ph], lat, lon, prcp_in,
               PRCP_LEVELS, np.arange(-3, 4), pcmap, pnorm, "Precipitation", lambda v: f"{v:+g}" if v else "0", "Anomaly (inches, season total)",
               fonts, basemap)

    f_reg = fonts[0]
    fig.text(side / W, 1 - 12 / H, f"NMME {season_label.split(' ')[0]} Outlook", fontsize=13.5,
             fontproperties=f_reg, color=INK, ha="left", va="top")
    fig.text(side / W, 1 - 56 / H,
             f"{len(models)}-model ensemble mean, {run_label} run • vs model normals",
             fontsize=7.4, fontproperties=f_reg, color=INK_SECONDARY, ha="left", va="top")
    fig.text(0.5, 8 / H, "NOAA CPC North American Multi-Model Ensemble — Ingalls Weather", fontsize=6,
             fontproperties=f_reg, color="#8a887e", ha="center", va="bottom")
    if LOGO_FILE.exists():
        img = plt.imread(LOGO_FILE)
        lh = 74
        lw = lh * img.shape[1] / img.shape[0]
        lax = fig.add_axes([1 - (side + lw) / W, 1 - (12 + lh) / H, lw / W, lh / H])
        lax.imshow(img)
        lax.axis("off")

    out = args.out or OUTPUT_DIR / f"nmme_{args.season.lower()}_{run}_northwest.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=BG, dpi=DPI)
    print(f"Saved {out} ({W}x{H})")


if __name__ == "__main__":
    main()
