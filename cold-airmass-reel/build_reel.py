"""
Cold Airmass Reel -- Facebook/Instagram Reel builder
Ingalls Weather

A 1080x1920 (9:16) MP4 that follows an arctic airmass across the North
Pacific with WindBorne WeatherMesh-6 (WM-6): the camera rides the air
itself -- the median of 700 mb back-trajectories released in the cold air
over the Pacific Northwest and Northern Rockies -- from wherever that air
was days earlier (e.g. Siberia) to its arrival. 700 mb temperatures below
-15 C are shaded on darkened satellite imagery. Days before the latest
run are WM-6's own analyses; the rest is the latest run's forecast, and
the time stamp says which. Also writes a PNG of the arrival frame for the
reel's cover.

DATA SOURCES
------------
  700 mb temperature and wind: WindBorne WM-6 global (0.25 deg), ensemble
    mean by default, via the gridded API (WB_API_KEY), range-read out of
    each step's archived zarr zip -- see wm6_fetch.py.
  Basemap: Esri World Imagery tiles.

See README.md for methodology (trajectories, the camera, interpolation
between 3-hourly steps) and usage.
"""

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from multiprocessing import Pool
from zoneinfo import ZoneInfo

import numpy as np
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from PIL import Image, ImageDraw
from pyproj import Proj
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d, map_coordinates

import wm6_fetch

# ---------- paths / fonts ----------
HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(HERE, "output")
CACHE_DIR = os.path.join(OUTPUT_DIR, "cache")
TILE_DIR = os.path.join(CACHE_DIR, "tiles")
LOGO_PATH = os.path.join(HERE, "..", "assets", "ingalls_weather_logo.png")
MAPS_DIR = os.path.join(HERE, "..", "maps")
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"


def _font(name):
    path = FONT_DIR + f"Poppins-{name}.ttf"
    if os.path.exists(path):
        return fm.FontProperties(fname=path)
    return fm.FontProperties(family="DejaVu Sans", weight=name.lower())


f_bold = _font("Bold")
f_semi = _font("SemiBold")
f_med = _font("Medium")
f_reg = _font("Regular")

LOCAL_TZ = ZoneInfo("America/Los_Angeles")
EARTH_R = 6371000.0
STEP = timedelta(hours=wm6_fetch.STEP_HOURS)

# ---------- frame ----------
# Same reel geometry as ../low-tracking-radar-loop/: 1080x1920, full-bleed,
# with all text between the top 14% and bottom 35% that Facebook's reel
# UI covers.
FRAME_W, FRAME_H = 1080, 1920
DPI = 200
SAFE_TOP = 0.14
LOGO_WIDTH = 0.13
LABEL_HEADER_GAP_PX = 6
# Frame width in ground km. ~1,700 km keeps the airmass and a few hundred
# km around it in view ("moderately zoomed in"); the frame is then
# ~3,000 km tall.
VIEW_KM = 1700
# ...widening to this while the air crosses the ocean, so the lows it
# swirls through and the -15 C edge's surges stay in view, then easing
# back so the arrival (and cover) frame keeps the tighter framing. The
# zoom-out ramps over OCEAN_ZOOM_RAMP (fractions of the start->arrival
# trip) and is held between the ramps; cosine eases at both ends.
OCEAN_VIEW_KM = 2400
OCEAN_ZOOM_RAMP = ((0.05, 0.30), (0.70, 0.92))
# Overlay fields are computed on a grid this many times coarser than the
# frame, then upsampled -- WM-6's 0.25 deg spacing is ~18 output px, so
# nothing is lost.
FIELD_COARSEN = 3

# ---------- the airmass ----------
LEVEL_HPA = 700
SHADE_BELOW_C = -15.0
# Shading fades in over this many degrees below the threshold, so the
# -15 C edge is soft rather than a hard cutout.
SHADE_FADE_C = 1.5
# Opacity grows with coldness: light at the -15 C edge, so terrain shows
# through the marginal air, solid in the core.
SHADE_ALPHA_EDGE = 0.50
SHADE_ALPHA_CORE = 0.88
SHADE_ALPHA_CORE_C = -32.0
# Thin outline on the -15 C edge -- over dark ocean the translucent edge
# shading alone nearly disappears, and the edge advancing is the story.
EDGE_COLOR = (0.80, 0.90, 1.0, 0.75)
LEGEND_MIN_C = -40.0
# Where the trajectories are released: the cold air (below SHADE_BELOW_C)
# in this lat/lon box at the arrival time -- WA, OR, ID, western MT and
# the BC/Alberta border country.
TARGET_BOX = (42.0, 50.0, -123.0, -108.0)  # lat0, lat1, lon0, lon1
TRAJ_DT_S = 1800.0
TRAJ_RELEASE_DEG = 0.5
# The camera track is the parcels' median, smoothed this much (hours,
# gaussian sigma). Parcels circle inside lows along the way -- on the
# 2026-12-13..22 case the median made a 2-day V over the Bering Sea --
# and at 12 h the camera swung south and back with it; 36 h leaves one
# clean arc at a near-even pace.
TRACK_SMOOTH_H = 36.0

# ---------- basemap ----------
ESRI_URL = ("https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}")
SAT_BRIGHTNESS = 0.72

