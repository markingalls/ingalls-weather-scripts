"""
Fetches everything build_map.py needs for a GOES-18 GeoColor map of the
Hermiston, OR area:

  data/goes/*.nc            -- the latest complete GOES-18 CONUS ("PACUS")
                               ABI L1b scan: the bands GeoColor uses
                               (C01 blue, C02 red at 0.5 km, C03 veggie,
                               C07 3.9 um, C13 10.3 um)
  data/scan.json            -- that scan's start time and file list
  data/roads.geojson        -- highways, classed freeway / major / state
                               (same rules as the geologic maps)
  data/places.geojson       -- incorporated cities on the map, for labels
  data/counties.geojson     -- county + state lines around the map

    python3 fetch_data.py                  # newest scan
    python3 fetch_data.py --time 2026-12-06T19:41   # a specific scan (UTC)

GOES data: NOAA's public "noaa-goes18" bucket on AWS Open Data, read
anonymously. Highways/cities: US Census TIGER 2024, refined by the repo's
OpenStreetMap extracts in ../maps (see classify_roads). Census files are
cached in data/_cache/ after the first run.
"""
import argparse
import io
import json
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import boto3
import geopandas as gpd
import pandas as pd
import requests
from botocore import UNSIGNED
from botocore.config import Config
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import unary_union

BUCKET = "noaa-goes18"  # GOES-18 is the current operational GOES-West satellite
PRODUCT = "ABI-L1b-RadC"  # CONUS sector (PACUS for GOES-West), every 5 minutes
BANDS = ["C01", "C02", "C03", "C07", "C13"]

MAPS_DIR = "../maps"
TIGER = "https://www2.census.gov/geo/tiger/TIGER2024"
STATES = {"41": "OR", "53": "WA"}

# Hermiston, OR (Census internal point) and how much ground the map covers.
CENTER_LON, CENTER_LAT = -119.2895, 45.8404
# Context fetched around Hermiston for roads/places/counties (degrees);
# comfortably bigger than any --radius-km build_map.py allows.
CONTEXT = box(CENTER_LON - 1.8, CENTER_LAT - 1.3, CENTER_LON + 1.8, CENTER_LAT + 1.3)


# ---------- GOES-18 ----------
def scan_start(key):
    # ..._sYYYYDDDHHMMSSs_e...  (DDD = day of year, last digit = tenths of a second)
    return datetime.strptime(key.split("_s")[1][:13], "%Y%j%H%M%S").replace(tzinfo=timezone.utc)


def list_scans(s3, hours):
    """{scan start: {band: key}} for every CONUS scan in the given UTC hours."""
    scans = {}
    for hr in hours:
        prefix = f"{PRODUCT}/{hr:%Y/%j/%H}/"
        token = None
        while True:
            kw = {"Bucket": BUCKET, "Prefix": prefix}
            if token:
                kw["ContinuationToken"] = token
            resp = s3.list_objects_v2(**kw)
            for o in resp.get("Contents", []):
                k = o["Key"]
                band = k.split("-M6")[1][:3] if "-M6" in k else None
                if band in BANDS:
                    scans.setdefault(scan_start(k), {})[band] = k
            if not resp.get("IsTruncated"):
                break
            token = resp["NextContinuationToken"]
    return scans


def fetch_goes(when=None):
    s3 = boto3.client("s3", config=Config(signature_version=UNSIGNED, max_pool_connections=16))
    ref = when or datetime.now(timezone.utc)
    hours = [ref - timedelta(hours=1), ref] if when is None else [ref]
    scans = list_scans(s3, hours)
    complete = {t: b for t, b in scans.items() if len(b) == len(BANDS)
                and (when is None or t <= when + timedelta(minutes=5))}
    if not complete:
        raise SystemExit("no complete GOES-18 CONUS scan found for that time")
    t = max(complete) if when is None else min(complete, key=lambda s: abs(s - when))
    keys = complete[t]

    os.makedirs("data/goes", exist_ok=True)
    for old in os.listdir("data/goes"):  # one scan at a time
        if old.endswith(".nc") and os.path.join("data/goes", old) not in [
                os.path.join("data/goes", os.path.basename(k)) for k in keys.values()]:
            os.remove(os.path.join("data/goes", old))

    def get(key):
        path = os.path.join("data/goes", os.path.basename(key))
        if not os.path.exists(path):
            s3.download_file(BUCKET, key, path)
        return path

    with ThreadPoolExecutor(len(keys)) as ex:
        files = list(ex.map(get, keys.values()))
    json.dump({"satellite": "GOES-18", "product": PRODUCT, "scan_start": t.isoformat(),
               "files": files}, open("data/scan.json", "w"), indent=1)
    print(f"GOES-18 CONUS scan {t:%Y-%m-%d %H:%M} UTC: {len(files)} bands")


# ---------- Census / OSM basemap (same rules as the geologic maps) ----------
def cached(url):
    os.makedirs("data/_cache", exist_ok=True)
    path = os.path.join("data/_cache", os.path.basename(url))
    if not os.path.exists(path):
        r = requests.get(url, timeout=600)
        r.raise_for_status()
        open(path, "wb").write(r.content)
    return path


