"""
Daily Niño-3.4 SST -- fetch
Ingalls Weather

Builds a daily Niño-3.4 (5°S-5°N, 170°W-120°W) area-mean sea surface
temperature series from NOAA OISST v2.1, every year from 1982 to now,
plus the 1991-2020 daily normal for the same box.

Source: NOAA PSL's copy of OISST v2.1 (sst.day.mean.<year>.nc and
sst.day.mean.ltm.1991-2020.nc), subset server-side through PSL's THREDDS
NetCDF Subset Service so only the Niño-3.4 box is downloaded, never the
global grid. The current year's file is preliminary for its last couple
of weeks.

Area mean: cos(latitude)-weighted over every 0.25° grid cell whose center
lies inside the box (horizStride=1, the full native grid).

Writes nino34_daily.csv (date, sst_c) and nino34_normal.csv
(day_of_year 1-365, sst_c). Past years are cached in cache/ so a rerun
only downloads the current year again.

USAGE
    python3 fetch_nino34.py              # 1982 .. current year
    python3 fetch_nino34.py --first 1990
"""

import argparse
import csv
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import requests
import xarray as xr

THIS_DIR = Path(__file__).resolve().parent
CACHE_DIR = THIS_DIR / "cache"
NCSS = "https://psl.noaa.gov/thredds/ncss/grid/Datasets/noaa.oisst.v2.highres"
HEADERS = {"User-Agent": "(ingallswx.com, contact@ingallswx.com)"}

LAT_S, LAT_N = -5.0, 5.0
LON_W, LON_E = 190.0, 240.0  # 170°W .. 120°W, 0-360


def _box_mean(ds):
    sst = ds["sst"]
    sst = sst.sel(lat=slice(LAT_S, LAT_N), lon=slice(LON_W, LON_E))
    w = np.cos(np.deg2rad(sst["lat"]))
    return sst.weighted(w).mean(("lat", "lon"))


def _fetch(fname, time_start, time_end):
    url = (f"{NCSS}/{fname}?var=sst&north={LAT_N + 0.5}&south={LAT_S - 0.5}"
           f"&west={LON_W - 0.5}&east={LON_E + 0.5}&horizStride=1"
           f"&time_start={time_start}&time_end={time_end}&accept=netcdf")
    for attempt in range(4):
        try:
            r = requests.get(url, headers=HEADERS, timeout=300)
            r.raise_for_status()
            return xr.open_dataset(io.BytesIO(r.content), engine="scipy")
        except Exception as e:  # noqa: BLE001 -- retry anything network-ish
            last = e
    raise RuntimeError(f"{fname}: {last}")


def year_series(year, current_year):
    cache = CACHE_DIR / f"nino34_{year}.csv"
    if year < current_year and cache.exists():
        rows = list(csv.reader(cache.open()))
        return [(r[0], float(r[1])) for r in rows]
    ds = _fetch(f"sst.day.mean.{year}.nc", f"{year}-01-01", f"{year}-12-31")
    m = _box_mean(ds)
    rows = [(str(np.datetime_as_string(t, unit="D")), round(float(v), 4))
            for t, v in zip(m["time"].values, m.values) if np.isfinite(v)]
    CACHE_DIR.mkdir(exist_ok=True)
    with cache.open("w", newline="") as f:
        csv.writer(f).writerows(rows)
    print(f"  {year}: {len(rows)} days, last {rows[-1][0]} {rows[-1][1]:.2f} °C")
    return rows


def normal_series():
    # The long-term-mean file has 365 daily steps stamped in a dummy year.
    url = (f"{NCSS}/sst.day.mean.ltm.1991-2020.nc?var=sst&north={LAT_N + 0.5}&south={LAT_S - 0.5}"
           f"&west={LON_W - 0.5}&east={LON_E + 0.5}&horizStride=1"
           f"&time_start=0001-01-01&time_end=0001-12-31&accept=netcdf")
    r = requests.get(url, headers=HEADERS, timeout=300)
    if not r.ok:  # some THREDDS builds need the full time range spelled "all"
        r = requests.get(url.split("&time_start")[0] + "&temporal=all&accept=netcdf",
                         headers=HEADERS, timeout=300)
    r.raise_for_status()
    ds = xr.open_dataset(io.BytesIO(r.content), engine="scipy", decode_times=False)
    m = _box_mean(ds).values
    return [(i + 1, round(float(v), 4)) for i, v in enumerate(m)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--first", type=int, default=1982)
    ap.add_argument("--last", type=int, default=date.today().year)
    args = ap.parse_args()

    years = list(range(args.first, args.last + 1))
    print(f"Fetching Niño-3.4 daily SST {years[0]}-{years[-1]} from PSL OISST v2.1 ...")
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(lambda y: year_series(y, args.last), years))
    with (THIS_DIR / "nino34_daily.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "sst_c"])
        for rows in results:
            w.writerows(rows)

    normal = normal_series()
    with (THIS_DIR / "nino34_normal.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day_of_year", "sst_c"])
        w.writerows(normal)
    last = results[-1][-1]
    print(f"Wrote nino34_daily.csv (through {last[0]}: {last[1]:.2f} °C) and nino34_normal.csv ({len(normal)} days)")


if __name__ == "__main__":
    main()
