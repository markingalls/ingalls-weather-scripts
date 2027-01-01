"""List the candidates for a state's yearly extremes, most extreme first.

    python fetch_extremes.py WA 2026

Sources: RCC ACIS (NWS, COOP, CoCoRaHS, RAWS and most SNOTEL via GHCN) and the
NRCS AWDB service (every SNOTEL, including newer ones ACIS lacks). Nothing is
quality-controlled: check the leaders before using them (see README.md).
"""
import argparse
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ACIS = "https://data.rcc-acis.org/MultiStnData"
AWDB = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/"


def get(url, body=None):
    req = urllib.request.Request(url, json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def num(s):
    try:
        return float(s)
    except ValueError:
        return 0.0 if s == "T" else None


def acis(state, year):
    """{element: [(value, date or '', missing days, name, lat/lon)]}"""
    want = (("maxt", "max"), ("mint", "min"), ("pcpn", "sum"), ("snow", "sum"))
    elems = [{"name": n, "interval": "yly", "duration": "yly",
              "reduce": {"reduce": r, "add": "mcnt" if r == "sum" else "date,mcnt"}} for n, r in want]
    data = get(ACIS, {"state": state, "sdate": year, "edate": year, "elems": elems, "meta": "name,ll"})["data"]
    out = {n: [] for n, _ in want}
    for s in data:
        if "ll" not in s["meta"]:
            continue  # "threaded" area records repeat a real station
        for (n, _), v in zip(want, s["data"]):
            if num(v[0]) is not None:
                out[n].append((num(v[0]), v[1] if len(v) == 3 else "", v[-1], s["meta"]["name"], s["meta"]["ll"]))
    return out


def snotel(state, year):
    nets = ",".join(f"*:{state}:{n}" for n in ("SNTL", "SNTLT"))
    stns = {s["stationTriplet"]: s for s in get(f"{AWDB}stations?stationTriplets={nets}&activeOnly=true")}
    ids = list(stns)
    urls = [f"{AWDB}data?stationTriplets={','.join(ids[i:i + 12])}&elements=PRCP,TMAX,TMIN&duration=DAILY"
            f"&beginDate={year}-01-01&endDate={year}-12-31" for i in range(0, len(ids), 12)]
    out = {"maxt": [], "mint": [], "pcpn": []}
    with ThreadPoolExecutor(5) as pool:
        for chunk in pool.map(get, urls):
            for s in chunk:
                m = stns[s["stationTriplet"]]
                who = (m["name"] + " (SNOTEL)", [m["longitude"], m["latitude"]])
                for e in s["data"]:
                    v = [(x["value"], x["date"]) for x in e["values"] if x.get("value") is not None]
                    if not v:
                        continue
                    miss = len(e["values"]) - len(v)
                    code = e["stationElement"]["elementCode"]
                    if code == "PRCP":
                        out["pcpn"].append((round(sum(a for a, _ in v), 1), "", miss, *who))
                    else:
                        k, pick = ("maxt", max) if code == "TMAX" else ("mint", min)
                        out[k].append((*pick(v), miss, *who))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("state", help="WA or OR")
    p.add_argument("year")
    p.add_argument("-n", type=int, default=8, help="candidates per list (default 8)")
    p.add_argument("--max-missing", type=int, default=15, help="driest only: most missing days allowed")
    a = p.parse_args()
    with ThreadPoolExecutor(2) as pool:
        x, y = (f.result() for f in (pool.submit(acis, a.state, a.year), pool.submit(snotel, a.state, a.year)))
    full = [r for r in x["pcpn"] + y["pcpn"] if r[2] <= a.max_missing]
    for title, rows, rev in (("HOTTEST", x["maxt"] + y["maxt"], True), ("COLDEST", x["mint"] + y["mint"], False),
                             ("WETTEST", x["pcpn"] + y["pcpn"], True), ("SNOWIEST", x["snow"], True),
                             ("DRIEST", full, False)):
        print(f"\n{title}")
        for v, day, miss, name, ll in sorted(rows, key=lambda r: r[0], reverse=rev)[:a.n]:
            print(f"  {v:7.2f}  {day:10}  {miss:3} missing  {name}  {ll[1]:.4f}, {ll[0]:.4f}")


if __name__ == "__main__":
    main()
