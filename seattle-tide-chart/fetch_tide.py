"""
Fetch one local day of observed and forecast (predicted) tide for a NOAA
CO-OPS station and write tide.json. Heights are feet above MLLW.

Both come from the CO-OPS data API. If it is down, observations come from
the CO-OPS ERDDAP server (the same preliminary 6-minute data) and the
prediction is computed from the station's published harmonic constituents
(tide_harmonics.py).

    python fetch_tide.py --date 2026-12-28
"""
import argparse
import csv
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

from tide_harmonics import predict

API = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
MDAPI = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations"
ERDDAP = "https://opendap.co-ops.nos.noaa.gov/erddap/tabledap/IOOS_Raw_Water_Level.csv"
NWPS = "https://api.water.noaa.gov/nwps/v1/gauges"
# NWS gauge id per station, for flood stages (which NWS gives in feet above MHHW).
NWS_GAUGE = {"9447130": "EBSW1"}
FT_PER_M = 1 / 0.3048
UTC = timezone.utc


def get_json(url, **params):
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_datums(station):
    raw = get_json(f"{MDAPI}/{station}/datums.json", units="english")
    return raw, {d["name"]: d["value"] for d in raw["datums"]}


def fetch_harmonics(station):
    return get_json(f"{MDAPI}/{station}/harcon.json",
                    units="english")["HarmonicConstituents"]


def from_api(station, product, start, end):
    """[(utc time, ft MLLW)] from the CO-OPS data API; raises if unavailable."""
    d = get_json(API, station=station, product=product, datum="MLLW", units="english",
                 time_zone="gmt", format="json",
                 begin_date=f"{start:%Y%m%d %H:%M}", end_date=f"{end:%Y%m%d %H:%M}")
    rows = d.get("data") or d.get("predictions")
    if not rows:
        raise RuntimeError(d.get("error", {}).get("message", "no data"))
    return [(datetime.strptime(r["t"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC), float(r["v"]))
            for r in rows if r["v"] != ""]


def observed_erddap(station, start, end):
    # ERDDAP requires these as string-quoted constraints; END_DATE is inclusive.
    q = (f'?time,WL_VALUE&STATION_ID="{station}"&DATUM="MLLW"'
         f'&BEGIN_DATE="{start:%Y%m%d}"&END_DATE="{end:%Y%m%d}"')
    r = requests.get(ERDDAP + requests.utils.quote(q, safe="?&=,"), timeout=30)
    r.raise_for_status()
    rows = list(csv.reader(io.StringIO(r.text)))[2:]  # header + units rows
    pts = [(datetime.fromisoformat(t.replace("Z", "+00:00")), float(v) * FT_PER_M)
           for t, v in rows if v not in ("", "NaN")]
    return sorted(p for p in pts if start <= p[0] <= end)


def flood_stages(station, mhhw):
    """{'minor': ft MLLW, ...}, or {} if the station has no NWS gauge listed."""
    if station not in NWS_GAUGE:
        return {}
    cats = get_json(f"{NWPS}/{NWS_GAUGE[station]}")["flood"]["categories"]
    return {k: round(c["stage"] + mhhw, 2) for k, c in cats.items() if c["stage"] > -9999}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--station", default="9447130", help="CO-OPS station id (default: Seattle)")
    ap.add_argument("--date", required=True, help="local calendar day, YYYY-MM-DD")
    ap.add_argument("--tz", default="America/Los_Angeles")
    ap.add_argument("--output", default="tide.json")
    args = ap.parse_args()

    tz = ZoneInfo(args.tz)
    day = datetime.strptime(args.date, "%Y-%m-%d")
    start = day.replace(tzinfo=tz).astimezone(UTC)
    end = (day + timedelta(days=1)).replace(tzinfo=tz).astimezone(UTC)

    with ThreadPoolExecutor() as ex:
        f_obs = ex.submit(from_api, args.station, "water_level", start, end)
        f_pred = ex.submit(from_api, args.station, "predictions", start, end)
        f_meta = ex.submit(get_json, f"{MDAPI}/{args.station}.json")
        _, datums = fetch_datums(args.station)
        meta = f_meta.result()["stations"][0]
        try:
            obs, obs_src = f_obs.result(), "CO-OPS data API"
        except (requests.RequestException, RuntimeError) as e:
            print(f"NOTE: observations API unavailable ({type(e).__name__}); using ERDDAP")
            obs, obs_src = observed_erddap(args.station, start, end), "CO-OPS ERDDAP"
        try:
            pred, pred_src = f_pred.result(), "api"
        except (requests.RequestException, RuntimeError) as e:
            print(f"NOTE: predictions API unavailable ({type(e).__name__}); "
                  "computing from NOAA harmonic constituents")
            times = [start + timedelta(minutes=6 * k)
                     for k in range(int((end - start).total_seconds() // 360) + 1)]
            z = predict(times, fetch_harmonics(args.station), datums["MSL"] - datums["MLLW"])
            pred, pred_src = list(zip(times, z)), "harmonics"

    mhhw = round(datums["MHHW"] - datums["MLLW"], 2)

    def pack(pts):
        return [{"t": t.isoformat(), "ft": round(float(v), 3)} for t, v in pts]

    with open(args.output, "w") as fh:
        json.dump({"station": args.station, "name": meta["name"], "state": meta["state"],
                   "lat": meta["lat"], "lon": meta["lng"], "date": args.date, "tz": args.tz,
                   "datum": "MLLW", "mhhw_ft": mhhw,
                   "flood_ft": flood_stages(args.station, mhhw),
                   "observed_source": obs_src, "prediction_source": pred_src,
                   "observed": pack(obs), "predicted": pack(pred)}, fh, indent=1)
    print(f"saved {args.output}: {len(obs)} observed, {len(pred)} predicted points")


if __name__ == "__main__":
    main()
