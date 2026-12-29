"""
Fetch everything build_map.py draws, into data/:

  alerts.json   active Wind Advisories in the frame (api.weather.gov)
  zones.json    the forecast-zone polygons those advisories cover
  roads.json    primary + secondary roads (Census TIGERweb)
  lakes.json    the Columbia, Snake and larger lakes (Census TIGERweb)
  terrain.npz   elevation (AWS Terrain Tiles)

Only alerts.json and zones.json change from one advisory to the next, so the
basemap files are fetched once and then reused.
"""

import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
from PIL import Image
from scipy.ndimage import map_coordinates
from shapely.geometry import box, shape

DATA_DIR = Path(__file__).resolve().parent / "data"
HEADERS = {"User-Agent": "weather-map-script"}
EVENT = "Wind Advisory"
AREA = "WA,OR"

TIGER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb"
TERRAIN_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def _get(url, **params):
    for attempt in range(3):
        try:
            r = requests.get(url, params=params or None, headers=HEADERS, timeout=60)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 2:
                raise


def fetch_alerts(bbox):
    feats = _get("https://api.weather.gov/alerts/active", area=AREA, event=EVENT).json()["features"]
    if not feats:
        raise SystemExit(f"No active {EVENT} in {AREA}. Use --cached to re-render the saved one.")
    alerts = [{k: f["properties"][k] for k in
               ("id", "event", "senderName", "areaDesc", "sent", "onset", "ends", "description")}
              | {"zones": f["properties"]["geocode"]["UGC"]} for f in feats]
    ids = sorted({z for a in alerts for z in a["zones"]})
    with ThreadPoolExecutor(6) as ex:
        geoms = ex.map(lambda z: _get(f"https://api.weather.gov/zones/forecast/{z}").json()["geometry"], ids)
        zones = dict(zip(ids, geoms))
    # Keep only what the map can show.
    zones = {k: g for k, g in zones.items() if shape(g).intersects(box(*bbox))}
    alerts = [a for a in alerts if zones.keys() & set(a["zones"])]
    (DATA_DIR / "alerts.json").write_text(json.dumps(alerts, indent=1))
    (DATA_DIR / "zones.json").write_text(json.dumps(zones))


def _tiger(layer, bbox, where, fields):
    d = _get(f"{TIGER}/{layer}/query", where=where, geometry=",".join(map(str, bbox)),
             geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326, outFields=fields,
             geometryPrecision=5, f="geojson").json()
    if "error" in d or d.get("exceededTransferLimit") or d.get("properties", {}).get("exceededTransferLimit"):
        raise RuntimeError(f"TIGERweb {layer}: incomplete or failed response")
    return d["features"]


def fetch_roads(bbox):
    feats = _tiger("Transportation/MapServer/2", bbox, "1=1", "NAME,MTFCC")
    feats += _tiger("Transportation/MapServer/4", bbox, "1=1", "NAME,MTFCC")
    (DATA_DIR / "roads.json").write_text(json.dumps(feats))


def fetch_lakes(bbox):
    feats = _tiger("Hydro/MapServer/1", bbox, "AREAWATER > 2000000", "NAME,AREAWATER")
    (DATA_DIR / "lakes.json").write_text(json.dumps(feats))


def _tile_xy(lon, lat, z):
    n = 2 ** z
    return (lon + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n


def fetch_terrain(lon, lat, zoom=10):
    """Elevation (m) on the regular grid lon x lat (lat ascending)."""
    x0, y0 = _tile_xy(lon[0], lat[-1], zoom)
    x1, y1 = _tile_xy(lon[-1], lat[0], zoom)
    tx, ty = range(int(x0), int(x1) + 1), range(int(y0), int(y1) + 1)
    mosaic = np.zeros((len(ty) * 256, len(tx) * 256), dtype=np.float32)

    def tile(ij):
        i, j = ij
        img = Image.open(io.BytesIO(_get(TERRAIN_URL.format(z=zoom, x=tx[i], y=ty[j])).content)).convert("RGB")
        a = np.asarray(img).astype(np.float32)
        mosaic[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(tile, [(i, j) for j in range(len(ty)) for i in range(len(tx))]))
    px, py = _tile_xy(*np.meshgrid(lon, lat), zoom)
    dem = map_coordinates(mosaic, [(py - ty[0]) * 256 - 0.5, (px - tx[0]) * 256 - 0.5], order=1, mode="nearest")
    np.savez_compressed(DATA_DIR / "terrain.npz", lon=lon, lat=lat, dem=dem.astype(np.float32))


def fetch_all(lon, lat, alerts=True):
    """Refresh the alerts (unless alerts=False) and fetch any missing basemap file."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    bbox = (lon[0], lat[0], lon[-1], lat[-1])
    jobs = [lambda: fetch_alerts(bbox)] if alerts else []
    if not (DATA_DIR / "roads.json").exists():
        jobs.append(lambda: fetch_roads(bbox))
    if not (DATA_DIR / "lakes.json").exists():
        jobs.append(lambda: fetch_lakes(bbox))
    if not (DATA_DIR / "terrain.npz").exists():
        jobs.append(lambda: fetch_terrain(lon, lat))
    with ThreadPoolExecutor(4) as ex:
        for fut in [ex.submit(j) for j in jobs]:
            fut.result()
