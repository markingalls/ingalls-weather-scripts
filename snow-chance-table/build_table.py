"""
Snow chance every 3 hours for a list of cities, from the National Weather
Service's gridded forecast (api.weather.gov, no key needed). One row per
city, one column per 3 hours. Look and fonts follow tri-cities-day-table/.

The number is NWS's probability of precipitation (PoP). NWS issues PoP in
6-hour blocks, so neighboring columns in the same block share a value. The
precip type comes from NWS's own weather grid: rain mixed in gets a raindrop
+ snowflake icon, rain only gets a dash (no snow chance).
"""
import argparse
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_semi = fm.FontProperties(fname=FONT_DIR + "Poppins-SemiBold.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
ICON_FONT = fm.FontProperties(
    fname=os.path.join(HERE, "../tri-cities-day-table/fonts/easy_weather_icons_font.ttf"))
RAINDROP, SNOWFLAKE = chr(0xea0c), chr(0xe9a6)

BG, INK, INK_SECONDARY = "#f7f6f2", "#2b2a26", "#5a584f"
CARD_EDGE, GREEN = "#d8d5cc", "#164f29"
COLOR_RAIN, COLOR_SNOW = "#2f6fb0", "#2b7fb0"
# White to mid blue: dark enough to rank cells, light enough for dark numbers.
CMAP = LinearSegmentedColormap.from_list("snow", ["#ffffff", "#d9ebf6", "#7fbde3"])

HEADERS = {"User-Agent": "weather-table-script", "Accept": "application/geo+json"}
CITIES = [
    ("Boise", 43.615, -116.202),
    ("Mountain Home", 43.133, -115.691),
    ("Twin Falls", 42.563, -114.461),
    ("Pocatello", 42.871, -112.446),
    ("Idaho Falls", 43.492, -112.034),
    ("Rexburg", 43.826, -111.790),
]
SNOW_TYPES = {"snow", "snow_showers", "blowing_snow"}
RAIN_TYPES = {"rain", "rain_showers", "drizzle", "freezing_rain", "freezing_drizzle", "sleet"}


def get(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()["properties"]


def parse_interval(valid_time):
    """'2027-01-03T12:00:00+00:00/P1DT6H' -> (start, end)."""
    start, dur = valid_time.split("/")
    start = datetime.fromisoformat(start)
    days, _, hours = dur[1:].partition("T")
    n_days = int(days[:-1]) if days else 0
    n_hours = int(hours.split("H")[0]) if "H" in hours else 0
    return start, start + timedelta(days=n_days, hours=n_hours)


def overlapping(grid, field, start, end):
    out = []
    for v in grid.get(field, {}).get("values", []):
        a, b = parse_interval(v["validTime"])
        if a < end and b > start and v["value"] is not None:
            out.append(v["value"])
    return out


def snow_chance(grid, when):
    """(pop %, type) for the 3 hours centered on the column: hour-1 to
    hour+2, which tiles NWS's 05/11/17/23 Mountain Standard blocks exactly."""
    start, end = when - timedelta(hours=1), when + timedelta(hours=2)
    pops = overlapping(grid, "probabilityOfPrecipitation", start, end)
    if not pops:
        return None
    types = {w["weather"] for v in overlapping(grid, "weather", start, end) for w in v if w["weather"]}
    snow, rain = bool(types & SNOW_TYPES), bool(types & RAIN_TYPES)
    if not (snow or rain):
        # NWS names no weather under about 15%: go by its snow level instead.
        levels = overlapping(grid, "snowLevel", start, end)
        snow = bool(levels) and min(levels) <= grid["elevation"]["value"]
        rain = not snow
    return max(pops), "mix" if snow and rain else "snow" if snow else "rain"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--start", required=True, help="first column, local, e.g. 2027-01-03T06")
    ap.add_argument("--end", required=True, help="end of window, local, e.g. 2027-01-04T20")
    ap.add_argument("--city", action="append", metavar="NAME,LAT,LON",
                    help="repeat per city; default is the six southern Idaho cities")
    ap.add_argument("--region", default="Southern Idaho")
    ap.add_argument("--tz", default="America/Boise")
    ap.add_argument("--output", default=os.path.join(HERE, "output", "snow_chance.png"))
    args = ap.parse_args()

    tz = ZoneInfo(args.tz)
    t = datetime.fromisoformat(args.start + ":00").replace(tzinfo=tz)
    end = datetime.fromisoformat(args.end + ":00").replace(tzinfo=tz)
    times = []
    while t < end:
        times.append(t)
        t += timedelta(hours=3)
    cities = CITIES
    if args.city:
        cities = [(n, float(a), float(b)) for n, a, b in (c.rsplit(",", 2) for c in args.city)]

    rows, issued = [], []
    for name, lat, lon in cities:
        grid = get(get(f"https://api.weather.gov/points/{lat},{lon}")["forecastGridData"])
        issued.append(datetime.fromisoformat(grid["updateTime"]).astimezone(tz))
        rows.append((name, [snow_chance(grid, w) for w in times]))
        print(f"{name:14}", issued[-1].strftime("%d %b %H:%M"),
              " ".join(f"{w:%a%H}={'—' if c is None else f'{c[0]}{c[1][0]}'}"
                       for w, c in zip(times, rows[-1][1])))

    fig = plt.figure(figsize=(10.8, 10.8 * 0.8), dpi=200, facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    LEFT, RIGHT, X0, GUT, DAY_GAP = 0.035, 0.97, 0.187, 0.006, 0.014
    TOP, BOTTOM, ROW_GAP = 0.755, 0.115, 0.012
    n = len(times)
    breaks = sum(a.date() != b.date() for a, b in zip(times, times[1:]))
    cw = (RIGHT - X0 - (n - 1) * GUT - breaks * DAY_GAP) / n
    rh = (TOP - BOTTOM - (len(rows) - 1) * ROW_GAP) / len(rows)
    xs, x = [], X0
    for i, w in enumerate(times):
        if i and w.date() != times[i - 1].date():
            x += DAY_GAP
        xs.append(x)
        x += cw + GUT

    for d in sorted({w.date() for w in times}):
        cols = [i for i, w in enumerate(times) if w.date() == d]
        a, b = xs[cols[0]], xs[cols[-1]] + cw
        ax.text((a + b) / 2, 0.832, d.strftime("%A, %B %-d"), ha="center", va="center",
                fontproperties=f_bold, fontsize=15, color=GREEN)
        ax.plot([a, b], [0.808, 0.808], color=GREEN, lw=1.5)
    for x, w in zip(xs, times):
        ax.text(x + cw / 2, 0.782, w.strftime("%H:%M"), ha="center", va="center",
                fontproperties=f_semi, fontsize=11.5, color=INK)

    any_mix = any_rain = False
    for r, (name, cells) in enumerate(rows):
        y0 = TOP - (r + 1) * rh - r * ROW_GAP
        mid = y0 + rh / 2
        ax.text(LEFT, mid, name.replace(" ", "\n"), ha="left", va="center", linespacing=1.05,
                fontproperties=f_bold, fontsize=15, color=INK)
        for x, c in zip(xs, cells):
            show = c is not None and c[1] != "rain"
            any_rain |= c is not None and c[1] == "rain"
            pct = round(c[0] / 5) * 5 if show else 0
            ax.add_patch(FancyBboxPatch((x, y0), cw, rh, boxstyle="round,pad=0,rounding_size=0.008",
                                        facecolor=CMAP(pct / 100), edgecolor=CARD_EDGE, lw=1))
            cx = x + cw / 2
            mix = show and c[1] == "mix"
            any_mix |= mix
            ax.text(cx, mid - (0.014 if mix else 0), f"{pct}%" if show else "—",
                    ha="center", va="center", fontproperties=f_bold, fontsize=14.5,
                    color=INK if pct >= 15 else INK_SECONDARY)
            if mix:
                ax.text(cx - 0.011, mid + 0.021, RAINDROP, ha="center", va="center",
                        fontproperties=ICON_FONT, fontsize=12, color=COLOR_RAIN)
                ax.text(cx + 0.011, mid + 0.021, SNOWFLAKE, ha="center", va="center",
                        fontproperties=ICON_FONT, fontsize=12, color=COLOR_SNOW)

    logo = plt.imread(os.path.join(HERE, "../assets/ingalls_weather_logo.png"))
    lh = 0.087
    lw = lh * 0.8 * logo.shape[1] / logo.shape[0]
    lax = fig.add_axes([LEFT, 0.885, lw, lh])
    lax.imshow(logo)
    lax.axis("off")
    tx = LEFT + lw + 0.018
    fig.text(tx, 0.938, f"{args.region} Snow Chance", fontproperties=f_bold, fontsize=25, color=INK)
    fig.text(tx, 0.900, f"Every 3 hours, Mountain Time • NWS forecast updated {max(issued):%d %B %Y %H:%M}"
             if args.tz == "America/Boise" else
             f"Every 3 hours, {times[0]:%Z} • NWS forecast updated {max(issued):%d %B %Y %H:%M}",
             fontproperties=f_reg, fontsize=12, color=INK_SECONDARY)

    if any_mix:
        ax.text(LEFT + 0.008, 0.079, RAINDROP, ha="center", va="center",
                fontproperties=ICON_FONT, fontsize=12, color=COLOR_RAIN)
        ax.text(LEFT + 0.030, 0.079, SNOWFLAKE, ha="center", va="center",
                fontproperties=ICON_FONT, fontsize=12, color=COLOR_SNOW)
        ax.text(LEFT + 0.047, 0.078, "Rain may mix in: chance is for rain or snow", va="center",
                fontproperties=f_reg, fontsize=10.5, color=INK_SECONDARY)
    if any_rain:
        ax.text(RIGHT, 0.078, "— Rain only or no data", va="center", ha="right",
                fontproperties=f_reg, fontsize=10.5, color=INK_SECONDARY)
    ax.text(0.5, 0.038, "NWS sets these chances in 6-hour blocks, so neighboring times often match"
            " • Ingalls Weather", ha="center", va="center",
            fontproperties=f_reg, fontsize=9.5, color=INK_SECONDARY)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    fig.savefig(args.output, facecolor=BG)
    print("saved", args.output)


if __name__ == "__main__":
    main()