# Ingalls Weather's standard temperature color table -- the fixed
# Kelvin-to-RGB curve from ../columbia-basin-temps/ (copied verbatim, as
# ../wm6-synoptic-maps/build_850mb_map.py does), so a color means the same
# temperature here as on every other Ingalls temperature map. Only its
# -15 C and colder end shows.
TEMP_COLOR_TABLE = [
    (205.53962824635747, [20, 1, 11]),
    (220.54105933801642, [72, 2, 42]),
    (223.30970412365585, [114, 5, 69]),
    (226.07834890929527, [156, 7, 95]),
    (228.8469936949347, [190, 31, 133]),
    (231.61563848057412, [216, 33, 184]),
    (234.38428326621354, [224, 94, 226]),
    (237.15292805185297, [208, 143, 208]),
    (239.9215728374924, [198, 174, 206]),
    (242.71111221757047, [177, 149, 200]),
    (245.48274194527255, [153, 122, 186]),
    (248.25437167297463, [120, 90, 160]),
    (251.02600140067673, [95, 67, 136]),
    (253.7976311283788, [75, 44, 128]),
    (256.5692608560809, [52, 34, 130]),
    (259.2740222360249, [44, 54, 150]),
    (262.11252031148507, [62, 73, 174]),
    (264.88415003918715, [79, 90, 198]),
    (267.13811875987665, [90, 128, 206]),
    (269.1251668409579, [100, 165, 214]),
    (271.1122149220392, [94, 194, 212]),
    (273.0992630031204, [40, 142, 160]),
    (275.0863110842017, [24, 105, 120]),
    (279.0604072463642, [28, 108, 79]),
    (283.03450340852675, [39, 132, 85]),
    (286.97216346781227, [60, 150, 83]),
    (289.741977590991, [112, 172, 91]),
    (292.5117917141697, [159, 190, 91]),
    (295.2816058373485, [208, 200, 84]),
    (298.0514199605272, [204, 172, 70]),
    (300.8212340837059, [212, 146, 61]),
    (303.5910482068847, [218, 121, 35]),
    (306.3608623300634, [208, 90, 31]),
    (309.13067645324213, [216, 59, 32]),
    (311.9004905764209, [182, 32, 7]),
    (314.6703046995996, [142, 36, 19]),
    (317.44011882277835, [102, 23, 10]),
    (320.20993294595706, [142, 15, 54]),
    (322.9797470691358, [194, 50, 94]),
    (325.74956119231456, [216, 120, 149]),
    (332.71070543555834, [204, 16, 171]),
]
TEMP_KMIN, TEMP_KMAX = TEMP_COLOR_TABLE[0][0], TEMP_COLOR_TABLE[-1][0]

# ---------- places ----------
# Name-only labels in the house style (see CLAUDE.md: centered on the
# point, no dot, white Poppins SemiBold on a 50% black rounded box).
# Spaced for the ~1,700 km frame; (name, lat, lon, nudge_pt) -- nudge
# moves a label up (+) or down (-) where it would crowd a neighbor.
PLACES = [
    ("Magadan", 59.57, 150.80, 0),
    ("Anadyr", 64.73, 177.51, 0),
    ("Nome", 64.50, -165.41, 0),
    ("Fairbanks", 64.84, -147.72, 0),
    ("Anchorage", 61.22, -149.90, 0),
    ("Juneau", 58.30, -134.42, 0),
    ("Adak", 51.88, -176.66, 0),
    ("Cold Bay", 55.20, -162.72, 0),
    ("Prince Rupert", 54.31, -130.32, 0),
    ("Prince George", 53.92, -122.75, 0),
    ("Vancouver", 49.28, -123.12, 0),
    ("Seattle", 47.61, -122.33, 0),
    ("Portland", 45.52, -122.68, -4),
    ("Spokane", 47.66, -117.43, 0),
    ("Tri-Cities", 46.23, -119.21, 6),
    ("Boise", 43.62, -116.20, 0),
    ("Medford", 42.33, -122.87, 0),
    ("San Francisco", 37.77, -122.42, 0),
    ("Salt Lake City", 40.76, -111.89, 0),
    ("Las Vegas", 36.17, -115.14, 0),
    ("Calgary", 51.05, -114.07, 0),
]
# 0.75x the house 12.5 pt: at the reel's 1,700 km zoom the full size
# crowded the Seattle/Portland/Tri-Cities cluster.
PLACE_FONTSIZE = 9.4
# Regions: spaced-out caps, no box -- the classic atlas convention, so
# they read as areas rather than places.
REGIONS = [
    ("SIBERIA", 66.0, 158.0),
    ("BERING SEA", 58.0, -177.0),
    ("GULF OF ALASKA", 55.0, -145.0),
    ("PACIFIC OCEAN", 44.0, -135.0),
]


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def build_temp_cmap():
    span = TEMP_KMAX - TEMP_KMIN
    stops = [((k - TEMP_KMIN) / span, [c / 255 for c in rgb]) for k, rgb in TEMP_COLOR_TABLE]
    return LinearSegmentedColormap.from_list("ingalls_temp", stops, N=1024)


TEMP_CMAP = build_temp_cmap()
TEMP_NORM = Normalize(TEMP_KMIN, TEMP_KMAX)


# =====================================================================
# Data
# =====================================================================

