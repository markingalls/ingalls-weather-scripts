"""
Fetches each ACIS station's first measurable snowfall date for every
snow season (July 1 - June 30) across its full period of record, for
every station inside the map's bounding box -- WA/OR/ID plus the visible
parts of BC, AB, MT, WY, UT, NV, and CA -- and writes
output/first_snowfall.json: per station, location, elevation, and per
season the first date with daily snowfall >= 0.1" (or null for a season
with no measurable snow) plus two missing-day counts: the whole season,
and Sep 1 - Jun 30 only (see below).

ACIS does the per-season reduction server-side (the same backend behind
xmACIS's "first/last dates" tools): a yearly interval of 365 days ending
each June 30, reduced with first_ge_0.1 and the missing-day count added. A second
element counts missing days over the last 304 days of each window (Sep 1 -
Jun 30): many COOP stations don't report snowfall at all in July and
August, so the whole-season count would throw out good seasons, while a
gap in the fall would let an early snow go unseen -- the Sep-Jun count is
the one build_first_snowfall_map.py screens on.
So each station-season is one small value instead of 365 daily readings.
A full 1890-present pull over the bbox is ~14 MultiStnData requests of
10 seasons each, run in a small thread pool; takes several minutes. No API
key required.

Season handling:
  - A season is labeled by the year it starts in (the 2025-26 season runs
    2025-07-01 through 2026-06-30). The 365-day window drops July 1 in
    seasons containing Feb 29, which can't matter for first snowfall.
  - Only complete seasons are fetched: the current one is skipped until
    it ends June 30.
  - Whether a season's missing days make it unusable is decided in
    build_first_snowfall_map.py (MAX_MISSING_*), not here, so that rule can change
    without re-fetching.

Canadian stations come through ACIS's GHCN-Daily feed (ECCC and
CoCoRaHS-Canada sites).

Normals-period detail (--normals-daily): for the 1991-2020 normals seasons
build_first_snowfall_map.py actually uses, the script also pulls daily Sep 1 - Jun 30
snowfall (one request per season) and adds "missing_to_first" to each of
those station-seasons: missing days from Sep 1 up to the first snow (or
through Jun 30 when there was none). Only those days can hide an earlier
first snow, so a gap later in the winter no longer throws a season out.
Run it after the main fetch; it updates output/first_snowfall.json in
place (about 30 requests, a few minutes).

Data-quality note: COOP observers typically read their gauges once a day
around 7 AM local, and ACIS assigns that reading to the observation date,
so a COOP first-snow date can be the morning after the snow actually
fell. That's a fraction of a day against an average spread over weeks --
not worth correcting.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import requests

BASE_URL = "https://data.rcc-acis.org/MultiStnData"

# Same padded bbox as build_thanksgiving_snow_map.py -- the map
# frame plus 1 deg, so stations just outside the frame still inform the
# grid at its edges.
BBOX = (-126.0, 40.45, -109.7, 50.25)  # lon_min, lat_min, lon_max, lat_max

FIRST_SEASON = 1890      # season start year; ACIS's daily COOP record here starts in the early 1890s
SEASONS_PER_REQUEST = 10
SNOW_THRESHOLD_IN = 0.1

NORMALS_FIRST_SEASON = 1991   # 1991-92 .. 2020-21, as in build_first_snowfall_map.py
NORMALS_LAST_SEASON = 2020

THIS_DIR = Path(__file__).resolve().parent
OUTPUT_FILE = THIS_DIR / "output" / "first_snowfall.json"


def fetch_chunk(first_season, last_season):
    """First-snowfall dates for seasons first_season..last_season (start
    years), all stations in BBOX."""
    elem = {"name": "snow", "interval": [1, 0, 0], "duration": 365,
            "reduce": {"reduce": f"first_ge_{SNOW_THRESHOLD_IN}", "add": "mcnt"}}
    elem_sep_jun = {"name": "snow", "interval": [1, 0, 0], "duration": 304,
                    "reduce": {"reduce": f"cnt_ge_{SNOW_THRESHOLD_IN}", "add": "mcnt"}}
    params = {"bbox": ",".join(str(v) for v in BBOX),
              "sdate": f"{first_season + 1}-06-30", "edate": f"{last_season + 1}-06-30",
              "elems": [elem, elem_sep_jun], "meta": "uid,name,state,ll,elev,sids"}
    for attempt in range(4):
        try:
            r = requests.post(BASE_URL, data={"params": json.dumps(params)}, timeout=600)
            r.raise_for_status()
            return first_season, last_season, r.json().get("data", [])
        except requests.RequestException:
            if attempt == 3:
                raise


def fetch_daily_season(season):
    """Daily Sep 1 - Jun 30 snowfall for one season, all stations in BBOX.
    Returns {uid: (first_date_or_None, missing_days_before_first)}."""
    params = {"bbox": ",".join(str(v) for v in BBOX),
              "sdate": f"{season}-09-01", "edate": f"{season + 1}-06-30",
              "elems": [{"name": "snow"}], "meta": "uid"}
    for attempt in range(4):
        try:
            r = requests.post(BASE_URL, data={"params": json.dumps(params)}, timeout=600)
            r.raise_for_status()
            rows = r.json().get("data", [])
            break
        except requests.RequestException:
            if attempt == 3:
                raise
    start = date(season, 9, 1)
    out = {}
    for row in rows:
        missing, first = 0, None
        for i, (val,) in enumerate(row["data"]):
            # "M" missing; "S" = folded into a later accumulated total, so
            # that day's own value is unknown. "T" is trace (not snow).
            if val == "M" or val.endswith("S"):
                missing += 1
                continue
            if val == "T":
                continue
            try:
                amt = float(val.rstrip("A"))
            except ValueError:
                missing += 1
                continue
            if amt >= SNOW_THRESHOLD_IN:
                first = (start + timedelta(days=i)).isoformat()
                break
        out[str(row["meta"]["uid"])] = (first, missing)
    return season, out


def add_normals_daily():
    with open(OUTPUT_FILE) as f:
        data = json.load(f)
    stations = data["stations"]
    seasons = range(NORMALS_FIRST_SEASON, NORMALS_LAST_SEASON + 1)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for season, res in pool.map(fetch_daily_season, seasons):
            n = 0
            for uid, (first, missing) in res.items():
                rec = stations.get(uid, {}).get("seasons", {}).get(str(season))
                if rec is None:
                    continue
                rec["missing_to_first"] = missing
                rec["first"] = first
                n += 1
            print(f"Season {season}-{season + 1}: daily detail for {n} stations", flush=True)
    data["normals_daily"] = [NORMALS_FIRST_SEASON, NORMALS_LAST_SEASON]
    with open(OUTPUT_FILE, "w") as f:
        json.dump(data, f)
    print(f"Updated {OUTPUT_FILE}")


def main():
    parser = argparse.ArgumentParser(description="Fetch Pacific Northwest first-snowfall dates from ACIS.")
    parser.add_argument("--first-season", type=int, default=FIRST_SEASON,
                        help="First season's start year (default %(default)s).")
    parser.add_argument("--last-season", type=int, default=None,
                        help="Last season's start year (default: the most recent complete season).")
    parser.add_argument("--normals-daily", action="store_true",
                        help="Add daily-derived missing_to_first to the 1991-2020 seasons "
                             "of an existing output/first_snowfall.json.")
    args = parser.parse_args()
    if args.normals_daily:
        add_normals_daily()
        return

    today = date.today()
    last = args.last_season or (today.year - 1 if today >= date(today.year, 7, 1) else today.year - 2)
    chunks = [(s, min(s + SEASONS_PER_REQUEST - 1, last))
              for s in range(args.first_season, last + 1, SEASONS_PER_REQUEST)]

    stations = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for s0, s1, rows in pool.map(lambda c: fetch_chunk(*c), chunks):
            n = 0
            for row in rows:
                meta = row["meta"]
                if "ll" not in meta:
                    continue
                seasons = {}
                for i, ((first, mcnt), (_, mcnt_sep_jun)) in enumerate(row["data"]):
                    if mcnt >= 365:
                        continue  # nothing reported all season
                    seasons[str(s0 + i)] = {"first": None if first == "M" else first,
                                            "missing": mcnt, "missing_sep_jun": mcnt_sep_jun}
                if not seasons:
                    continue
                uid = str(meta["uid"])
                stn = stations.setdefault(uid, {
                    "name": meta.get("name", ""), "state": meta.get("state", ""),
                    "lon": meta["ll"][0], "lat": meta["ll"][1], "elev_ft": meta.get("elev"),
                    "sids": meta.get("sids", []), "seasons": {},
                })
                stn["seasons"].update(seasons)
                n += 1
            print(f"Seasons {s0}-{s0 + 1}..{s1}-{s1 + 1}: {n} stations reporting", flush=True)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w") as f:
        json.dump({"first_season": args.first_season, "last_season": last, "bbox": BBOX,
                   "threshold_in": SNOW_THRESHOLD_IN, "stations": stations}, f)
    print(f"Wrote {len(stations)} stations, seasons {args.first_season}-{last + 1}, to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
