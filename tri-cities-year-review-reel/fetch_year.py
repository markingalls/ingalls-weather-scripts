"""
One year of daily Tri-Cities climate data from ACIS -> data/year_<year>.json:
high, low, mean, precipitation, the 1991-2020 normals for each, and every
daily record set or tied.

Station is "PSCthr 9", ACIS's Tri-Cities Area thread: the Pasco airport today,
spliced to older local stations back to 1894. It's the record NWS Pendleton
uses (its Pasco climate report says "record period 1894 to ..."). KPSC on its
own only has steady data since 1998, which would hand out dozens of "records".

Records are worked out here, against every earlier year: record high, record
warm low (hot), record low, record cool high (cold), record daily precip.
"""
import argparse
import json
import os
from collections import defaultdict

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://data.rcc-acis.org/StnData"

# Days ACIS has as missing, filled from another source. Say so in the README.
PRECIP_FILL = {"2026-10-14": (0.0, "trace in the airport's hourly reports")}

# (kind, data column, sign, red/blue/green group, wording)
RECORD_KINDS = [
    ("high", 0, 1, "hot", "Record high"),
    ("warm_low", 1, 1, "hot", "Record warm low"),
    ("low", 1, -1, "cold", "Record low"),
    ("cool_high", 0, -1, "cold", "Record cool high"),
    ("precip", 2, 1, "precip", "Record rain"),
]


def query(params):
    r = requests.post(URL, json=params, timeout=90)
    r.raise_for_status()
    d = r.json()
    if "error" in d:
        raise SystemExit(f"ACIS error: {d['error']}")
    return d["data"]


def num(v):
    v = v.strip()
    if v == "T":
        return 0.0
    try:
        return float(v)
    except ValueError:      # M (missing), S / A (multi-day totals)
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--sid", default="PSCthr 9")
    ap.add_argument("--output", default=None)
    a = ap.parse_args()
    out_path = a.output or os.path.join(HERE, "data", f"year_{a.year}.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    names = ["maxt", "mint", "avgt", "pcpn"]
    rows = query({"sid": a.sid, "sdate": f"{a.year}-01-01", "edate": f"{a.year}-12-31",
                  "elems": names + [{"name": n, "normal": "1"} for n in names]})
    days = []
    for date, *v in rows:
        v = [num(x) for x in v]
        if v[3] is None and date in PRECIP_FILL:
            v[3] = PRECIP_FILL[date][0]
            print(f"{date}: precip missing in ACIS, filled: {PRECIP_FILL[date][1]}")
        for n, x in zip(names, v):
            if x is None:
                print(f"WARNING {date}: {n} missing")
        days.append(dict(date=date, **dict(zip(names, v[:4])),
                         **{f"{n}_normal": x for n, x in zip(names, v[4:])}))

    past = defaultdict(list)
    for date, *v in query({"sid": a.sid, "sdate": "por", "edate": f"{a.year - 1}-12-31", "elems": ["maxt", "mint", "pcpn"]}):
        past[date[5:]].append((int(date[:4]), [num(x) for x in v]))
    records = []
    for d in days:
        today = [d["maxt"], d["mint"], d["pcpn"]]
        for kind, col, sign, group, words in RECORD_KINDS:
            old = [(sign * v[col], y) for y, v in past[d["date"][5:]] if v[col] is not None]
            if today[col] is None or not old or (kind == "precip" and today[col] == 0):
                continue
            best = max(old)[0]
            if sign * today[col] >= best:
                records.append({"date": d["date"], "kind": kind, "group": group, "words": words,
                                "value": today[col], "tied": sign * today[col] == best,
                                "old_value": sign * best,
                                "old_years": sorted(y for v, y in old if v == best), "years": len(old)})
    json.dump({"year": a.year, "sid": a.sid, "first_year": min(y for r in past.values() for y, _ in r),
               "days": days, "records": records}, open(out_path, "w"), indent=0)
    print(f"{len(days)} days, {len(records)} records -> {out_path}")
    for r in records:
        print(f"  {r['date']} {r['words']} {r['value']} {'ties' if r['tied'] else 'beats'} {r['old_value']} {r['old_years']}")


if __name__ == "__main__":
    main()