def parse_utc(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def to_dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load_fields(start, product, init, default_days_before=5):
    """Analyses from `start` (default: `default_days_before` days before
    the run's forecast zero) up to the forecast zero, then the run.
    Returns (lat, lon360, times, T[K], U, V, forecast_zero)."""
    variables = [f"temperature_{LEVEL_HPA}", f"wind_u_{LEVEL_HPA}", f"wind_v_{LEVEL_HPA}"]
    run = wm6_fetch.fetch_run(CACHE_DIR, variables, product=product, init_time=init)
    run_times = [to_dt(v) for v in run["valid"]]
    fz = run_times[0]
    if start is None:
        start = fz - timedelta(days=default_days_before)
    hist = wm6_fetch.fetch_history(CACHE_DIR, variables, start, fz, product=product)
    if start > fz:
        keep = [i for i, t in enumerate(run_times) if t >= start]
        run = {**run, **{v: run[v][keep] for v in variables}}
        run_times = [run_times[i] for i in keep]
    parts = [hist, run] if hist else [run]
    for p in parts[1:]:
        if not (np.array_equal(p["lat"], parts[0]["lat"]) and np.array_equal(p["lon360"], parts[0]["lon360"])):
            sys.exit("Analysis and run grids differ")
    times = ([to_dt(v) for v in hist["valid"]] if hist else []) + run_times
    T, U, V = (np.concatenate([p[v] for p in parts]).astype(np.float32) for v in variables)
    return parts[0]["lat"], parts[0]["lon360"], times, T, U, V, fz


class Fields:
    """Bilinear sampling of the 3-hourly fields at any time, with the
    700 mb wind carrying the temperature between steps (see
    temperature())."""

    def __init__(self, lat, lon360, times, T, U, V):
        self.lat0, self.dlat = float(lat[0]), float(lat[1] - lat[0])
        self.lon0, self.dlon = float(lon360[0]), float(lon360[1] - lon360[0])
        self.t0 = times[0]
        self.n = len(times)
        self.T, self.U, self.V = T, U, V

    def step_of(self, t):
        return (t - self.t0) / STEP

    def _ij(self, lat, lon):
        return [(lat - self.lat0) / self.dlat, (np.mod(lon, 360.0) - self.lon0) / self.dlon]

    def _at(self, F, k, lat, lon):
        return map_coordinates(F[k], self._ij(lat, lon), order=1, mode="nearest")

    def _k(self, s):
        s = np.clip(s, 0, self.n - 1)
        k = int(min(np.floor(s), self.n - 2))
        return k, s - k

    def wind(self, s, lat, lon):
        k, a = self._k(s)
        u = (1 - a) * self._at(self.U, k, lat, lon) + a * self._at(self.U, k + 1, lat, lon)
        v = (1 - a) * self._at(self.V, k, lat, lon) + a * self._at(self.V, k + 1, lat, lon)
        return u, v

    def temperature(self, s, lat, lon):
        """Temperature at fractional step s. Plain linear blending of two
        3-hourly fields cross-fades a moving front (two ghost edges
        mid-step); instead each field is sampled where the 700 mb wind
        carries the air from/to -- step k's field upstream by a*dt, step
        k+1's downstream by (1-a)*dt -- then blended, so features glide."""
        k, a = self._k(s)
        if a == 0:
            return self._at(self.T, k, lat, lon)
        u, v = self.wind(s, lat, lon)
        dt = STEP.total_seconds()
        dlat = np.degrees(v * dt / EARTH_R)
        dlon = np.degrees(u * dt / (EARTH_R * np.cos(np.radians(lat))))
        t0 = self._at(self.T, k, lat - a * dlat, lon - a * dlon)
        t1 = self._at(self.T, k + 1, lat + (1 - a) * dlat, lon + (1 - a) * dlon)
        return (1 - a) * t0 + a * t1


# =====================================================================
# Following the air
# =====================================================================

def back_trajectories(fields, arrive_s, box):
    """700 mb isobaric back-trajectories (RK2, TRAJ_DT_S) from every
    TRAJ_RELEASE_DEG point in `box` that's colder than SHADE_BELOW_C at
    step arrive_s, run back to step 0. Returns (steps, lat[n_t, n_p],
    lon[n_t, n_p]) at every 3-hourly step, oldest first."""
    la0, la1, lo0, lo1 = box
    gy, gx = np.meshgrid(np.arange(la0, la1 + 1e-6, TRAJ_RELEASE_DEG),
                         np.arange(lo0, lo1 + 1e-6, TRAJ_RELEASE_DEG), indexing="ij")
    y, x = gy.ravel(), gx.ravel()
    cold = fields.temperature(arrive_s, y, x) - 273.15 < SHADE_BELOW_C
    y, x = y[cold], x[cold]
    if y.size < 5:
        sys.exit(f"Only {y.size} release points below {SHADE_BELOW_C} C in the target box at the "
                 "arrival time -- pick another --arrive.")
    log(f"  {y.size} parcels released in the cold air at step {arrive_s:.0f}")

    def vel(s, la, lo):
        u, v = fields.wind(s, la, lo)
        return (np.degrees(v / EARTH_R), np.degrees(u / (EARTH_R * np.cos(np.radians(la)))))

    sub = int(round(STEP.total_seconds() / TRAJ_DT_S))
    dt, ds = -TRAJ_DT_S, -1.0 / sub
    s = float(arrive_s)
    out = [(s, y.copy(), x.copy())]
    while s > 1e-9:
        for _ in range(sub):
            dy1, dx1 = vel(s, y, x)
            ym, xm = y + dy1 * dt / 2, x + dx1 * dt / 2
            dy2, dx2 = vel(s + ds / 2, ym, xm)
            y, x = y + dy2 * dt, x + dx2 * dt
            x = (x + 180) % 360 - 180
            s += ds
        out.append((max(s, 0.0), y.copy(), x.copy()))
    out.reverse()
    return (np.array([o[0] for o in out]), np.array([o[1] for o in out]), np.array([o[2] for o in out]))


def to_xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)


def from_xyz(p):
    p = p / np.linalg.norm(p, axis=-1, keepdims=True)
    return np.degrees(np.arcsin(p[..., 2])), np.degrees(np.arctan2(p[..., 1], p[..., 0]))


class Track:
    """The camera path: the parcels' median position at each step (taken
    on the sphere -- component-wise median of unit vectors -- so it's
    fine across the antimeridian), gaussian-smoothed, then a cubic spline
    in time."""

    def __init__(self, steps, lat, lon, smooth_steps, hold_after=0):
        p = np.median(to_xyz(lat, lon), axis=1)
        if hold_after:  # park the camera after arrival
            p = np.concatenate([p, np.repeat(p[-1:], hold_after, 0)])
            steps = np.concatenate([steps, steps[-1] + np.arange(1, hold_after + 1)])
        p = gaussian_filter1d(p, smooth_steps, axis=0, mode="nearest")
        self.raw = from_xyz(np.median(to_xyz(lat, lon), axis=1))
        self.steps = steps
        self.spline = CubicSpline(steps, p, axis=0)

    def at(self, s):
        s = np.clip(s, self.steps[0], self.steps[-1])
        return from_xyz(self.spline(s))


# =====================================================================
# Basemap
# =====================================================================

def merc_px(lat, lon, z):
    """Global web-mercator pixel coordinates at zoom z (lon unwrapped)."""
    n = 256 * 2 ** z
    lat = np.clip(lat, -85.05, 85.05)
    x = (np.asarray(lon) + 180.0) / 360.0 * n
    y = (1 - np.log(np.tan(np.radians(lat)) + 1 / np.cos(np.radians(lat))) / np.pi) / 2 * n
    return x, y


