"""
WM-6 700 mb temperature fetch for the cold-airmass reel.
Ingalls Weather

Pulls one pressure-level temperature field (default 700 mb) for every
3-hourly step of one WM-6 run, cropped to a Northern Hemisphere box that
crosses the antimeridian (Siberia -> Northern Rockies), and caches it as
one .npz per run/product under output/cache/.

Fetch works like ../wm6-synoptic-maps/: the gridded endpoint's
`variable=all` + `as_url=true` hands back a presigned URL to that hour's
full zarr zip (a few hundred MB to ~2 GB), and `remotezip` range-reads
only the coordinate arrays and the one ~1 MB field needed.
"""

import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import requests
import zarr
from remotezip import RemoteZip

WB_BASE = "https://api.windbornesystems.com/forecasts/v1/wm-6"
STEP_HOURS = 3  # WM-6 global's gridded output cadence
FETCH_WORKERS = 6

# Crop box, in 0..360 longitude so it can run across the antimeridian:
# 80E (west Siberia) to 100W (east of the Northern Rockies), 25-85N.
CROP_LON360 = (80.0, 260.0)
CROP_LAT = (25.0, 85.0)

PRODUCTS = {"mean": "ensemble_mean", "det": "deterministic"}


def wb_get(path, api_key, **params):
    headers = {"Authorization": f"Bearer {api_key}"}
    resp = requests.get(f"{WB_BASE}/{path}", headers=headers, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


def fetch_zarr_array(remote_zip, names, tmp_dir, array_path):
    """Same as ../wm6-synoptic-maps/build_850mb_map.py's: copy one array's
    entries out of the remote zip and let zarr decode it."""
    entries = [n for n in names if n == f"{array_path}/zarr.json" or n.startswith(f"{array_path}/c")]
    if not entries:
        raise KeyError(f"{array_path} not in archive")
    for name in entries:
        dest = tmp_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(remote_zip.read(name))
    return zarr.open_array(store=str(tmp_dir), path=array_path, mode="r")[:]


def fetch_step(variables, group, api_key, **when):
    """One step's fields, cropped to CROP_*. `when` picks the step: either
    initialization_time + forecast_hour, or time (a valid time -- the API
    then serves the newest run's shortest lead for it: the hour-0
    analysis at 00/06/12/18Z, a 3-hour forecast in between). Returns
    (lat ascending, lon360 ascending, {variable: [lat, lon] float32}, root attributes)."""
    url_info = wb_get("gridded", api_key, variable="all", as_url="true", **when)
    with RemoteZip(url_info["url"]) as rz:
        names = rz.namelist()
        root_meta = json.loads(rz.read("zarr.json"))["attributes"]
        with tempfile.TemporaryDirectory() as tmp:
            lat = fetch_zarr_array(rz, names, Path(tmp), "latitude")
            lon = fetch_zarr_array(rz, names, Path(tmp), "longitude")
            fields = {v: fetch_zarr_array(rz, names, Path(tmp), f"{group}/{v}") for v in variables}

    lon360 = np.mod(lon, 360.0)
    rows = np.where((lat >= CROP_LAT[0]) & (lat <= CROP_LAT[1]))[0]
    cols = np.where((lon360 >= CROP_LON360[0]) & (lon360 <= CROP_LON360[1]))[0]
    cols = cols[np.argsort(lon360[cols])]
    la = lat[rows]
    flip = la[0] > la[-1]  # WM-6 runs north -> south; flip to ascending
    out = {}
    for v, f in fields.items():
        crop = f[np.ix_(rows, cols)].astype(np.float32)
        out[v] = crop[::-1] if flip else crop
    return (la[::-1] if flip else la), lon360[cols], out, root_meta


def fetch_run(cache_dir, variables, product="mean", api_key=None, init_time=None, max_hour=None):
    """Every 3-hourly step of one WM-6 run (the latest complete one unless
    init_time is given), up to max_hour if given, cached one .npz per
    variable under cache_dir.
    Returns a dict: lat, lon360, valid (list of ISO strings), init, and
    one [step, lat, lon] array per variable."""
    api_key = api_key or os.environ.get("WB_API_KEY")
    if not api_key:
        sys.exit("WB_API_KEY not set -- get a token at "
                 "https://app.windbornesystems.com/api_tokens.")
    group = PRODUCTS[product]

    hours = None
    if init_time is None:
        run = wb_get("run_information", api_key)
        if run.get("in_progress"):
            sys.exit("Latest WM-6 run is still in progress -- try again in a few minutes, "
                     "or pass --init for the previous run.")
        init_time = run["initialization_time"]
        hours = sorted(a["forecast_hour"] for a in run["available"])
    if hours is None:
        hours = list(range(0, 361, STEP_HOURS))
    hours = [h for h in hours if h % STEP_HOURS == 0 and (max_hour is None or h <= max_hour)]

    stamp = datetime.fromisoformat(init_time.replace("Z", "+00:00")).strftime("%Y%m%d%H")
    cache_dir = Path(cache_dir)
    tag = "" if max_hour is None else f"_f{max_hour:03d}"
    path = {v: cache_dir / f"wm6_{v}_{product}_{stamp}{tag}.npz" for v in variables}
    data = {}
    for v in variables:
        if path[v].exists():
            z = np.load(path[v])
            data.update(lat=z["lat"], lon360=z["lon360"], valid=[str(t) for t in z["valid"]])
            data[v] = z["field"]
    missing = [v for v in variables if v not in data]
    if missing:
        print(f"WM-6 run {init_time}: fetching {', '.join(missing)} ({group}) for "
              f"{len(hours)} steps, fh {hours[0]}-{hours[-1]} ...")

        def one(fh):
            out = fetch_step(missing, group, api_key, initialization_time=init_time, forecast_hour=fh)
            print(f"  fh {fh:3d}  valid {out[3]['valid_time']}", flush=True)
            return out

        with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
            results = list(pool.map(one, hours))
        data.update(lat=results[0][0], lon360=results[0][1], valid=[r[3]["valid_time"] for r in results])
        cache_dir.mkdir(parents=True, exist_ok=True)
        for v in missing:
            data[v] = np.stack([r[2][v] for r in results])
            np.savez_compressed(path[v], lat=data["lat"], lon360=data["lon360"],
                                valid=np.array(data["valid"]), field=data[v])
            print(f"Cached {path[v].name}")
    else:
        print(f"Using cached WM-6 run {init_time} ({', '.join(variables)})")
    data["init"] = init_time
    return data


def fetch_history(cache_dir, variables, start, end, product="mean", api_key=None):
    """WM-6's own analyses for the 3-hourly steps from start up to (not
    including) end -- the days *before* a run, so a reel can show where an
    airmass came from. Each step is requested by valid time (see
    fetch_step), so 00/06/12/18Z are hour-0 analyses and the steps between
    are 3-hour forecasts from those. Cached one .npz per step. Returns a
    dict like fetch_run's (lat, lon360, valid, one [step, lat, lon] array
    per variable), with no steps if start >= end."""
    api_key = api_key or os.environ.get("WB_API_KEY")
    if not api_key:
        sys.exit("WB_API_KEY not set -- get a token at "
                 "https://app.windbornesystems.com/api_tokens.")
    group = PRODUCTS[product]
    cache_dir = Path(cache_dir)
    times = []
    t = start
    while t < end:
        times.append(t)
        t += timedelta(hours=STEP_HOURS)
    if not times:
        return None
    print(f"WM-6 analyses {times[0]:%Y-%m-%d %H}Z - {times[-1]:%Y-%m-%d %H}Z ({len(times)} steps) ...")

    def one(t):
        path = cache_dir / f"wm6_analysis_{product}_{t:%Y%m%d%H}.npz"
        if path.exists():
            z = np.load(path)
            if all(v in z.files for v in variables):
                return z["lat"], z["lon360"], {v: z[v] for v in variables}
        la, lo, fields, meta = fetch_step(variables, group, api_key, time=t.strftime("%Y-%m-%dT%H:%M:%SZ"))
        if not meta["valid_time"].startswith(t.strftime("%Y-%m-%dT%H")):
            raise RuntimeError(f"Asked for {t}, got valid {meta['valid_time']}")
        print(f"  {t:%Y-%m-%d %H}Z  from run {meta['initialization_time']} fh {meta['forecast_hour']}", flush=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, lat=la, lon360=lo, **fields)
        return la, lo, fields

    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        results = list(pool.map(one, times))
    data = {"lat": results[0][0], "lon360": results[0][1],
            "valid": [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times]}
    for v in variables:
        data[v] = np.stack([r[2][v] for r in results])
    return data
