"""List the candidates for British Columbia's yearly extremes.

    python fetch_extremes_bc.py 2026                  # Environment Canada, about a minute
    python fetch_extremes_bc.py 2026 --snow-stations  # BC automated snow stations (150 MB)

Metric. Nothing is quality-controlled: check the leaders (see README.md).
"""
import argparse
import collections
import csv
import datetime as dt
import json
import statistics
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ECCC = "https://api.weather.gc.ca/collections/climate-daily/items?"
ASWS = "https://www.env.gov.bc.ca/wsd/data_searches/snow/asws/data/"
FIELDS = {"t_max": "MAX_TEMPERATURE", "t_min": "MIN_TEMPERATURE", "pcpn": "TOTAL_PRECIPITATION", "snow": "TOTAL_SNOW"}


def eccc_chunk(span):
    # Short spans on purpose: a result over 10,000 rows has to be paged, and
    # the API's pages repeat some rows and drop others.
    q = dict(f="json", PROVINCE_CODE="BC", datetime="/".join(map(str, span)), limit=10000,
             properties=",".join(["CLIMATE_IDENTIFIER", "STATION_NAME", "LOCAL_DATE", *FIELDS.values()]))
    for attempt in range(3):
        try:
            with urllib.request.urlopen(ECCC + urllib.parse.urlencode(q), timeout=60) as r:
                d = json.load(r)
            break
        except OSError:
            if attempt == 2:
                raise
    if d["numberMatched"] > len(d["features"]):
        raise SystemExit(f"{span}: {d['numberMatched']} rows need paging -- use a shorter span")
    return [(f["properties"], f["geometry"]["coordinates"]) for f in d["features"]]


def eccc(year, n):
    days = [dt.date(year, 1, 1) + dt.timedelta(i) for i in range(366)]
    days = [d for d in days if d.year == year]
    spans = [(days[i], days[min(i + 4, len(days) - 1)]) for i in range(0, len(days), 5)]
    data, info = collections.defaultdict(dict), {}
    with ThreadPoolExecutor(6) as pool:
        for rows in pool.map(eccc_chunk, spans):
            for p, ll in rows:
                sid = p["CLIMATE_IDENTIFIER"]
                info[sid] = f"{p['STATION_NAME']}  {ll[1]:.4f}, {ll[0]:.4f}"
                for f in FIELDS.values():
                    if p[f] is not None:
                        data[f, sid].setdefault(p["LOCAL_DATE"][:10], p[f])
    for title, f, agg, rev, least in (
            ("HOTTEST", "t_max", max, True, 1), ("COLDEST", "t_min", min, False, 1), ("WETTEST", "pcpn", sum, True, 1),
            ("SNOWIEST", "snow", sum, True, 1), ("DRIEST", "pcpn", sum, False, len(days) - 15)):
        print(f"\n{title}")
        rows = [(agg(v.values()), v, sid) for (k, sid), v in data.items() if k == FIELDS[f] and len(v) >= least]
        for x, v, sid in sorted(rows, key=lambda r: r[0], reverse=rev)[:n]:
            day = "" if agg is sum else next(d for d, a in v.items() if a == x)
            print(f"  {x:7.1f}  {day:10}  {len(days) - len(v):3} missing  {info[sid]}")


def snow_stations(year, n):
    def load(name):
        out = collections.defaultdict(dict)
        for f in (f"{name}_Archive.csv", f"{name}.csv"):
            with urllib.request.urlopen(ASWS + f, timeout=120) as r:
                rows = csv.reader(line.decode("utf-8-sig") for line in r)
                head = next(rows)
                for row in rows:  # hours are UTC; PST is 8 behind
                    if row and f"{year}-01-01 08" <= row[0] < f"{year + 1}-01-01 08":
                        for h, v in zip(head[1:], row[1:]):
                            if v.strip():
                                out[h][row[0]] = float(v)
        return out

    with ThreadPoolExecutor(2) as pool:
        temp, gauge = pool.map(load, ("TA", "PC"))
    print("\nCOLDEST (hourly; look for lone spikes)")
    lows = sorted((min((v, t) for t, v in d.items()), name) for name, d in temp.items() if d)
    for (v, t), name in lows[:n]:
        print(f"  {v:7.1f}  {t} UTC  {name}")
    print("\nWETTEST (gauge rises between drainings; over ~130 mm in a day may be a glitch)")
    wet = []
    for name, d in gauge.items():
        by_day = collections.defaultdict(list)
        for t, v in d.items():
            by_day[t[:10]].append(v)
        if len(by_day) < 330:
            continue
        meds = [statistics.median(v) for _, v in sorted(by_day.items())]
        top, total, rises = meds[0], 0, []
        for v in meds[1:]:
            if v > top:
                total += v - top
                rises.append(round(v - top))
            if v > top or v < top - 60:  # a 60 mm drop means it was drained
                top = v
        wet.append((total, name, sorted(rises)[-3:]))
    for total, name, rises in sorted(wet, reverse=True)[:n]:
        print(f"  {total:7.0f}  {name}  biggest days {rises}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("year", type=int)
    p.add_argument("-n", type=int, default=8, help="candidates per list (default 8)")
    p.add_argument("--snow-stations", action="store_true", help="BC automated snow stations instead")
    a = p.parse_args()
    (snow_stations if a.snow_stations else eccc)(a.year, a.n)