def get_tile(z, x, y):
    path = os.path.join(TILE_DIR, str(z), str(x), f"{y}.jpg")
    if not os.path.exists(path):
        for attempt in range(4):
            try:
                r = requests.get(ESRI_URL.format(z=z, x=x, y=y), timeout=30,
                                 headers={"User-Agent": "ingalls-weather-reel/1.0"})
                r.raise_for_status()
                break
            except requests.RequestException:
                if attempt == 3:
                    return None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(r.content)
    return Image.open(path).convert("RGB")


class Basemap:
    """Esri imagery mosaic covering every tile any frame touches, held as
    one uint8 array in (unwrapped) web-mercator pixel space. Longitudes
    are unwrapped relative to `lon_ref` so the mosaic can run across the
    antimeridian."""

    def __init__(self, footprint_lat, footprint_lon, z, lon_ref):
        self.z, self.lon_ref = z, lon_ref
        lon_u = self.unwrap(footprint_lon)
        px, py = merc_px(footprint_lat, lon_u, z)
        tx, ty = np.floor(px / 256).astype(int), np.floor(py / 256).astype(int)
        need = set()
        for a, b in zip(tx, ty):
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    need.add((a + dx, b + dy))
        need = {(a, b) for a, b in need if 0 <= b < 2 ** z}
        self.tx0, self.ty0 = min(a for a, _ in need), min(b for _, b in need)
        w = max(a for a, _ in need) - self.tx0 + 1
        h = max(b for _, b in need) - self.ty0 + 1
        log(f"Basemap: {len(need)} Esri tiles at zoom {z} ({w * 256}x{h * 256} px mosaic)")
        self.img = np.zeros((h * 256, w * 256, 3), dtype=np.uint8)

        def one(ab):
            a, b = ab
            return ab, get_tile(z, a % 2 ** z, b)

        with ThreadPoolExecutor(max_workers=16) as pool:
            for (a, b), tile in pool.map(one, sorted(need)):
                if tile is not None:
                    oy, ox = (b - self.ty0) * 256, (a - self.tx0) * 256
                    self.img[oy:oy + 256, ox:ox + 256] = np.asarray(tile)

    def unwrap(self, lon):
        return self.lon_ref + (np.asarray(lon) - self.lon_ref + 180.0) % 360.0 - 180.0

    def sample(self, lat, lon):
        px, py = merc_px(lat, self.unwrap(lon), self.z)
        coords = [py - self.ty0 * 256 - 0.5, px - self.tx0 * 256 - 0.5]
        out = np.empty(lat.shape + (3,), dtype=np.float32)
        for c in range(3):
            out[..., c] = map_coordinates(self.img[..., c], coords, order=1, mode="nearest")
        return out / 255.0


# =====================================================================
# Projection (per frame)
# =====================================================================

def frame_proj(lat, lon):
    """North-up orthographic view centered on the camera -- the globe
    turning under it. At ~1,700 x 3,000 km the scale varies only a few
    percent across the frame, unlike web mercator at 60-75 N."""
    return Proj(proj="ortho", lat_0=float(lat), lon_0=float(lon), R=EARTH_R)


def pixel_grid(res, coarsen=1):
    w, h = FRAME_W // coarsen, FRAME_H // coarsen
    r = res * coarsen
    xs = (np.arange(w) - w / 2 + 0.5) * r
    ys = (h / 2 - np.arange(h) - 0.5) * r
    return np.meshgrid(xs, ys)


# =====================================================================
# Logo (same badge as ../low-tracking-radar-loop/)
# =====================================================================

LOGO_BG = np.array([224, 234, 223], dtype=np.float32)
LOGO_CREAM = np.array([255, 246, 231], dtype=np.float32)


def logo_badge(path, size=512, ring="#ffffff", ring_frac=0.035):
    """The logo on an anti-aliased round cream badge with a white ring.
    Copied from ../low-tracking-radar-loop/build_loop.py (see there)."""
    src = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    h, w = src.shape[:2]
    d = np.abs(src - LOGO_BG).sum(-1)
    k = np.clip((d - 14) / 24, 0, 1)[..., None]
    rgb = src * k + LOGO_CREAM * (1 - k)
    b = 12
    rgb[:b], rgb[-b:], rgb[:, :b], rgb[:, -b:] = LOGO_CREAM, LOGO_CREAM, LOGO_CREAM, LOGO_CREAM
    cx, cy, r = 0.492 * w, 0.502 * h, 0.585 * w
    ss = 4
    D = int(2 * r) + 2
    canvas = np.empty((D, D, 3), dtype=np.float32)
    canvas[:] = LOGO_CREAM
    ox, oy = int(round(r - cx)), int(round(r - cy))
    canvas[oy:oy + h, ox:ox + w] = rgb
    img = Image.fromarray(canvas.astype(np.uint8)).resize((size, size), Image.LANCZOS)
    big = size * ss
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    ring_mask = Image.new("L", (big, big), 0)
    rw = int(big * ring_frac)
    dr = ImageDraw.Draw(ring_mask)
    dr.ellipse((0, 0, big - 1, big - 1), fill=255)
    dr.ellipse((rw, rw, big - 1 - rw, big - 1 - rw), fill=0)
    mask = mask.resize((size, size), Image.LANCZOS)
    ring_mask = ring_mask.resize((size, size), Image.LANCZOS)
    img = Image.composite(Image.new("RGB", (size, size), ring), img, ring_mask)
    img.putalpha(mask)
    return img


# =====================================================================
# Vector layers
# =====================================================================

def load_lines(lat_range, lon_ref, lon_half):
    """Coastlines (country polygon outlines) and state/province lines
    inside the region the camera visits, as lists of (lat, lon) arrays."""
    def inside(lat, lon):
        dl = (lon - lon_ref + 180) % 360 - 180
        return (lat >= lat_range[0]) & (lat <= lat_range[1]) & (np.abs(dl) <= lon_half)

    def rings(geom):
        if geom["type"] == "Polygon":
            return geom["coordinates"]
        if geom["type"] == "MultiPolygon":
            return [r for poly in geom["coordinates"] for r in poly]
        if geom["type"] == "LineString":
            return [geom["coordinates"]]
        if geom["type"] == "MultiLineString":
            return geom["coordinates"]
        return []

    out = {}
    for key, files in (("coast", ["world_countries_50m.json"]),
                       ("admin1", ["na_admin1_lines_50m.json"])):
        segs = []
        for name in files:
            with open(os.path.join(MAPS_DIR, name)) as fh:
                gj = json.load(fh)
            for feat in gj["features"]:
                for ring in rings(feat["geometry"]):
                    c = np.asarray(ring, dtype=float)
                    ok = inside(c[:, 1], c[:, 0])
                    if ok.sum() < 2:
                        continue
                    # split into runs that are inside the region
                    idx = np.where(ok)[0]
                    for run in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
                        if len(run) >= 2:
                            segs.append(c[run][:, ::-1])
        out[key] = segs
    return out


