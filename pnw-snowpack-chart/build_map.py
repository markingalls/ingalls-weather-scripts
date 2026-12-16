"""
Washington + North Idaho snowpack map -- percent of median, by station
Ingalls Weather

Every NRCS SNOTEL station in Washington and North Idaho, colored by today's
snow water equivalent (SWE) as a percent of its 1991-2020 daily median,
plus the statewide (Washington) and North Idaho figures.

North Idaho = Idaho SNOTEL stations in the Panhandle and Clearwater
basins (HUC 170101 Kootenai, 170102 Pend Oreille, 170103 Spokane/Coeur
d'Alene/St. Joe, 170603 Clearwater).

Data: NRCS AWDB REST API, daily WTEQ with centralTendencyType=MEDIAN --
the same source and normals as fetch_snowpack.py. Regional figures use
NRCS's own index method, the same as fetch_snowpack.py: sum of today's SWE
over the sum of those same stations' medians, across stations reporting
today. Stations whose median for the day is under MIN_MEDIAN_IN are drawn
hollow and left out of nothing (they still count toward the regional
sums), since a percent of a near-zero median says little.

"Today" is the latest day at least half the stations have reported
(AWDB dates a daily value by the end of the day it covers).

Canvas defaults to 1236x812 px, a 2x render of a 618x406 slide
placeholder.

USAGE
    python3 build_map.py
    python3 build_map.py --date 2026-12-14
"""

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import requests
import matplotlib.patches
from shapely.geometry import shape
from shapely.ops import unary_union

import cartopy.crs as ccrs

THIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent
MAPS_DIR = REPO_ROOT / "maps"
LOGO_FILE = REPO_ROOT / "assets" / "ingalls_weather_logo.png"
OUTPUT_DIR = THIS_DIR / "output"
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"

DATA_URL = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data"
STATIONS_URL = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/stations"

N_IDAHO_HUCS = ("170101", "170102", "170103", "170603")
MIN_MEDIAN_IN = 1.0

LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = -124.85, -114.35, 45.45, 49.2
CENTER_LON, CENTER_LAT = -119.6, 47.3
TARGET_COUNTRIES = {"United States of America", "Canada"}

# NRCS's percent-of-median classes, dry (warm) to wet (cool).
CLASSES = [
    (0, 50, "#a50f15", "<50%"),
    (50, 70, "#ef6a2b", "50–69%"),
    (70, 90, "#f6c343", "70–89%"),
    (90, 110, "#4caf50", "90–109%"),
    (110, 130, "#7cc8e8", "110–129%"),
    (130, 150, "#2f7fc1", "130–149%"),
    (150, 1e9, "#1b3d8f", "≥150%"),
]

CITIES = [
    ("Seattle", -122.33, 47.61, "left"),
    ("Spokane", -117.43, 47.66, "left"),
    ("Yakima", -120.51, 46.60, "right"),
    ("Wenatchee", -120.31, 47.42, "right"),
    ("Coeur d'Alene", -116.78, 47.68, "right"),
]

DPI = 200
BG = "#f7f6f2"
INK = "#2b2a26"
INK_SECONDARY = "#5a584f"


def class_for(pct):
    for lo, hi, color, label in CLASSES:
        if lo <= pct < hi:
            return color
    return CLASSES[-1][2]


def fetch(end):
    trip = "*:WA:SNTL,*:ID:SNTL"
    stations = requests.get(STATIONS_URL, params={"stationTriplets": trip, "returnStationElements": "false"},
                            timeout=300).json()
    data = requests.get(DATA_URL, params={
        "stationTriplets": trip, "elements": "WTEQ", "duration": "DAILY",
        "beginDate": (end - timedelta(days=6)).isoformat(), "endDate": end.isoformat(),
        "centralTendencyType": "MEDIAN"}, timeout=300).json()
    meta = {}
    for s in stations:
        st, huc = s["stateCode"], s.get("huc") or ""
        if st == "WA":
            region = "WA"
        elif st == "ID" and huc.startswith(N_IDAHO_HUCS):
            region = "NID"
        else:
            continue
        meta[s["stationTriplet"]] = dict(name=s["name"], lat=s["latitude"], lon=s["longitude"],
                                         elev=s.get("elevation"), region=region)
    obs = {}
    for s in data:
        if s["stationTriplet"] not in meta or not s.get("data"):
            continue
        obs[s["stationTriplet"]] = {v["date"][:10]: (v.get("value"), v.get("median"))
                                   for v in s["data"][0].get("values", [])}
    return meta, obs


