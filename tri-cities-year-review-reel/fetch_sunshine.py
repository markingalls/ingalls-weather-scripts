"""
Daily sunshine hours for a year at one point, from GOES-West satellite solar
radiation (NOAA ABI-L2-DSRF, 2 km, one scan per 10 minutes, public S3 bucket).

There is no sunshine recorder in the Tri-Cities any more, so sunshine is
worked out from the amount of sunlight reaching the ground. A scan counts as
"sunny" when

    G > Fc * 1080 * sin(h)^1.25      (sun at least 3 degrees up)
    Fc = 0.73 + 0.06 * cos(360 * day_of_year / 365)

which is the Meteo-France (Olivieri) method in the WMO Guide to Instruments:
it stands in for WMO's definition of sunshine, direct sun above 120 W/m2.
Each scan stands for --step minutes of time.

Downloads only the one ~226 x 226 pixel chunk it needs out of each ~37 MB
file. Raw samples are cached (--cache), so a rerun only fetches what's missing.
"""
import argparse
import csv
import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
# GOES-West first; GOES-East fills scans it missed (same product, lower angle)
SATS = [("noaa-goes18/ABI-L2-DSRF", -137.0), ("noaa-goes19/ABI-L2-DSRF", -75.0)]
# KPSC, then the AgriMet ground sensor used only to check the satellite
POINTS = {"kpsc": (46.2647, -119.1190), "hero": (45.8211, -119.5214)}
MIN_ELEV = 3.0
# Both satellites were down 11:00-18:00 PDT on this day. Share of that gap that
# was sunny, by the same test on the AgriMet Hermiston ground sensor.
GAP_SUNNY = {"2026-06-29": 0.71}
_fs = None