# =====================================================================
# Rendering
# =====================================================================

G = {}  # per-process render state (set in main, inherited by fork)


def project_lines(proj, segs, res, margin=40):
    """(lat, lon) arrays -> figure-pixel polylines, split wherever a
    point leaves the frame (+margin) or is on the far side of the globe."""
    out = []
    for s in segs:
        x, y = proj(s[:, 1], s[:, 0])
        px = x / res + FRAME_W / 2
        py = y / res + FRAME_H / 2
        ok = np.isfinite(px) & (px > -margin) & (px < FRAME_W + margin) & (py > -margin) & (py < FRAME_H + margin)
        if ok.sum() < 2:
            continue
        idx = np.where(ok)[0]
        for run in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
            if len(run) >= 2:
                out.append(np.column_stack([px[run], py[run]]))
    return out


def setup_figure(args):
    """Build the figure, static artists, and label artists once per
    process; frames only move things and swap the image."""
    fig = plt.figure(figsize=(FRAME_W / DPI, FRAME_H / DPI), dpi=DPI)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.set_xlim(0, FRAME_W)
    ax.set_ylim(0, FRAME_H)
    img = ax.imshow(np.zeros((FRAME_H, FRAME_W, 3)), extent=[0, FRAME_W, 0, FRAME_H],
                    interpolation="nearest", zorder=1)

    admin = LineCollection([], colors=[(1, 1, 1, 0.32)], linewidths=0.6, zorder=2)
    coast = LineCollection([], colors=[(1, 1, 1, 0.62)], linewidths=0.75, zorder=2.1)
    ax.add_collection(admin)
    ax.add_collection(coast)

    # Trail: where the air has been, brightening toward the present.
    trail_halo = LineCollection([], linewidths=5.0, colors=[(0, 0, 0, 0.30)], zorder=2.9,
                                capstyle="round", joinstyle="round")
    trail = LineCollection([], linewidths=2.2, zorder=3, capstyle="butt", joinstyle="round")
    ax.add_collection(trail_halo)
    ax.add_collection(trail)

    region_artists = []
    for name, la, lo in REGIONS:
        t = ax.text(0, 0, " ".join(name), ha="center", va="center", fontproperties=f_semi,
                    fontsize=9.5, color=(1, 1, 1, 0.78), zorder=4, clip_on=True,
                    path_effects=[pe.withStroke(linewidth=1.6, foreground=(0, 0, 0, 0.6))])
        region_artists.append((t, la, lo, 0.0))

    name_stroke = [pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))]
    place_artists = []
    for name, la, lo, nudge in PLACES:
        t = ax.text(0, 0, f" {name} ", ha="center", va="center", fontproperties=f_semi,
                    fontsize=PLACE_FONTSIZE, color="white", zorder=5, clip_on=True,
                    bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25", facecolor="black",
                              alpha=0.50, edgecolor="none"),
                    path_effects=name_stroke)
        place_artists.append((t, la, lo, nudge * DPI / 72))

    # Header -- same layout as ../low-tracking-radar-loop/.
    scrim_ax = fig.add_axes([0, 0.60, 1, 0.40], zorder=10)
    grad = np.clip(np.linspace(-0.1, 1.4, 256), 0, 1)[:, None] ** 1.2
    scrim = np.zeros((256, 1, 4))
    scrim[..., 3] = 0.74 * grad
    scrim_ax.imshow(scrim, aspect="auto", extent=[0, 1, 0, 1], origin="lower")
    scrim_ax.set_axis_off()

    left, top = 0.055, 1 - SAFE_TOP
    lines = args.title.upper().split("|")
    title = fig.text(left, top, "\n".join(lines), fontproperties=f_bold, fontsize=19,
                     color="white", va="top", zorder=11, linespacing=1.05)
    fig.canvas.draw()
    title_h = 1 - SAFE_TOP - title.get_window_extent().y0 / FRAME_H + 0.008
    t_text = fig.text(left, top - title_h, "", fontproperties=f_semi, fontsize=13,
                      color="white", va="top", zorder=11)
    tag = fig.text(left, top - title_h - 0.0045, "", fontproperties=f_bold, fontsize=7.5,
                   color="#101418", va="top", zorder=11,
                   bbox=dict(boxstyle="round,pad=0.35,rounding_size=0.6", facecolor="white",
                             edgecolor="none"))
    subtitle = fig.text(left, top - title_h - 0.027,
                        f"WM-6 {'ensemble mean' if args.product == 'mean' else 'deterministic'}"
                        f" · {LEVEL_HPA} mb temps below {SHADE_BELOW_C:.0f}°C",
                        fontproperties=f_reg, fontsize=9.5, color="#d9dde2", va="top", zorder=11)

    cb_top = top - title_h - 0.054
    cb_ax = fig.add_axes([left, cb_top, 0.52, 0.008], zorder=11)
    cs = np.linspace(LEGEND_MIN_C, SHADE_BELOW_C, 256)
    cb_rgba = TEMP_CMAP(TEMP_NORM(cs[None, :] + 273.15))
    cb_ax.imshow(cb_rgba, aspect="auto", extent=[LEGEND_MIN_C, SHADE_BELOW_C, 0, 1])
    cb_ax.set_yticks([])
    for sp in cb_ax.spines.values():
        sp.set_visible(False)
    cb_ax.set_xticks(np.arange(LEGEND_MIN_C, SHADE_BELOW_C + 0.1, 5))
    cb_ax.set_xticklabels([f"{c:.0f}" for c in cb_ax.get_xticks()])
    cb_ax.tick_params(axis="x", length=0, pad=2, colors="white")
    for lab in cb_ax.get_xticklabels():
        lab.set_fontproperties(f_reg)
        lab.set_fontsize(7.5)
    unit = fig.text(left + 0.535, cb_top + 0.004, "°C", fontproperties=f_med, fontsize=8,
                    color="white", va="center", zorder=11)
    credit = fig.text(left, cb_top - 0.027,
                      "Ingalls Weather · WindBorne WM-6 · Imagery: Esri, Maxar, Earthstar Geographics",
                      fontproperties=f_reg, fontsize=6, color="#c4c9cf", va="top", zorder=11)
    header = [title, t_text, tag, subtitle, cb_ax, unit, credit]

    if os.path.exists(LOGO_PATH):
        lw = LOGO_WIDTH
        lh = lw * FRAME_W / FRAME_H
        lax = fig.add_axes([1 - left - lw, top - 0.010 - lh, lw, lh], zorder=11)
        lax.imshow(logo_badge(LOGO_PATH, size=int(round(lw * FRAME_W * 2))), interpolation="antialiased")
        lax.set_axis_off()
        header.append(lax)

    # Measure: header boxes, the tag's slot after the widest time string,
    # and each label's box relative to its anchor.
    t_text.set_text("Wed Dec 30 · 23:00 PST")
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    tb = t_text.get_window_extent(r)
    tag_x = (tb.x1 + 14) / FRAME_W
    tag.set_x(tag_x)
    tag.set_text("FORECAST")
    fig.canvas.draw()
    header_boxes = [a.get_tightbbox(r) for a in header]
    label_boxes = []
    for t, _, _, _ in region_artists + place_artists:
        t.set_position((FRAME_W / 2, FRAME_H / 2))
    fig.canvas.draw()
    for t, _, _, _ in region_artists + place_artists:
        b = t.get_bbox_patch().get_window_extent(r) if t.get_bbox_patch() else t.get_window_extent(r)
        label_boxes.append((b.x0 - FRAME_W / 2, b.y0 - FRAME_H / 2, b.x1 - FRAME_W / 2, b.y1 - FRAME_H / 2))

    cw, ch = FRAME_W // FIELD_COARSEN, FRAME_H // FIELD_COARSEN
    edge_xy = np.meshgrid((np.arange(cw) + 0.5) * FIELD_COARSEN,
                          FRAME_H - (np.arange(ch) + 0.5) * FIELD_COARSEN)
    return dict(fig=fig, ax=ax, img=img, edge_xy=edge_xy, edge=[None], admin=admin, coast=coast, trail=trail, trail_halo=trail_halo,
                labels=region_artists + place_artists, label_boxes=label_boxes,
                header_boxes=header_boxes, t_text=t_text, tag=tag)