def pick_day(meta, obs, want=None):
    days = sorted({d for o in obs.values() for d in o}, reverse=True)
    if want:
        return want
    for d in days:
        n = sum(1 for o in obs.values() if d in o and o[d][0] is not None and o[d][1] is not None)
        if n >= 0.5 * len(meta):
            return d
    raise SystemExit("No well-reported day in the last week.")


def regional_pct(rows, region):
    sel = [r for r in rows if r["region"] == region]
    med = sum(r["median"] for r in sel)
    return (100 * sum(r["swe"] for r in sel) / med if med > 0 else None), len(sel)


def load_basemap():
    land = json.loads((MAPS_DIR / "land_slim.json").read_text())
    land_geoms = [shape(f["geometry"]).simplify(0.005) for f in land["features"] if f.get("geometry")]
    lakes = json.loads((MAPS_DIR / "states_lakes_slim.json").read_text())
    lake_geoms = [shape(f["geometry"]) for f in lakes["features"] if "Lake" in f["properties"].get("featurecla", "")]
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
        if not g.is_empty and g.distance(land_union) <= 0.02:
            states.append(g)
    return land_geoms, lake_geoms, states, country


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=None, help="Day to map (YYYY-MM-DD); default: latest well-reported.")
    ap.add_argument("--width-px", type=int, default=1236)
    ap.add_argument("--height-px", type=int, default=812)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    end = date.fromisoformat(args.date) if args.date else date.today()
    print("Fetching SNOTEL SWE + medians for WA and ID from NRCS AWDB ...")
    meta, obs = fetch(end)
    day = pick_day(meta, obs, args.date)
    rows = []
    for t, m in meta.items():
        v = obs.get(t, {}).get(day)
        if not v or v[0] is None or v[1] is None:
            continue
        rows.append({**m, "swe": float(v[0]), "median": float(v[1])})
    wa_pct, wa_n = regional_pct(rows, "WA")
    nid_pct, nid_n = regional_pct(rows, "NID")
    print(f"{day}: Washington {wa_pct:.0f}% of median ({wa_n} stations), "
          f"North Idaho {nid_pct:.0f}% ({nid_n} stations)")

    f_reg, f_med, f_semi, f_bold = (fm.FontProperties(fname=FONT_DIR + f) for f in
                                    ("Poppins-Regular.ttf", "Poppins-Medium.ttf",
                                     "Poppins-SemiBold.ttf", "Poppins-Bold.ttf"))
    W, H = args.width_px, args.height_px
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI)
    fig.patch.set_facecolor(BG)
    pc = ccrs.PlateCarree()
    proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                    satellite_height=4_000_000)

    side, top_px, bottom_px = 22, 104, 84
    ax = fig.add_axes([side / W, bottom_px / H, 1 - 2 * side / W, 1 - (top_px + bottom_px) / H], projection=proj)
    ax.set_extent([LON_MIN, LON_MAX, LAT_MIN, LAT_MAX], crs=pc)
    ax.patch.set_facecolor("white")
    land, lakes, states, country = load_basemap()
    ax.add_geometries(land, crs=pc, facecolor="#e3e1da", edgecolor="none", zorder=1)
    ax.add_geometries(lakes, crs=pc, facecolor="white", edgecolor="#b9b6ac", linewidth=0.5, zorder=2)
    ax.add_geometries(states, crs=pc, facecolor="none", edgecolor="#8a877d", linewidth=0.8, zorder=3)
    ax.add_geometries(country, crs=pc, facecolor="none", edgecolor="#5a584f", linewidth=1.0, zorder=3)

    for name, lo, la, pos in CITIES:
        ax.plot(lo, la, marker="s", markersize=2.6, color="#3b3a35", transform=pc, zorder=8)
        t = ax.text(lo + (0.1 if pos == "right" else -0.1), la, name, fontsize=7, fontproperties=f_med,
                    color="#3b3a35", ha="left" if pos == "right" else "right", va="center", transform=pc, zorder=8)
        t.set_path_effects([pe.withStroke(linewidth=1.3, foreground=(1, 1, 1, 0.75))])

    # Stations, lowest percent drawn last so dry spots aren't buried.
    good = [r for r in rows if r["median"] >= MIN_MEDIAN_IN]
    low = [r for r in rows if r["median"] < MIN_MEDIAN_IN]
    for r in low:
        ax.plot(r["lon"], r["lat"], marker="o", markersize=6, mfc="white", mec="#6f6c63", mew=1.0,
                transform=pc, zorder=9)
    for r in sorted(good, key=lambda r: -r["swe"] / r["median"]):
        ax.plot(r["lon"], r["lat"], marker="o", markersize=8.5, mfc=class_for(100 * r["swe"] / r["median"]),
                mec="white", mew=0.9, transform=pc, zorder=10)
    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.2)

    # Regional figures, in the header between the title and the logo.
    fig.canvas.draw()
    pos = ax.get_position()
    for i, (label, pct, sub) in enumerate([("Washington", wa_pct, "of median, statewide"),
                                           ("North Idaho", nid_pct, "of median")]):
        x = (630 + i * 250) / W
        fig.text(x, 1 - 4 / H, f"{pct:.0f}%", fontsize=19, fontproperties=f_bold,
                 color="#164f29", ha="left", va="top")
        fig.text(x, 1 - 62 / H, f"{label}", fontsize=7.4, fontproperties=f_semi, color=INK,
                 ha="left", va="top")
        fig.text(x, 1 - 81 / H, sub, fontsize=6.2, fontproperties=f_reg,
                 color=INK_SECONDARY, ha="left", va="top")

    # Legend strip below the map
    handles = [Line2D([], [], marker="o", linestyle="none", markersize=7.5, mfc=c, mec="white", mew=0.8, label=l)
               for _, _, c, l in CLASSES]
    handles.append(Line2D([], [], marker="o", linestyle="none", markersize=5.5, mfc="white", mec="#6f6c63",
                          mew=1.0, label=f"Median <{MIN_MEDIAN_IN:.0f}\""))
    leg = fig.legend(handles=handles, loc="center left", bbox_to_anchor=(pos.x0, 50 / H), ncol=len(handles),
                     frameon=False, prop=f_reg, handletextpad=0.05, columnspacing=0.6, borderaxespad=0)
    for t in leg.get_texts():
        t.set_fontsize(6.8)
        t.set_color(INK)
    fig.text(0.5, 8 / H, "Data: NRCS SNOTEL (AWDB), 1991–2020 daily median — Ingalls Weather", fontsize=6.4,
             fontproperties=f_reg, color="#8a887e", ha="center", va="bottom")

    d = date.fromisoformat(day)
    fig.text(side / W, 1 - 12 / H, "Snowpack, Percent of Median", fontsize=14, fontproperties=f_reg,
             color=INK, ha="left", va="top")
    fig.text(side / W, 1 - 58 / H,
             f"SNOTEL snow water equivalent, {d.day} {d.strftime('%b %Y')}",
             fontsize=7.8, fontproperties=f_reg, color=INK_SECONDARY, ha="left", va="top")
    if LOGO_FILE.exists():
        img = plt.imread(LOGO_FILE)
        lh = top_px - 22
        lw = lh * img.shape[1] / img.shape[0]
        lax = fig.add_axes([1 - (side + lw) / W, 1 - (10 + lh) / H, lw / W, lh / H])
        lax.imshow(img)
        lax.axis("off")

    out = args.out or OUTPUT_DIR / f"wa_n_idaho_snowpack_{day}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=BG, dpi=DPI)
    print(f"Saved {out} ({W}x{H}); {len(good)} sites colored, {len(low)} with median <{MIN_MEDIAN_IN}\"")


if __name__ == "__main__":
    main()
