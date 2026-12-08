"""
One-off square graphic of the fireball over Lake County, Oregon at
02:17:36 PT on Dec 2, 2026 (10:17:36 UTC).

Pulls, anonymously from NOAA's public AWS Open Data buckets:
  - GLM-L2-LCFA from GOES-18 (GOES-West) and GOES-19 (GOES-East) for the
    20-second file containing the fireball. GLM is built to detect
    lightning, but it also picks up bright bolides.
  - ABI-L2-CMIPC band 13 (10.3 um "clean" infrared) from GOES-18 for the
    CONUS scan in progress at the time. This is the satellite backdrop.

GLM places every detection on a "lightning ellipsoid" about 14 km above
the Earth's surface. A bolide is far higher than that (~80 km), so each
satellite's GLM puts it in the wrong place, displaced away from that
satellite's sub-point (GOES-18 pushes it east-northeast, GOES-19 pushes it
west-northwest). Because both satellites saw the same flash from opposite
sides, we triangulate: cast a ray from each satellite through its GLM
position and find where the two rays pass closest. That gives a
parallax-corrected position and an altitude.

Run from inside this directory (paths to ../maps/ and ../assets/ are
relative to it). Writes output/lake_county_fireball.png.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import boto3
import cartopy.crs as ccrs
import matplotlib
import netCDF4
import numpy as np
from botocore import UNSIGNED
from botocore.config import Config
from shapely.geometry import shape

matplotlib.use("Agg")
import matplotlib.font_manager as fm  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

PACIFIC = ZoneInfo("America/Los_Angeles")

# ---------- event ----------
EVENT_UTC = datetime(2026, 12, 2, 10, 17, 36, tzinfo=timezone.utc)
# Seconds after the GLM file's start within which the fireball was seen
# (both satellites: ~16.0-16.6 s into the 10:17:20 file).
EVENT_WINDOW = (15.5, 17.0)

# Search box for GLM detections. It's wide because each satellite's raw
# (un-corrected) position is pushed ~100 km away from the true one.
SEARCH_LAT = (41.0, 46.0)
SEARCH_LON = (-124.5, -118.0)

SATELLITES = {
    # bucket: (label, nominal sub-satellite longitude fallback, color)
    "noaa-goes18": ("GOES-18", -137.0, "#4FD1FF"),
    "noaa-goes19": ("GOES-19", -75.2, "#FF6FD8"),
}

# GLM lightning ellipsoid: WGS84 + 14 km at the equator, + 6 km at the poles.
WGS84_A, WGS84_B = 6378.137, 6356.752
LIGHTNING_A, LIGHTNING_B = WGS84_A + 14.0, WGS84_B + 6.0
GEO_RADIUS_KM = 42164.16

OUT_DIR = "output"
CACHE_DIR = os.path.join(OUT_DIR, "cache")
MAPS_DIR = "../maps"

s3 = boto3.client("s3", config=Config(signature_version=UNSIGNED))


# ---------- data fetch ----------
def find_key(bucket, product_prefix, when, contains=""):
    """Return the S3 key whose scan-start (_s...) is the latest one at or
    before `when`."""
    doy = when.timetuple().tm_yday
    prefix = f"{product_prefix}/{when.year}/{doy:03d}/{when.hour:02d}/"
    resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
    best = None
    for obj in resp.get("Contents", []):
        key = obj["Key"]
        if contains not in key:
            continue
        start = datetime.strptime(key.split("_s")[1][:13], "%Y%j%H%M%S").replace(tzinfo=timezone.utc)
        if start <= when and (best is None or start > best[0]):
            best = (start, key)
    if best is None:
        raise RuntimeError(f"No {product_prefix} file in {bucket} before {when}")
    return best


def cached_download(bucket, key):
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"{bucket}_{key.split('/')[-1]}")
    if not os.path.exists(path):
        s3.download_file(bucket, key, path)
    return path


def load_glm(bucket):
    file_start, key = find_key(bucket, "GLM-L2-LCFA", EVENT_UTC)
    ds = netCDF4.Dataset(cached_download(bucket, key))
    try:
        sub_lon = float(ds["nominal_satellite_subpoint_lon"][:])
        out = {"sub_lon": sub_lon, "file_start": file_start}
        for kind in ("group", "event"):
            lat = np.asarray(ds[f"{kind}_lat"][:], dtype=float)
            lon = np.asarray(ds[f"{kind}_lon"][:], dtype=float)
            t = np.asarray(ds[f"{kind}_time_offset"][:], dtype=float)
            e = np.asarray(ds[f"{kind}_energy"][:], dtype=float)
            m = ((lat >= SEARCH_LAT[0]) & (lat <= SEARCH_LAT[1]) &
                 (lon >= SEARCH_LON[0]) & (lon <= SEARCH_LON[1]) &
                 (t >= EVENT_WINDOW[0]) & (t <= EVENT_WINDOW[1]))
            out[kind] = {"lat": lat[m], "lon": lon[m], "t": t[m], "e": e[m]}
    finally:
        ds.close()
    print(f"{bucket}: {len(out['group']['t'])} groups / {len(out['event']['t'])} events "
          f"in the fireball window ({key.split('/')[-1]})")
    return out


def load_abi_ir():
    _, key = find_key("noaa-goes18", "ABI-L2-CMIPC", EVENT_UTC, contains="M6C13")
    ds = netCDF4.Dataset(cached_download("noaa-goes18", key))
    try:
        p = ds["goes_imager_projection"]
        h = float(p.perspective_point_height)
        x = np.asarray(ds["x"][:], dtype=float) * h
        y = np.asarray(ds["y"][:], dtype=float) * h
        bt_c = np.ma.filled(ds["CMI"][:].astype(float), np.nan) - 273.15
        crs = ccrs.Geostationary(central_longitude=float(p.longitude_of_projection_origin),
                                 satellite_height=h, sweep_axis=p.sweep_angle_axis)
        scan_start = datetime.strptime(key.split("_s")[1][:13], "%Y%j%H%M%S").replace(tzinfo=timezone.utc)
    finally:
        ds.close()
    print(f"ABI C13: {key.split('/')[-1]}")
    return bt_c, (x.min(), x.max(), y.min(), y.max()), crs, scan_start


# ---------- stereo triangulation ----------
def ellipsoid_ecef(lat, lon, a, b):
    e2 = 1 - (b / a) ** 2
    la, lo = np.radians(lat), np.radians(lon)
    n = a / np.sqrt(1 - e2 * np.sin(la) ** 2)
    return np.array([n * np.cos(la) * np.cos(lo), n * np.cos(la) * np.sin(lo),
                     n * (1 - e2) * np.sin(la)])


def satellite_ecef(sub_lon):
    lo = np.radians(sub_lon)
    return np.array([GEO_RADIUS_KM * np.cos(lo), GEO_RADIUS_KM * np.sin(lo), 0.0])


def ecef_to_geodetic(p):
    x, y, z = p
    e2 = 1 - (WGS84_B / WGS84_A) ** 2
    lon = np.degrees(np.arctan2(y, x))
    r = np.hypot(x, y)
    lat = np.arctan2(z, r * (1 - e2))
    for _ in range(10):
        n = WGS84_A / np.sqrt(1 - e2 * np.sin(lat) ** 2)
        h = r / np.cos(lat) - n
        lat = np.arctan2(z, r * (1 - e2 * n / (n + h)))
    return np.degrees(lat), lon, h


def energy_centroid(groups, t0, t1):
    m = (groups["t"] >= t0) & (groups["t"] < t1)
    if not m.any():
        return None
    w = groups["e"][m]
    return (groups["lat"][m] * w).sum() / w.sum(), (groups["lon"][m] * w).sum() / w.sum()


def triangulate(g_a, g_b, bin_s=0.05):
    """Triangulate the fireball in short time bins where both satellites
    have detections. Returns a list of dicts with lat/lon/alt_km/miss_km."""
    sat_a, sat_b = satellite_ecef(g_a["sub_lon"]), satellite_ecef(g_b["sub_lon"])
    t_lo = max(g_a["group"]["t"].min(), g_b["group"]["t"].min())
    t_hi = min(g_a["group"]["t"].max(), g_b["group"]["t"].max())
    track = []
    for t0 in np.arange(t_lo, t_hi + 1e-6, bin_s):
        ca = energy_centroid(g_a["group"], t0, t0 + bin_s)
        cb = energy_centroid(g_b["group"], t0, t0 + bin_s)
        if ca is None or cb is None:
            continue
        da = ellipsoid_ecef(*ca, LIGHTNING_A, LIGHTNING_B) - sat_a
        db = ellipsoid_ecef(*cb, LIGHTNING_A, LIGHTNING_B) - sat_b
        da, db = da / np.linalg.norm(da), db / np.linalg.norm(db)
        w0 = sat_a - sat_b
        a, b, c, d, e = da @ da, da @ db, db @ db, da @ w0, db @ w0
        den = a * c - b * b
        s, u = (b * e - c * d) / den, (a * e - b * d) / den
        qa, qb = sat_a + s * da, sat_b + u * db
        lat, lon, alt = ecef_to_geodetic((qa + qb) / 2)
        track.append({"t": float(t0 + bin_s / 2), "lat": float(lat), "lon": float(lon),
                      "alt_km": float(alt), "miss_km": float(np.linalg.norm(qa - qb)),
                      "raw_a": ca, "raw_b": cb})
    return track


# ---------- run ----------
glm = {bucket: load_glm(bucket) for bucket in SATELLITES}
g18, g19 = glm["noaa-goes18"], glm["noaa-goes19"]
track = triangulate(g18, g19)
if not track:
    raise SystemExit("No overlapping detections from both satellites -- nothing to triangulate.")
for pt in track:
    print(f"  t+{pt['t']:.3f}s  {pt['lat']:.3f}N {pt['lon']:.3f}  alt {pt['alt_km']:.1f} km  "
          f"(ray miss {pt['miss_km']:.1f} km)")

# Peak brightness: the triangulated bin nearest GOES-18's brightest group.
peak_t = g18["group"]["t"][np.argmax(g18["group"]["e"])]
peak = min(track, key=lambda p: abs(p["t"] - peak_t))
alts = [p["alt_km"] for p in track]
first_t = min(g18["group"]["t"].min(), g19["group"]["t"].min())
last_t = max(g18["group"]["t"].max(), g19["group"]["t"].max())
duration = last_t - first_t
start_utc = g18["file_start"] + timedelta(seconds=float(first_t))

os.makedirs(OUT_DIR, exist_ok=True)
json.dump({
    "event_start_utc": start_utc.isoformat(),
    "duration_s": round(float(duration), 2),
    "peak": {k: peak[k] for k in ("lat", "lon", "alt_km")},
    "track": [{k: p[k] for k in ("t", "lat", "lon", "alt_km", "miss_km")} for p in track],
}, open(os.path.join(OUT_DIR, "fireball_triangulation.json"), "w"), indent=2)

bt_c, abi_extent, abi_crs, abi_scan = load_abi_ir()

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# ---------- figure / projection ----------
EXTENT = [-123.55, -118.85, 41.85, 44.9]
CENTER_LON, CENTER_LAT = -121.2, 43.4
proj = ccrs.NearsidePerspective(central_longitude=CENTER_LON, central_latitude=CENTER_LAT,
                                satellite_height=4_000_000)
pc = ccrs.PlateCarree()

fig = plt.figure(figsize=(10, 10), dpi=200)
fig.patch.set_facecolor("#f7f6f2")
ax = fig.add_axes([0.04, 0.06, 0.92, 0.80], projection=proj)
ax.set_extent(EXTENT, crs=pc)

# ---------- satellite IR backdrop ----------
# Inverted grayscale (cold cloud tops white, warm ground dark), the usual
# look for longwave IR, with a slight blue-slate cast to sit with the
# repo's palette.
ir_cmap = LinearSegmentedColormap.from_list("ir", [
    (0.00, "#ffffff"),
    (0.35, "#c9ccd4"),
    (0.70, "#5d6270"),
    (1.00, "#1e2129"),
])
ax.imshow(bt_c, origin="upper", extent=abi_extent, transform=abi_crs, cmap=ir_cmap,
          vmin=-60, vmax=15, interpolation="bilinear", regrid_shape=1600, zorder=1)

# ---------- boundaries ----------
states = json.load(open(f"{MAPS_DIR}/states_lakes_slim.json"))
lake_geoms = [shape(f["geometry"]) for f in states["features"]
              if f["properties"].get("admin") == "United States of America"
              and "Lake" in f["properties"].get("featurecla", "")]
ax.add_geometries(lake_geoms, crs=pc, facecolor="none", edgecolor="#aeb3bf",
                  linewidth=0.5, alpha=0.7, zorder=3)

admin1 = json.load(open(f"{MAPS_DIR}/admin1_boundary_lines.json"))
ax.add_geometries([shape(f["geometry"]) for f in admin1["features"]], crs=pc,
                  facecolor="none", edgecolor="#e6e3da", linewidth=1.2, zorder=4)

land = json.load(open(f"{MAPS_DIR}/land_slim.json"))
ax.add_geometries([shape(f["geometry"]) for f in land["features"]], crs=pc,
                  facecolor="none", edgecolor="#e6e3da", linewidth=1.0, zorder=4)

counties = json.load(open(f"{MAPS_DIR}/counties_wa_or_id.geojson"))
lake_county = None
other_counties = []
for f in counties["features"]:
    if f["properties"].get("id") == "41037":  # Lake County, OR (FIPS 41037)
        lake_county = shape(f["geometry"])
    else:
        other_counties.append(shape(f["geometry"]))
ax.add_geometries(other_counties, crs=pc, facecolor="none", edgecolor="#9ea3ae",
                  linewidth=0.5, alpha=0.8, zorder=4)
ax.add_geometries([lake_county], crs=pc, facecolor="#FFD84D", alpha=0.05,
                  edgecolor="none", zorder=4)
ax.add_geometries([lake_county], crs=pc, facecolor="none", edgecolor="#FFD84D",
                  linewidth=2.0, zorder=5)
lc_label = ax.text(-120.05, 42.42, "LAKE COUNTY", transform=pc, ha="center", va="center",
                   fontproperties=f_bold, fontsize=13, color="#FFD84D", alpha=0.95, zorder=9)
lc_label.set_path_effects([pe.withStroke(linewidth=3, foreground="#1e2129", alpha=0.7)])

# ---------- raw GLM positions (parallax) ----------
for bucket, (label, _, color) in SATELLITES.items():
    ev = glm[bucket]["event"]
    ax.scatter(ev["lon"], ev["lat"], transform=pc, s=46, marker="s", facecolor=color,
               edgecolor="white", linewidths=0.4, alpha=0.55, zorder=6)

# Dashed "parallax" lines from each satellite's raw position to the fix.
for raw_key, (_, _, color) in zip(("raw_a", "raw_b"), (SATELLITES["noaa-goes18"], SATELLITES["noaa-goes19"])):
    rlat, rlon = peak[raw_key]
    ax.plot([rlon, peak["lon"]], [rlat, peak["lat"]], transform=pc, color=color,
            linewidth=1.6, linestyle=(0, (4, 3)), alpha=0.95, zorder=7,
            path_effects=[pe.withStroke(linewidth=3.2, foreground="#1e2129", alpha=0.5)])

# ---------- triangulated fireball ----------
lons = [p["lon"] for p in track]
lats = [p["lat"] for p in track]
# soft glow, then a hot core, then the track itself
for size, alpha, color in [(5200, 0.06, "#FF8C00"), (2600, 0.10, "#FF8C00"),
                           (1200, 0.18, "#FFB347"), (500, 0.35, "#FFD84D")]:
    ax.scatter([peak["lon"]], [peak["lat"]], transform=pc, s=size, color=color,
               alpha=alpha, edgecolor="none", zorder=8)
ax.plot(lons, lats, transform=pc, color="#FFF4C2", linewidth=3.5, solid_capstyle="round",
        zorder=9, path_effects=[pe.withStroke(linewidth=7, foreground="#FF8C00", alpha=0.6)])
ax.scatter([peak["lon"]], [peak["lat"]], transform=pc, s=260, marker="*", color="white",
           edgecolor="#FF1E56", linewidths=1.3, zorder=10)

# ---------- city labels ----------
cities = [
    ("Eugene", -123.0868, 44.0521, "right"),
    ("Bend", -121.3153, 44.0582, "right"),
    ("Redmond", -121.1739, 44.2726, "left"),
    ("Prineville", -120.8345, 44.2999, "right"),
    ("La Pine", -121.5039, 43.6704, "left"),
    ("Fort Rock", -121.0573, 43.3557, "left"),
    ("Christmas Valley", -120.6378, 43.2382, "right"),
    ("Silver Lake", -121.0428, 43.1254, "left"),
    ("Paisley", -120.5419, 42.6929, "right"),
    ("Lakeview", -120.3486, 42.1888, "right"),
    ("Klamath Falls", -121.7817, 42.2249, "left"),
    ("Chiloquin", -121.8661, 42.5774, "left"),
    ("Burns", -119.0547, 43.5863, "left"),
    ("Roseburg", -123.3417, 43.2165, "right"),
]
for name, lon, lat, side in cities:
    ax.plot(lon, lat, marker="o", markersize=4, color="white", markeredgecolor="#1e2129",
            markeredgewidth=0.8, transform=pc, zorder=11)
    ha = "left" if side == "right" else "right"
    dx = 0.07 if side == "right" else -0.07
    txt = ax.text(lon + dx, lat, name, transform=pc, ha=ha, va="center",
                  fontproperties=f_med, fontsize=10.5, color="white", zorder=12)
    txt.set_path_effects([pe.withStroke(linewidth=2.2, foreground="#1e2129", alpha=0.75)])

# ---------- frame ----------
ax.spines["geo"].set_edgecolor("black")
ax.spines["geo"].set_linewidth(1.6)

fig.canvas.draw()
map_pos = ax.get_position()
left_x, right_x, top_y = map_pos.x0, map_pos.x1, map_pos.y1
center_x = (map_pos.x0 + map_pos.x1) / 2

# ---------- logo (bottom-right) ----------
LOGO_PATH = "../assets/ingalls_weather_logo.png"
if os.path.exists(LOGO_PATH):
    logo_img = plt.imread(LOGO_PATH)
    img_h, img_w = logo_img.shape[:2]
    fig_w_in, fig_h_in = fig.get_size_inches()
    dpi = fig.get_dpi()
    inset_x = 22 / (fig_w_in * dpi)
    inset_y = 22 / (fig_h_in * dpi)
    logo_w = 0.10 * (map_pos.x1 - map_pos.x0)
    logo_h = logo_w * fig_w_in * (img_h / img_w) / fig_h_in
    logo_ax = fig.add_axes([map_pos.x1 - inset_x - logo_w, map_pos.y0 + inset_y, logo_w, logo_h],
                           zorder=20)
    logo_ax.imshow(logo_img)
    logo_ax.axis("off")
else:
    print(f"NOTE: no logo found at {LOGO_PATH} -- skipping logo placement.")

# ---------- title / subtitle ----------
event_pt = EVENT_UTC.astimezone(PACIFIC)
subtitle_y = top_y + 0.016
title_y = subtitle_y + 0.034
fig.text(left_x, title_y, "Fireball Over Lake County, Oregon",
         fontproperties=f_bold, fontsize=22, color="#2b2a26")
fig.text(left_x, subtitle_y,
         f"{event_pt.strftime('%a %b')} {event_pt.day}, {event_pt.year} · "
         f"{event_pt.strftime('%-I:%M:%S %p')} PT — seen by lightning sensors on two GOES satellites",
         fontproperties=f_reg, fontsize=11.5, color="#5a584f")

# ---------- legend / info box ----------
legend_handles = [
    Line2D([0], [0], marker="*", color="none", markerfacecolor="white", markeredgecolor="#FF1E56",
           markersize=15, label="Fireball (two-satellite fix)"),
    Line2D([0], [0], marker="s", color="none", markerfacecolor=SATELLITES["noaa-goes18"][2],
           markeredgecolor="white", markersize=9, label="Where GOES-18 GLM placed it"),
    Line2D([0], [0], marker="s", color="none", markerfacecolor=SATELLITES["noaa-goes19"][2],
           markeredgecolor="white", markersize=9, label="Where GOES-19 GLM placed it"),
]
alt_lo, alt_hi = min(alts), max(alts)
leg = fig.legend(handles=legend_handles, loc="upper right",
                 bbox_to_anchor=(right_x - 0.012, top_y - 0.012),
                 bbox_transform=fig.transFigure, frameon=True, facecolor="white",
                 edgecolor="#d8d5cc", framealpha=0.95, prop=f_reg, fontsize=9.5, borderpad=0.8,
                 title=(f"Altitude ~{alt_lo:.0f}–{alt_hi:.0f} km ({alt_lo * 0.6214:.0f}–{alt_hi * 0.6214:.0f} mi)"
                        f"  ·  Visible ~{duration:.1f} s"),
                 title_fontproperties=f_med)
leg.get_title().set_fontsize(10)
leg._legend_box.align = "left"
leg.get_frame().set_linewidth(0.8)

# ---------- attribution ----------
abi_pt = abi_scan.astimezone(PACIFIC)
fig.text(center_x, map_pos.y0 - 0.028,
         f"Background: GOES-18 ABI clean IR (band 13), scan starting {abi_pt.strftime('%-I:%M %p')} PT. "
         "Raw GLM positions are offset by parallax.",
         fontproperties=f_reg, fontsize=8.5, color="#5a584f", ha="center")
fig.text(center_x, map_pos.y0 - 0.046,
         "NOAA GOES-18 / GOES-19 GLM + ABI / US Census (counties) — Ingalls Weather",
         fontproperties=f_reg, fontsize=8.5, color="#5a584f", ha="center")

out_path = os.path.join(OUT_DIR, "lake_county_fireball.png")
plt.savefig(out_path, facecolor=fig.get_facecolor())
print(f"saved {out_path}")