def sun_elevation(t, lat, lon):
    """Solar elevation in degrees (NOAA's short formula, good to ~0.1 deg)."""
    doy = t.timetuple().tm_yday
    hr = t.hour + t.minute / 60 + t.second / 3600
    g = 2 * np.pi / 365 * (doy - 1 + (hr - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                    - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g)
           - 0.006758 * np.cos(2 * g) + 0.000907 * np.sin(2 * g)
           - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    ha = np.deg2rad((hr * 60 + eqt + 4 * lon) / 4 - 180)
    la = np.deg2rad(lat)
    return np.rad2deg(np.arcsin(np.sin(la) * np.sin(dec) + np.cos(la) * np.cos(dec) * np.cos(ha)))


def threshold(elev, doy):
    fc = 0.73 + 0.06 * np.cos(2 * np.pi * doy / 365)
    return fc * 1080 * np.sin(np.deg2rad(elev)) ** 1.25


def scan_angles(lat, lon, sat_lon):
    """Lat/lon -> ABI fixed-grid (x, y) in radians (GOES-R PUG formulas)."""
    req, rpol, H = 6378137.0, 6356752.31414, 42164160.0
    e2 = 1 - (rpol / req) ** 2
    la, dl = np.deg2rad(lat), np.deg2rad(lon - sat_lon)
    pc = np.arctan((rpol / req) ** 2 * np.tan(la))
    rc = rpol / np.sqrt(1 - e2 * np.cos(pc) ** 2)
    sx = H - rc * np.cos(pc) * np.cos(dl)
    sy = -rc * np.cos(pc) * np.sin(dl)
    sz = rc * np.sin(pc)
    return np.arcsin(-sy / np.sqrt(sx**2 + sy**2 + sz**2)), np.arctan(sz / sx)


def fetch_hour(job):
    """All wanted scans in one UTC hour -> [(time, {point: W/m2})]."""
    hour, step = job
    got = {}
    for sat in SATS:
        if len([v for v in got.values() if v["kpsc"] is not None]) < 60 // step:
            for t, v in fetch_sat(sat, hour, step):
                if got.get(t, {}).get("kpsc") is None:
                    got[t] = v
    return sorted(got.items())


def fetch_sat(sat, hour, step):
    global _fs
    import h5py
    import s3fs
    bucket, sat_lon = sat
    if _fs is None:
        _fs = s3fs.S3FileSystem(anon=True)
    out = []
    try:
        files = _fs.ls(f"{bucket}/{hour:%Y/%j/%H}/")
    except FileNotFoundError:
        return out
    for path in files:
        t = datetime.strptime(path.split("_s")[1][:11], "%Y%j%H%M").replace(tzinfo=timezone.utc)
        if t.minute % step:
            continue
        for attempt in range(3):
            try:
                with h5py.File(_fs.open(path, block_size=2**17, cache_type="readahead")) as h:
                    d = h["DSR"]
                    fill = int(np.ravel(d.attrs["_FillValue"])[0])
                    fill = fill % 65536
                    sc = float(d.attrs["scale_factor"][0])
                    lon0 = float(np.ravel(h["goes_imager_projection"].attrs["longitude_of_projection_origin"])[0])
                    if abs(lon0 - sat_lon) > 0.3:
                        raise SystemExit(f"unexpected satellite longitude {lon0}")
                    vals = {}
                    for name, (la, lo) in POINTS.items():
                        x, y = scan_angles(la, lo, lon0)
                        i = int(round((0.151844 - y) / 5.6e-5))
                        j = int(round((x + 0.151844) / 5.6e-5))
                        v = int(d[i, j]) % 65536
                        vals[name] = None if v == fill else round(v * sc, 1)
                out.append((t.strftime("%Y-%m-%dT%H:%MZ"), vals))
                break
            except OSError as e:
                if attempt == 2:
                    print(f"  skipped {path}: {e}", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--start", default=None, help="YYYY-MM-DD (default Jan 1)")
    ap.add_argument("--end", default=None, help="YYYY-MM-DD, inclusive (default Dec 31)")
    ap.add_argument("--step", type=int, default=20, choices=(10, 20, 30), help="minutes between scans used")
    ap.add_argument("--tz", default="America/Los_Angeles")
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--output", default=None)
    a = ap.parse_args()
    a.cache = a.cache or os.path.join(HERE, "data", f"goes_solar_{a.year}.csv")
    a.output = a.output or os.path.join(HERE, "data", f"sunshine_{a.year}.json")
    os.makedirs(os.path.dirname(a.cache), exist_ok=True)
    tz = ZoneInfo(a.tz)
    d0 = datetime.fromisoformat(a.start or f"{a.year}-01-01").replace(tzinfo=tz)
    d1 = datetime.fromisoformat(a.end or f"{a.year}-12-31").replace(tzinfo=tz) + timedelta(days=1)

    have = {}
    if os.path.exists(a.cache):
        for r in csv.DictReader(open(a.cache)):
            have[r["time"]] = {k: float(r[k]) if r[k] else None for k in POINTS}

    lat, lon = POINTS["kpsc"]
    slots, t = [], d0.astimezone(timezone.utc)
    while t < d1.astimezone(timezone.utc):
        if sun_elevation(t, lat, lon) >= MIN_ELEV - 1.5:
            slots.append(t)
        t += timedelta(minutes=a.step)
    need = sorted({s.replace(minute=0) for s in slots if s.strftime("%Y-%m-%dT%H:%MZ") not in have})
    print(f"{len(slots)} daylight scans, {len(need)} hours to fetch", flush=True)
    if need:
        new = not os.path.exists(a.cache)
        with open(a.cache, "a", newline="") as f, ProcessPoolExecutor(a.workers) as ex:
            w = csv.writer(f)
            if new:
                w.writerow(["time", *POINTS])
            for n, rows in enumerate(ex.map(fetch_hour, [(h, a.step) for h in need], chunksize=2)):
                for t, v in rows:
                    if t not in have:
                        have[t] = v
                        w.writerow([t] + ["" if v[k] is None else v[k] for k in POINTS])
                if n % 200 == 0:
                    f.flush()
                    print(f"  {n}/{len(need)} hours", flush=True)

    days = {}
    for s in slots:
        el = sun_elevation(s, lat, lon)
        if el < MIN_ELEV:
            continue
        rec = days.setdefault(s.astimezone(tz).strftime("%Y-%m-%d"), {"sunny": 0, "seen": 0, "slots": 0})
        rec["slots"] += 1
        v = have.get(s.strftime("%Y-%m-%dT%H:%MZ"), {}).get("kpsc")
        if v is not None:
            rec["seen"] += 1
            rec["sunny"] += bool(v > threshold(el, s.timetuple().tm_yday))
    out = []
    for d in sorted(days):
        r = days[d]
        noon = datetime.fromisoformat(d).replace(tzinfo=tz)
        # daylight: sunrise to sunset (sun's upper edge, -0.833 deg), by the minute
        mins = sum(sun_elevation((noon + timedelta(minutes=m)).astimezone(timezone.utc), lat, lon) > -0.833
                   for m in range(0, 1440, 2)) * 2
        # scale up a day with a few missing scans; drop it if under 80% seen
        if d in GAP_SUNNY:
            r["sunny"] += GAP_SUNNY[d] * (r["slots"] - r["seen"])
            r["seen"] = r["slots"]
        ok = r["seen"] >= 0.8 * r["slots"]
        hrs = r["sunny"] / r["seen"] * r["slots"] * a.step / 60 if ok else None
        out.append({"date": d, "sun_h": None if hrs is None else round(hrs, 2),
                    "daylight_h": round(mins / 60, 2), "scans": r["seen"], "scans_possible": r["slots"]})
    json.dump({"source": "GOES-18 ABI-L2-DSRF, Olivieri sunshine method", "point": "KPSC",
               "step_min": a.step, "days": out}, open(a.output, "w"), indent=0)
    got = [x["sun_h"] for x in out if x["sun_h"] is not None]
    print(f"{len(out)} days, {len(out) - len(got)} missing, {sum(got):.0f} h of sun -> {a.output}")


if __name__ == "__main__":
    main()