def label_alpha(cx, cy, box, header_boxes):
    """Fade a label out where it would overlap the header (as the radar
    reel does), and as it leaves the frame."""
    ox0, oy0, ox1, oy1 = box
    lx0, ly0, lx1, ly1 = cx + ox0, cy + oy0, cx + ox1, cy + oy1
    gap = np.inf
    for b in header_boxes:
        gx = max(b.x0 - lx1, lx0 - b.x1, 0)
        gy = max(b.y0 - ly1, ly0 - b.y1, 0)
        gap = min(gap, np.hypot(gx, gy))
    a = np.clip((gap - LABEL_HEADER_GAP_PX) / 12, 0, 1)
    edge = min(lx0, ly0, FRAME_W - lx1, FRAME_H - ly1)
    return float(a * np.clip(edge / 10, 0, 1))


def _init_worker():
    G["fig"] = setup_figure(G["args"])


def render_frame(job):
    """job = (frame time) -> RGBA bytes."""
    t = job
    st = G["fig"]
    fields, track, base = G["fields"], G["track"], G["base"]
    res = G["res_of"](t)
    s = fields.step_of(t)
    clat, clon = track.at(s)
    proj = frame_proj(clat, clon)

    # Satellite at full resolution
    X, Y = (g * res for g in G["grid_full"])
    lon, lat = proj(X, Y, inverse=True)
    sat = base.sample(lat, lon) * SAT_BRIGHTNESS

    # Temperature on the coarse grid, upsampled
    Xc, Yc = (g * res for g in G["grid_coarse"])
    lonc, latc = proj(Xc, Yc, inverse=True)
    tk = fields.temperature(s, latc, lonc)
    rgba = TEMP_CMAP(TEMP_NORM(tk)).astype(np.float32)
    tc = tk - 273.15
    core = np.clip((SHADE_BELOW_C - tc) / (SHADE_BELOW_C - SHADE_ALPHA_CORE_C), 0, 1)
    rgba[..., 3] = ((SHADE_ALPHA_EDGE + (SHADE_ALPHA_CORE - SHADE_ALPHA_EDGE) * core)
                    * np.clip((SHADE_BELOW_C - tc) / SHADE_FADE_C, 0, 1))
    over = np.asarray(Image.fromarray((rgba * 255).astype(np.uint8), "RGBA")
                      .resize((FRAME_W, FRAME_H), Image.BILINEAR), dtype=np.float32) / 255
    a = over[..., 3:4]
    comp = sat * (1 - a) + over[..., :3] * a
    st["img"].set_data(np.clip(comp, 0, 1))  # row 0 = north = top (imshow's default origin)

    if st["edge"][0] is not None:
        st["edge"][0].remove()
    st["edge"][0] = st["ax"].contour(*st["edge_xy"], tc, levels=[SHADE_BELOW_C], colors=[EDGE_COLOR],
                                     linewidths=1.1, linestyles="solid", zorder=2.5)

    st["coast"].set_segments(project_lines(proj, G["lines"]["coast"], res))
    st["admin"].set_segments(project_lines(proj, G["lines"]["admin1"], res))

    # Trail from the loop's start to now
    ss = np.linspace(track.steps[0], min(s, G["arrive_s"]), 160)
    tl, tlo = track.at(ss)
    tx, ty = proj(tlo, tl)
    pts = np.column_stack([tx / res + FRAME_W / 2, ty / res + FRAME_H / 2])
    segs = np.stack([pts[:-1], pts[1:]], 1)
    age = np.linspace(0, 1, len(segs))
    st["trail"].set_segments(segs)
    st["trail_halo"].set_segments([pts])
    st["trail"].set_color([(1, 1, 1, 0.08 + 0.72 * a_ ** 1.5) for a_ in age])

    for (txt, la, lo, nudge), box in zip(st["labels"], st["label_boxes"]):
        x, y = proj(lo, la)
        if not np.isfinite(x):
            txt.set_visible(False)
            continue
        px, py = x / res + FRAME_W / 2, y / res + FRAME_H / 2 + nudge
        a_ = label_alpha(px, py, box, st["header_boxes"])
        txt.set_position((px, py))
        txt.set_visible(a_ > 0)
        if a_ > 0:
            txt.set_alpha(a_ * (0.78 if txt.get_bbox_patch() is None else 1))
            if txt.get_bbox_patch() is not None:
                txt.get_bbox_patch().set_alpha(0.5 * a_)

    lt = t.astimezone(LOCAL_TZ)
    st["t_text"].set_text(f"{lt:%a %b %-d} · {lt:%H:%M %Z}")
    forecast = t >= G["forecast_zero"]
    st["tag"].set_text("FORECAST" if forecast else "ANALYSIS")
    st["tag"].get_bbox_patch().set_facecolor("#ffd84d" if forecast else "#cfd6de")

    st["fig"].canvas.draw()
    return bytes(st["fig"].canvas.buffer_rgba())