def round_coords(geom_json, nd=5):
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(v, nd) for v in c]
    return {"type": geom_json["type"], "coordinates": r(geom_json["coordinates"])}


def write(features, path):
    json.dump({"type": "FeatureCollection", "features": features}, open(path, "w"))
    print(f"wrote {path} ({len(features)} features)")


OSM_FILES = ["washington_roads.geojson", "oregon_roads.geojson", "idaho_roads_north.geojson"]
OSM_SNAP_DEG = 0.0008  # ~70 m: how close a TIGER road must be to "be" an OSM road


def osm_roads(clip):
    """The repo's OSM motorway and trunk lines in `clip` (Columbia Basin +
    I-5 corridor coverage), used to refine TIGER's classes."""
    motorway, trunk = [], []
    for fn in OSM_FILES:
        for f in json.load(open(f"{MAPS_DIR}/{fn}"))["features"]:
            hwy = f["properties"].get("highway")
            if hwy not in ("motorway", "trunk"):
                continue
            g = shape(f["geometry"])
            if g.intersects(clip):
                (motorway if hwy == "motorway" else trunk).append(g.intersection(clip))
    return unary_union(motorway), unary_union(trunk)


def classify_roads(roads, clip):
    """TIGER primary/secondary roads -> freeway / major / state, exactly as
    ../county-geology-map does it: TIGER S1100 (limited access) = freeway,
    demoted to major where OSM maps it as a trunk; OSM motorways TIGER
    missed are added; US routes = major; the rest = state highway."""
    motorway, trunk = osm_roads(clip)
    mw_buf = motorway.buffer(OSM_SNAP_DEG) if not motorway.is_empty else None
    tr_buf = trunk.buffer(OSM_SNAP_DEG) if not trunk.is_empty else None
    out = {"freeway": [], "major": [], "state": []}
    for r in roads.itertuples():
        g = r.geometry.intersection(clip)
        if g.is_empty:
            continue
        if r.MTFCC == "S1100":
            demote = g.intersection(tr_buf) if tr_buf is not None else None
            if demote is not None and mw_buf is not None:
                demote = demote.difference(mw_buf)
            if demote is not None and not demote.is_empty and demote.length > 0:
                out["major"].append(demote)
                g = g.difference(tr_buf if mw_buf is None else tr_buf.difference(mw_buf))
            if not g.is_empty:
                out["freeway"].append(g)
        elif r.RTTYP == "U":
            out["major"].append(g)
        else:
            out["state"].append(g)
    if not motorway.is_empty:
        out["freeway"].append(motorway)
    feats = []
    for cls, geoms in out.items():
        for g in geoms:
            g = g.simplify(0.0002)
            if not g.is_empty:
                feats.append({"type": "Feature", "properties": {"class": cls},
                              "geometry": round_coords(mapping(g), 5)})
    return feats


def fetch_basemap():
    roads = pd.concat([gpd.read_file(cached(f"{TIGER}/PRISECROADS/tl_2024_{st}_prisecroads.zip"))
                       for st in STATES])
    write(classify_roads(roads[roads.intersects(CONTEXT)], CONTEXT), "data/roads.geojson")

    out = []
    for st, abbr in STATES.items():
        places = gpd.read_file(cached(f"{TIGER}/PLACE/tl_2024_{st}_place.zip"))
        places = places[places.CLASSFP.str.startswith("C")]  # incorporated cities/towns
        for p in places.itertuples():
            # Census's internal point sits at the town center.
            pt = Point(float(p.INTPTLON), float(p.INTPTLAT))
            if CONTEXT.contains(pt):
                out.append({"type": "Feature",
                            "properties": {"name": p.NAME, "state": abbr,
                                           "aland_km2": round(p.ALAND / 1e6, 2)},
                            "geometry": mapping(pt)})
    write(out, "data/places.geojson")

    counties = gpd.read_file(cached(f"{TIGER}/COUNTY/tl_2024_us_county.zip"),
                             bbox=CONTEXT.bounds).to_crs(4326)
    counties = counties[counties.STATEFP.isin(STATES)]
    write([{"type": "Feature", "properties": {"state": c.STATEFP, "name": c.NAME},
            "geometry": round_coords(mapping(c.geometry.simplify(0.0002)))}
           for c in counties.itertuples()], "data/counties.geojson")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--time", help="scan time, UTC (YYYY-MM-DDTHH:MM); default newest")
    ap.add_argument("--skip-basemap", action="store_true",
                    help="only refresh the satellite data (roads/places already fetched)")
    args = ap.parse_args()
    os.makedirs("data", exist_ok=True)
    when = (datetime.strptime(args.time, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
            if args.time else None)
    fetch_goes(when)
    if not (args.skip_basemap and os.path.exists("data/roads.geojson")):
        fetch_basemap()


if __name__ == "__main__":
    main()
