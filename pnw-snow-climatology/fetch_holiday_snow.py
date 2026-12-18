"""
Fetches every Thanksgiving's or Christmas's (--holiday) snowfall and snow
depth for every ACIS
station (the same backend behind xmacis.rcc-acis.org) inside the map's
bounding box -- WA/OR/ID plus the visible parts of BC, AB, MT, WY, UT,
NV, and CA, so the grid extends past the WA/OR/ID borders --
across the full period of record, and writes output/<holiday>_snow.json:
one entry per station with its location, elevation, and per-year snowfall
(inches) and snow depth (inches) on that year's holiday.

One ACIS MultiStnData call per year (the whole bbox at once, both
elements), so a full 1890-present pull is ~135 requests, run in a small
thread pool; takes several minutes. No API key required. Canadian
stations come through ACIS's GHCN-Daily feed (ECCC and CoCoRaHS-Canada
sites), so coverage north of the border is thinner than in the US.

The per-station "% of holidays with snow" is computed in build_holiday_snow_map.py
rather than here, so the threshold / metric / minimum-years settings can
change without re-fetching.

Holiday dates (see HOLIDAYS):
Christmas is December 25 every year.

Thanksgiving date (US, by year) -- see thanksgiving_date():
  - 1942-present: 4th Thursday of November (Congress, 1941).
  - 1939-1941: Roosevelt's "Franksgiving" -- the second-to-last Thursday
    of November, the federal date (roughly half of states, Idaho among
    them, kept the old last-Thursday date instead; the federal date is
    used here for all three states for consistency).
  - Before 1939: the last Thursday of November (Lincoln's 1863
    proclamation, followed by every president through 1938).

Data-quality note: COOP observers typically read their gauges once a day
around 7 AM local, and ACIS assigns that reading to the observation date.
So a COOP holiday snowfall value is really the 24 hours ending that
morning, not midnight-to-midnight (and its snow depth is a morning
reading -- which is exactly the "white Christmas morning" definition). First-order (ASOS/airport) stations are
true calendar-day values. That's the standard caveat for any COOP-based
day-of climatology -- worth knowing, not worth correcting.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import requests

BASE_URL = "https://data.rcc-acis.org/MultiStnData"
# Map frame (build_holiday_snow_map.py's LON/LAT_MIN/MAX) padded by its GRID_PAD_DEG,
# so stations just outside the frame still inform the grid at its edges.
BBOX = (-126.0, 40.45, -109.7, 50.25)  # lon_min, lat_min, lon_max, lat_max

FIRST_YEAR = 1890  # ACIS's daily COOP record in WA/OR/ID starts in the early 1890s

THIS_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = THIS_DIR / "output"


def thanksgiving_date(year):
    """US Thanksgiving for a given year (see module docstring)."""
    nov1 = date(year, 11, 1)
    first_thu = nov1 + timedelta(days=(3 - nov1.weekday()) % 7)
    thursdays = [first_thu + timedelta(weeks=i) for i in range(5) if (first_thu + timedelta(weeks=i)).month == 11]
    if year >= 1942:
        return thursdays[3]
    if 1939 <= year <= 1941:
        return thursdays[-2]
    return thursdays[-1]


def christmas_date(year):
    return date(year, 12, 25)


# holiday id -> function giving that year's date. build_holiday_snow_map.py
# holds each holiday's display names.
HOLIDAYS = {
    "thanksgiving": thanksgiving_date,
    "christmas": christmas_date,
}


def data_file(holiday):
    return OUTPUT_DIR / f"{holiday}_snow.json"


def parse_inches(v):
    """ACIS value -> float inches. 'T' (trace) -> 0.0 (not measurable),
    'M' / 'S' (missing / subsequent-accumulated) / anything else -> None.
    ACIS may also append a flag letter to a number (e.g. '1.0A' =
    accumulated over multiple days), which is treated as missing since it
    doesn't pin the value to the holiday itself."""
    if v == "T":
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fetch_year(holiday, year):
    day = HOLIDAYS[holiday](year).isoformat()
    params = {"bbox": ",".join(str(v) for v in BBOX), "sdate": day, "edate": day, "elems": "snow,snwd",
              "meta": "uid,name,state,ll,elev,sids"}
    for attempt in range(4):
        try:
            r = requests.post(BASE_URL, data={"params": json.dumps(params)}, timeout=120)
            r.raise_for_status()
            return year, day, r.json().get("data", [])
        except requests.RequestException:
            if attempt == 3:
                raise


def main():
    parser = argparse.ArgumentParser(description="Fetch Pacific Northwest holiday snow history from ACIS.")
    parser.add_argument("--holiday", choices=sorted(HOLIDAYS), default="thanksgiving")
    parser.add_argument("--first-year", type=int, default=FIRST_YEAR)
    parser.add_argument("--last-year", type=int, default=None,
                        help="Last holiday to include (default: the most recent one already past).")
    args = parser.parse_args()

    holiday_date = HOLIDAYS[args.holiday]
    today = date.today()
    last_year = args.last_year or (today.year if holiday_date(today.year) < today else today.year - 1)
    years = list(range(args.first_year, last_year + 1))

    stations = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for year, day, rows in pool.map(lambda y: fetch_year(args.holiday, y), years):
            n = 0
            for row in rows:
                meta = row["meta"]
                if "ll" not in meta:
                    continue
                snow, snwd = (parse_inches(v) for v in row["data"])
                if snow is None and snwd is None:
                    continue
                uid = str(meta["uid"])
                stn = stations.setdefault(uid, {
                    "name": meta.get("name", ""), "state": meta.get("state", ""),
                    "lon": meta["ll"][0], "lat": meta["ll"][1], "elev_ft": meta.get("elev"),
                    "sids": meta.get("sids", []), "years": {},
                })
                stn["years"][str(year)] = {"date": day, "snow": snow, "snwd": snwd}
                n += 1
            print(f"{day}: {n} stations reporting")

    out_file = data_file(args.holiday)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w") as f:
        json.dump({"holiday": args.holiday, "first_year": years[0], "last_year": years[-1], "bbox": BBOX,
                   "stations": stations}, f)
    print(f"Wrote {len(stations)} stations, {years[0]}-{years[-1]}, to {out_file}")


if __name__ == "__main__":
    main()