# =====================================================================
# Main
# =====================================================================

def repeat_mp4(path, times):
    """Play the encoded loop `times` times back to back: ffmpeg's concat
    demuxer with stream copy, so no re-encode and no quality loss."""
    import imageio_ffmpeg
    lst = path + ".concat.txt"
    tmp = path[:-4] + ".tmp.mp4"
    with open(lst, "w") as fh:
        fh.write(f"file '{os.path.basename(path)}'\n" * times)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat",
                    "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", tmp],
                   check=True, cwd=os.path.dirname(path))
    os.replace(tmp, path)
    os.remove(lst)
    log(f"  looped x{times}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--title", default="Siberian Air|Coming for the PNW",
                    help="title; '|' breaks it onto a second line (default %(default)s)")
    ap.add_argument("--start", help="UTC start, e.g. 2026-12-13T00 (default: 5 days before the "
                    "run's forecast zero). Times before the run come from WM-6 analyses.")
    ap.add_argument("--arrive", help="UTC time the air reaches the target box, where the "
                    "trajectories are released and the loop ends (default: when the most of "
                    "the box is below -15 C)")
    ap.add_argument("--search-days", type=float, default=7,
                    help="the automatic --arrive looks this far into the forecast (default %(default)s)")
    ap.add_argument("--after-hours", type=float, default=12,
                    help="keep playing this long past --arrive, camera parked (default %(default)s)")
    ap.add_argument("--box", default=",".join(str(v) for v in TARGET_BOX),
                    help="target box lat0,lat1,lon0,lon1 (default %(default)s)")
    ap.add_argument("--product", choices=["mean", "det"], default="mean")
    ap.add_argument("--init", help="WM-6 initialization time (default: latest complete run)")
    ap.add_argument("--view-km", type=float, default=VIEW_KM,
                    help="frame width, km, at the start and the arrival (default %(default)s)")
    ap.add_argument("--ocean-view-km", type=float, default=OCEAN_VIEW_KM,
                    help="frame width, km, mid-trip over the ocean; set equal to --view-km "
                    "for a fixed zoom (default %(default)s)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--frames-per-step", type=int, default=6,
                    help="video frames per 3-hourly model step (default %(default)s: 4.8 model "
                    "days per 10 s at 30 fps)")
    ap.add_argument("--hold-start", type=float, default=1.0)
    ap.add_argument("--hold", type=float, default=2.5, help="seconds to hold the final frame")
    ap.add_argument("--loops", type=int, default=2,
                    help="play the whole loop (holds included) this many times in the MP4 "
                    "(default %(default)s)")
    ap.add_argument("--max-frames", type=int, help="debug: render only every Nth frame "
                    "so the total is about this many")
    ap.add_argument("--still", help="debug: render one PNG at this UTC time and stop")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    args = ap.parse_args()
    os.makedirs(CACHE_DIR, exist_ok=True)

    # ---- data ----
    if args.init:
        init = args.init
    else:
        api_key = os.environ.get("WB_API_KEY")
        if not api_key:
            sys.exit("WB_API_KEY not set -- get a token at https://app.windbornesystems.com/api_tokens.")
        run = wm6_fetch.wb_get("run_information", api_key)
        if run.get("in_progress"):
            sys.exit("Latest WM-6 run is still in progress -- try again shortly, or pass --init.")
        init = run["initialization_time"]
    start = None
    if args.start:
        start = parse_utc(args.start).replace(minute=0, second=0, microsecond=0)
        start -= timedelta(hours=start.hour % 3)
    lat, lon360, times, T, U, V, fz = load_fields(start, args.product, init)
    start = times[0]
    fields = Fields(lat, lon360, times, T, U, V)
    log(f"Fields: {times[0]:%Y-%m-%d %H}Z - {times[-1]:%Y-%m-%d %H}Z ({len(times)} steps), "
        f"forecast from {fz:%Y-%m-%d %H}Z")

    box = tuple(float(v) for v in args.box.split(","))
    if args.arrive:
        arrive = parse_utc(args.arrive)
    else:
        bl, bo = np.meshgrid(np.arange(box[0], box[1] + 1e-6, 0.5), np.arange(box[2], box[3] + 1e-6, 0.5),
                             indexing="ij")
        last = fields.step_of(min(times[-1], fz + timedelta(days=args.search_days)))
        frac = [(fields.temperature(k, bl.ravel(), bo.ravel()) - 273.15 < SHADE_BELOW_C).mean()
                if times[k] >= fz else 0 for k in range(int(last) + 1)]
        k = int(np.argmax(frac))
        arrive = times[k]
        log(f"Arrival (coldest coverage of the target box, {frac[k] * 100:.0f}% below "
            f"{SHADE_BELOW_C:.0f} C): {arrive:%Y-%m-%d %H}Z")
    arrive_s = fields.step_of(arrive)
    end = min(arrive + timedelta(hours=args.after_hours), times[-1])

    log("Back-trajectories ...")
    steps, tlat, tlon = back_trajectories(fields, arrive_s, box)
    for i in range(0, len(steps), 4):
        ml, mo = from_xyz(np.median(to_xyz(tlat[i], tlon[i]), axis=0))
        log(f"  {times[int(round(steps[i]))]:%m-%d %H}Z  median {ml:5.1f}N {mo:7.1f}E  "
            f"T700 {np.median(fields.temperature(steps[i], tlat[i], tlon[i])) - 273.15:6.1f} C")
    hold_steps = int(np.ceil(args.after_hours / wm6_fetch.STEP_HOURS)) + 2
    track = Track(steps, tlat, tlon, TRACK_SMOOTH_H / wm6_fetch.STEP_HOURS, hold_after=hold_steps)

    # ---- frame timeline ----
    n_steps = (end - start) / STEP
    n_frames = int(round(n_steps * args.frames_per_step)) + 1
    frame_times = [start + (end - start) * (i / (n_frames - 1)) for i in range(n_frames)]
    if args.max_frames and n_frames > args.max_frames:
        frame_times = frame_times[::int(np.ceil(n_frames / args.max_frames))]
    if args.still:
        frame_times = [parse_utc(args.still)]

    # ---- basemap: every tile any frame touches ----
    def res_of(t):
        """m per output pixel at frame time t -- see OCEAN_VIEW_KM."""
        f = (t - start) / (arrive - start) if arrive > start else 1.0
        (a0, a1), (b0, b1) = OCEAN_ZOOM_RAMP
        up = np.clip((f - a0) / (a1 - a0), 0, 1)
        down = np.clip((f - b0) / (b1 - b0), 0, 1)
        bump = (0.5 - 0.5 * np.cos(np.pi * up)) * (0.5 + 0.5 * np.cos(np.pi * down))
        return (args.view_km + (args.ocean_view_km - args.view_km) * bump) * 1000 / FRAME_W

    res = min(res_of(t) for t in frame_times)  # finest, for the tile zoom
    fx, fy = pixel_grid(1.0, coarsen=60)
    fp_lat, fp_lon = [], []
    for t in frame_times[::max(1, len(frame_times) // 120)] + [frame_times[-1]]:
        la, lo = track.at(fields.step_of(t))
        lo_, la_ = frame_proj(la, lo)(fx * res_of(t), fy * res_of(t), inverse=True)
        fp_lat.append(la_.ravel())
        fp_lon.append(lo_.ravel())
    fp_lat, fp_lon = np.concatenate(fp_lat), np.concatenate(fp_lon)
    lon_ref = float(from_xyz(np.mean(to_xyz(fp_lat, fp_lon), 0))[1])
    # Coarsest zoom whose pixels are at most ~0.8 of an output pixel at
    # the path's mid latitude.
    mid_lat = float(np.median(fp_lat))
    z = next(z for z in range(3, 12)
             if 2 * np.pi * EARTH_R * np.cos(np.radians(mid_lat)) / (256 * 2 ** z) <= 0.8 * res)
    base = Basemap(fp_lat, fp_lon, z, lon_ref)
    lon_half = float(np.max(np.abs((fp_lon - lon_ref + 180) % 360 - 180))) + 5
    lines = load_lines((fp_lat.min() - 5, fp_lat.max() + 5), lon_ref, lon_half)

    G.update(args=args, fields=fields, track=track, base=base, res_of=res_of, lines=lines,
             grid_full=pixel_grid(1.0), grid_coarse=pixel_grid(1.0, FIELD_COARSEN),
             forecast_zero=fz, arrive_s=arrive_s)

    stamp = f"{arrive:%Y%m%d_%H}"
    if args.still:
        _init_worker()
        buf = render_frame(frame_times[0])
        out = os.path.join(OUTPUT_DIR, f"still_{frame_times[0]:%Y%m%d_%H%M}.png")
        Image.frombuffer("RGBA", (FRAME_W, FRAME_H), buf).convert("RGB").save(out)
        log(f"saved {out}")
        return

    out_mp4 = os.path.join(OUTPUT_DIR, f"cold_airmass_{LEVEL_HPA}mb_{stamp}z.mp4")
    out_png = out_mp4[:-4] + "_cover.png"
    import imageio_ffmpeg
    proc = subprocess.Popen(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
         "-pix_fmt", "rgba", "-s", f"{FRAME_W}x{FRAME_H}", "-r", str(args.fps), "-i", "-",
         "-c:v", "libx264", "-preset", "slow", "-crf", "21", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", out_mp4],
        stdin=subprocess.PIPE)
    hold0 = int(round(args.hold_start * args.fps))
    hold1 = int(round(args.hold * args.fps))
    arrive_i = int(np.argmin([abs((t - arrive).total_seconds()) for t in frame_times]))
    total = len(frame_times) + hold0 + hold1
    log(f"Rendering {len(frame_times)} frames + holds = {total} ({total / args.fps:.1f} s) "
        f"on {args.workers} workers ...")
    with Pool(args.workers, initializer=_init_worker) as pool:
        for i, buf in enumerate(pool.imap(render_frame, frame_times, chunksize=2)):
            for _ in range(1 + (hold0 if i == 0 else 0) + (hold1 if i == len(frame_times) - 1 else 0)):
                proc.stdin.write(buf)
            if i == arrive_i:
                Image.frombuffer("RGBA", (FRAME_W, FRAME_H), buf).convert("RGB").save(out_png)
            if i % 30 == 0:
                log(f"  frame {i}/{len(frame_times)}  {frame_times[i]:%m-%d %H:%M}Z")
    proc.stdin.close()
    proc.wait()
    if args.loops > 1:
        repeat_mp4(out_mp4, args.loops)
    log(f"saved {out_mp4}")
    log(f"saved {out_png}")


if __name__ == "__main__":
    main()
