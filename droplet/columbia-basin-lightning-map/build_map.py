import argparse
import hashlib
import json
import math
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.transforms as mtransforms
from matplotlib.lines import Line2D
import cartopy.crs as ccrs
from shapely.geometry import shape, LineString, Point
from shapely.ops import unary_union
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

# ---------- fonts ----------
FONT_DIR = "/usr/share/fonts/truetype/google-fonts/"
f_bold = fm.FontProperties(fname=FONT_DIR + "Poppins-Bold.ttf")
f_reg = fm.FontProperties(fname=FONT_DIR + "Poppins-Regular.ttf")
f_med = fm.FontProperties(fname=FONT_DIR + "Poppins-Medium.ttf")

# ---------- recency bands ----------
# (max_age_hours, label, color) -- newest first. Colors follow the common
# lightning-tracker convention: hot/bright for very recent, fading to pale
# for older strikes, drawn oldest-first so recent strikes sit on top.
AGE_BANDS = [
    (1, "Last hour", "#8B2FC9"),
    (6, "1-6 hours ago", "#FF1E56"),
    (24, "6-24 hours ago", "#FF8C00"),
]


def band_for_age(age_hours):
    for max_age, label, color in AGE_BANDS:
        if age_hours <= max_age:
            return label, color
    return AGE_BANDS[-1][1], AGE_BANDS[-1][2]


# Absolute, derived from this file's own location -- not the process's
# cwd at invocation time. A relative path here breaks under cron (which
# starts with cwd set to the crontab user's home directory, not this
# project's directory) even though it works fine for a manual run after
# `cd`-ing into the project directory -- see columbia-basin-alerts-map/
# build_map.py, where this was first found and fixed, for the full
# writeup.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MAPS_DIR = os.path.join(SCRIPT_DIR, "..", "..", "maps")

# Rendering land/countries/states/counties/roads is the overwhelming cost
# of a render (~45-60s of a ~50-65s total, measured directly -- tens of
# thousands of road line segments alone) even though none of it depends on
# the lightning data and is identical from one run to the next. Cached
# per region as a flat raster + its native-projection extent, so a normal
# run just imshow()s that raster (a cheap pixel blit) instead of re-adding
# thousands of vector geometries. Not committed to git (regenerable build
# output, like the rendered PNGs); see _basemap_cache_key() for the
# self-healing invalidation story.
BASEMAP_CACHE_DIR = os.path.join(SCRIPT_DIR, "basemap_cache")
STATIC_MAP_FILES = ["land_slim.json", "countries_slim.json", "admin1_boundary_lines.json",
                     "states_lakes_slim.json", "counties_wa_or_id.geojson"]

# Degrees shown across each map -- same for every "true zoom" region, so
# adding one means picking a center point, not guessing a matching zoom
# level by eye. A region can override lon_span/lat_span/satellite_height
# for a fundamentally different (e.g. much wider) zoom -- see "pnw" below.
LON_SPAN, LAT_SPAN = 5.5, 3.6
SATELLITE_HEIGHT = 4_000_000


def region_extent(center_lon, center_lat, lon_span=LON_SPAN, lat_span=LAT_SPAN):
    return [
        round(center_lon - lon_span / 2, 2), round(center_lon + lon_span / 2, 2),
        round(center_lat - lat_span / 2, 2), round(center_lat + lat_span / 2, 2),
    ]


def _nice_gridline_step(span):
    """Smallest of a few round degree steps that keeps at most ~8 lines
    across the given span -- a plain stand-in for cartopy's automatic
    gridline locator, needed because the actual gridline segments are
    drawn by hand (see the show_gridlines note in _draw_static_layers)."""
    for step in (1, 2, 5, 10, 15, 20):
        if span / step <= 8:
            return step
    return 30


# Longest legitimate segment length seen in admin1_boundary_lines.json's
# TIGER-derived state lines is ~1.6 degrees; countries_slim.json's country
# borders have several segments over-simplified down to a single straight
# run several degrees long (worst case: the entire WA-to-Minnesota stretch
# of the 49th parallel collapsed to one 27.6-degree segment) that cuts
# across the more detailed admin1 line underneath once a region's extent
# is wide enough to see it -- see columbia-basin-alerts-map/build_map.py,
# where this was first found and fixed, for the full writeup.
MAX_BORDER_SEGMENT_DEG = 3.0

# Natural Earth's admin1_boundary_lines.json includes each coastal state's
# offshore 3-nautical-mile maritime boundary as an ordinary admin-1 line --
# same fix as columbia-basin-alerts-map/build_map.py.
OFFSHORE_LINE_DISTANCE_DEG = 0.02


def drop_long_segments(geom, max_len):
    """Split polygon/line boundary rings on any segment longer than
    max_len, dropping it. Safe for any outline-only (facecolor="none")
    layer since there's no fill to preserve, only the traced border."""
    if geom.geom_type == "MultiPolygon":
        rings = []
        for poly in geom.geoms:
            rings.append(poly.exterior)
            rings.extend(poly.interiors)
    elif geom.geom_type == "Polygon":
        rings = [geom.exterior] + list(geom.interiors)
    elif geom.geom_type == "MultiLineString":
        rings = list(geom.geoms)
    elif geom.geom_type == "LineString":
        rings = [geom]
    else:
        return []
    kept = []
    for ring in rings:
        run = []
        for x, y in ring.coords:
            if run:
                px, py = run[-1]
                if math.hypot(x - px, y - py) > max_len:
                    if len(run) >= 2:
                        kept.append(LineString(run))
                    run = []
            run.append((x, y))
        if len(run) >= 2:
            kept.append(LineString(run))
    return kept


def trim_offshore_segments(geom, land_union, threshold):
    """Cut interior offshore-excursion vertices out of an admin-1 boundary
    line instead of an all-or-nothing whole-feature filter -- see
    columbia-basin-alerts-map/build_map.py for the full writeup (Oregon's
    3nm jog is its own feature and drops cleanly; Washington's is fused
    into the same line as its real land borders and needs this)."""
    lines = geom.geoms if geom.geom_type == "MultiLineString" else [geom]
    kept = []
    for line in lines:
        run = []
        for x, y in line.coords:
            if Point(x, y).distance(land_union) <= threshold:
                run.append((x, y))
            else:
                if len(run) >= 2:
                    kept.append(LineString(run))
                run = []
        if len(run) >= 2:
            kept.append(LineString(run))
    return kept


REGIONS = {
    "columbia_basin": dict(
        center_lon=-119.75, center_lat=46.2,
        roads_files=["washington_roads.geojson", "oregon_roads.geojson", "idaho_roads_north.geojson"],
        output="columbia_basin_lightning.png",
        cities=[
            ("Spokane", -117.4260, 47.6588, "left"),
            ("Seattle", -122.3321, 47.6062, "right"),
            ("Wenatchee", -120.3103, 47.4235, "right"),
            ("Tacoma", -122.4443, 47.2529, "right"),
            ("Moses Lake", -119.2781, 47.1301, "left"),
            ("Ritzville", -118.3766, 47.1289, "right"),
            ("Ellensburg", -120.5478, 46.9965, "left"),
            ("Othello", -119.1717, 46.8273, "left"),
            ("Pullman", -117.1817, 46.7298, "left"),
            ("Yakima", -120.5059, 46.6021, "right"),
            ("Packwood", -121.6733, 46.6088, "right"),
            ("Dayton", -117.9762, 46.3212, "right"),
            ("Prosser", -119.7686, 46.2532, "left"),
            ("Kennewick", -119.1372, 46.2112, "right"),
            ("Walla Walla", -118.3430, 46.0646, "right"),
            ("Goldendale", -120.8215, 45.8210, "left"),
            ("Boardman", -119.7006, 45.8393, "left"),
            ("Hermiston", -119.2895, 45.8404, "right"),
            ("Pendleton", -118.7879, 45.6721, "left"),
            ("The Dalles", -121.1787, 45.5946, "left"),
            ("La Grande", -118.0877, 45.3246, "right"),
            ("Condon", -120.1837, 45.2373, "right"),
        ],
    ),
    "portland": dict(
        # Same coordinates tri-cities-7day-forecast/deploy/build_and_publish.py
        # and columbia-basin-alerts-map use for Portland.
        center_lon=-122.60917, center_lat=45.59578,
        roads_files=["washington_roads.geojson", "oregon_roads.geojson"],
        output="portland_lightning.png",
        cities=[
            ("Portland", -122.6765, 45.5152, "right"),
            ("Vancouver", -122.6615, 45.6387, "right"),
            ("Hillsboro", -122.9898, 45.5229, "left"),
            ("Salem", -123.0351, 44.9429, "left"),
            ("Eugene", -123.0868, 44.0521, "left"),
            ("Corvallis", -123.2620, 44.5646, "left"),
            ("Astoria", -123.8313, 46.1879, "left"),
            ("Newport", -124.0535, 44.6365, "left"),
            ("Lincoln City", -124.0179, 44.9582, "left"),
            ("Tillamook", -123.8429, 45.4554, "left"),
            ("Aberdeen", -123.8157, 46.9754, "left"),
            ("Longview", -122.9382, 46.1382, "right"),
            ("Olympia", -122.9007, 47.0379, "left"),
            ("Tacoma", -122.4443, 47.2529, "right"),
            ("Centralia", -122.9543, 46.7162, "left"),
            ("The Dalles", -121.1787, 45.5946, "right"),
            ("Hood River", -121.5215, 45.7054, "right"),
            ("Government Camp", -121.7550, 45.3021, "right"),
            ("Packwood", -121.6733, 46.6088, "right"),
            ("Bend", -121.3153, 44.0582, "right"),
            ("Redmond", -121.1739, 44.2726, "right"),
        ],
    ),
    # lon_span/lat_span/satellite_height are overridden here since this
    # region is a fundamentally different (much wider) zoom than Columbia
    # Basin/Portland/BC Interior's shared true-zoom-level setup, not a
    # variant of it -- same extent as columbia-basin-alerts-map's
    # "pnw_wide" region so a domain looks the same across products.
    # british_columbia_roads.geojson is included even though this domain
    # only just crosses the border, for the sliver of BC that is in frame.
    "pnw": dict(
        center_lon=-119.3, center_lat=44.9,
        lon_span=13.0, lat_span=8.8, satellite_height=22_000_000,
        legend_loc="upper right",
        roads_files=["washington_roads.geojson", "oregon_roads.geojson", "idaho_roads.geojson",
                     "nevada_roads_north.geojson", "montana_roads_west.geojson",
                     "california_roads_north.geojson", "utah_roads_northwest.geojson",
                     "british_columbia_roads.geojson"],
        output="pnw_lightning.png",
        cities=[
            ("Seattle", -122.3321, 47.6062, "left"),
            ("Bellingham", -122.4443, 48.7519, "left"),
            ("Spokane", -117.4260, 47.6588, "left"),
            ("Wenatchee", -120.3103, 47.4235, "right"),
            ("Yakima", -120.5059, 46.6021, "left"),
            ("Tri-Cities", -119.1372, 46.2112, "right"),
            ("Portland", -122.6765, 45.5152, "right"),
            ("Astoria", -123.8313, 46.1879, "left"),
            ("Eugene", -123.0868, 44.0521, "left"),
            ("Medford", -122.8756, 42.3265, "left"),
            ("Weed", -122.3861, 41.4227, "left"),
            ("Bend", -121.3153, 44.0582, "right"),
            ("Klamath Falls", -121.7817, 42.2249, "right"),
            ("John Day", -118.9490, 44.4165, "right"),
            ("Burns", -119.0541, 43.5865, "right"),
            ("Boise", -116.2023, 43.6150, "right"),
            ("Twin Falls", -114.4609, 42.5629, "right"),
            ("Lewiston", -117.0177, 46.4165, "right"),
            ("Missoula", -113.9940, 46.8721, "right"),
            ("Salmon", -113.9032, 45.1758, "right"),
        ],
    ),
    # Wider than the true-zoom span (not as wide as "pnw") -- covers the
    # Southern Interior (Kamloops/Kelowna/Vernon/Penticton), Prince
    # George, the southwest corridor (Hope, Whistler), and the Yellowhead
    # Pass area just across the Alberta border (Jasper, Banff, Nordegg).
    # lat_span=5.2 and satellite_height=9_000_000 are chosen independently
    # (5.2 for Prince George's latitude, 9_000_000 so that span doesn't
    # clip at the frame edges) and are NOT to be changed just because a
    # storm extends past the frame -- that's expected for any bounded
    # regional map, not a bug. lon_span=8.87 is NOT an independent choice
    # picked by eye, though -- it's lat_span converted to real ground km
    # (5.2 * 111.32) times Columbia Basin's true-zoom width:height ratio
    # in km ((5.5 * cos(46.2deg)) / 3.6), converted back to degrees at
    # this region's own latitude (dividing by 111.32 * cos(51.71deg)).
    # Picking lon_span by eye in raw degrees (as earlier revisions of this
    # region did) produces a box whose real-world aspect ratio doesn't
    # match the other true-zoom regions, since a degree of longitude
    # covers less ground the farther north you go -- that mismatch, not
    # the zoom level or the fetch, was the actual source of the
    # "hard cutoff" complaints. `timezone` (America/Vancouver, not
    # America/Los_Angeles) is used for this region's day/time labels --
    # numerically identical to Pacific Time for any date since 2007
    # (Canada's DST rules matched the US that year), so this is a
    # correctness/clarity fix, not a behavior change today.
    "bc_interior": dict(
        center_lon=-119.68, center_lat=51.71,
        lon_span=8.87, lat_span=5.2, satellite_height=9_000_000,
        timezone="America/Vancouver",
        roads_files=["british_columbia_roads.geojson", "alberta_roads_west.geojson"],
        output="bc_interior_lightning.png",
        cities=[
            ("Prince George", -122.7497, 53.9171, "left"),
            ("Quesnel", -122.4930, 53.0027, "left"),
            ("Wells", -121.5670, 53.1073, "right"),
            ("Williams Lake", -122.1417, 52.1417, "left"),
            ("100 Mile House", -121.2980, 51.6410, "left"),
            ("Cache Creek", -121.3200, 50.8085, "left"),
            ("Kamloops", -120.3273, 50.6745, "below"),
            ("Kelowna", -119.4960, 49.8880, "right"),
            ("Vernon", -119.2720, 50.2670, "right"),
            ("Penticton", -119.5937, 49.4991, "right"),
            ("Merritt", -120.7862, 50.1163, "left"),
            ("Salmon Arm", -119.2838, 50.7001, "right"),
            ("Revelstoke", -118.1957, 50.9981, "right"),
            ("Blue River", -119.2907, 52.1319, "right"),
            ("Jasper", -118.0708, 52.8734, "left"),
            ("Hope", -121.4416, 49.3821, "right"),
            ("Whistler", -122.9574, 50.1163, "right"),
            ("Banff", -115.5708, 51.1784, "left"),
            ("Nordegg", -116.0500, 52.4667, "right"),
        ],
    ),
    # Same wide-zoom style as "pnw" above (identical lon_span/lat_span/
    # satellite_height), just recentered west over open water -- "pnw"'s
    # own frame is centered well inland and only shows a coastal sliver,
    # so this is a dedicated view of offshore convection along the
    # WA/OR/N. CA coast and the water west of Vancouver Island.
    "offshore_pnw": dict(
        center_lon=-128.0, center_lat=45.5,
        lon_span=13.0, lat_span=8.8, satellite_height=22_000_000,
        show_gridlines=True,
        roads_files=["washington_roads.geojson", "oregon_roads.geojson",
                     "california_roads_north.geojson", "british_columbia_roads.geojson"],
        output="offshore_pnw_lightning.png",
        cities=[
            ("Neah Bay", -124.6155, 48.3667, "left"),
            ("Aberdeen", -123.8157, 46.9754, "left"),
            ("Astoria", -123.8313, 46.1879, "left"),
            ("Tillamook", -123.8429, 45.4554, "left"),
            ("Newport", -124.0535, 44.6365, "left"),
            ("Coos Bay", -124.2100, 43.3665, "left"),
            ("Crescent City", -124.2026, 41.7558, "left"),
            ("Seattle", -122.3321, 47.6062, "left"),
            ("Portland", -122.6765, 45.5152, "right"),
            ("Victoria", -123.3656, 48.4284, "right"),
            ("Vancouver", -123.1207, 49.2827, "left"),
            ("Tofino", -125.9066, 49.1530, "left"),
        ],
    ),
    # Covers the entire province, coast to Alberta border and the US
    # border up past the Yukon boundary -- wider than "bc_interior" in
    # both dimensions, so it needs its own center and its own
    # satellite_height. lon_span is derived the same way bc_interior's is
    # (see that region's comment above): lat_span converted to ground km,
    # times the true-zoom width:height ratio in km, converted back to
    # degrees at this region's own (much higher) latitude. Skipping that
    # conversion here of all places would produce the most visibly
    # squashed frame of any region, since a degree of longitude this far
    # north covers barely more than half what it does at Columbia Basin's
    # latitude.
    "full_bc": dict(
        # center_lon shifted 1deg east of the true geographic center so
        # Calgary/Edmonton clear the east edge without widening lon_span
        # (which would blow past the other regions' matched render width
        # again -- see the Notes entry on that below).
        center_lon=-124.5, center_lat=54.25,
        lon_span=23.2, lat_span=14.5, satellite_height=41_000_000,
        timezone="America/Vancouver",
        # No county overlay (a WA/OR/ID-only layer -- see show_counties in
        # _draw_static_layers): this region's only US territory is a
        # sliver of WA/ID/MT along the edge of an otherwise Canada-focused
        # map, where county lines are just clutter.
        show_counties=False,
        # NE 10m roads_north_america, not the usual OSM/Geofabrik extracts
        # the other roads_files use: Geofabrik's own download server
        # refused every connection attempt from here (not a size/timeout
        # issue -- every attempt was refused within ~7s), and at this
        # zoomed-way-out scale a coarser highway-only dataset is a better
        # match anyway. Filtered to type in (Freeway, Tollway, Primary) --
        # NE's own top two road tiers, plus Tollway (its own separate
        # category for divided/limited-access toll roads -- without it,
        # the Coquihalla and a WA-16/Tacoma Narrows Bridge segment were
        # both missing despite being freeway-grade) -- and remapped to
        # highway=motorway (Freeway/Tollway) or trunk (Primary) so the
        # existing MOTORWAY/TRUNK/PRIMARY classification below just
        # works; nothing in this file is tagged "primary", so this region
        # renders freeways (toll or not) and major highways only, no
        # lower-tier roads, by construction rather than a separate
        # filter. Covers BC/Alberta/Yukon/Alaska/Northwest Territories
        # plus the WA/ID/MT slivers this frame's edges reach into -- see
        # maps/bc_yukon_ab_ak_major_roads.geojson's own generation notes.
        roads_source="Natural Earth",
        roads_files=["bc_yukon_ab_ak_major_roads.geojson"],
        output="full_bc_lightning.png",
        cities=[
            ("Prince Rupert", -130.3208, 54.3150, "left"),
            ("Terrace", -128.6032, 54.5182, "right"),
            ("Fort St. John", -120.8467, 56.2499, "right"),
            ("Fort Nelson", -122.6972, 58.8050, "right"),
            ("Prince George", -122.7497, 53.9171, "right"),
            ("Williams Lake", -122.1417, 52.1417, "right"),
            ("Bella Coola", -126.7500, 52.3736, "left"),
            ("Kamloops", -120.3273, 50.6745, "right"),
            ("Kelowna", -119.4960, 49.8880, "right"),
            ("Cranbrook", -115.7697, 49.5097, "right"),
            ("Whistler", -122.9574, 50.1163, "left"),
            ("Vancouver", -123.1207, 49.2827, "left"),
            ("Victoria", -123.3656, 48.4284, "left"),
            ("Calgary", -114.0719, 51.0447, "left"),
            ("Edmonton", -113.4909, 53.5461, "left"),
            ("Juneau", -134.4197, 58.3019, "left"),
        ],
    ),
    # True-zoom -- same shared LAT_SPAN as columbia_basin/portland, but
    # lon_span needs a small bump over the shared LON_SPAN default: this
    # region sits noticeably further north (47.55 vs Columbia Basin's
    # 46.2), and NearsidePerspective renders the same longitude span
    # narrower the further the frame center sits from the equator. Tuned
    # empirically (against rendered output width, not the ground-km/
    # cos(lat) formula bc_interior/full_bc use -- close enough a latitude
    # gap that eyeballing the match against the other true-zoom regions'
    # actual rendered width was simpler and just as accurate) to land in
    # the same ~1510-1554px band every other region's tight-cropped
    # output falls into, so this map is the same size as the others.
    "puget_sound": dict(
        # Center shifted north a little (47.55 -> 47.75) and both spans
        # shrunk 10% together (same ratio preserved, so the rendered
        # output's pixel dimensions stay put -- see the "same output
        # size" Notes entry -- only the framing gets tighter), same
        # treatment as lower_mainland_victoria's zoom-in.
        center_lon=-122.4, center_lat=47.75,
        lon_span=5.067, lat_span=3.24,
        # A sliver of BC was already in frame before this (this region's
        # own north edge sits at lat 49.37, just past the border at 49.0)
        # but only had washington_roads.geojson, so that sliver showed no
        # roads at all -- same OSM/Geofabrik schema as washington_roads.geojson,
        # so BC's roads render with the same motorway/trunk/primary tiers,
        # not a highways-only filter like full_bc's.
        roads_files=["washington_roads.geojson", "british_columbia_roads.geojson"],
        output="puget_sound_lightning.png",
        cities=[
            ("Bellingham", -122.4787, 48.7519, "left"),
            ("Mt. Vernon", -122.3340, 48.4212, "left"),
            ("Concrete", -121.7515, 48.5384, "right"),
            ("Port Angeles", -123.4307, 48.1181, "above-left"),
            ("Forks", -124.3888, 47.9506, "right"),
            ("Everett", -122.2021, 47.9790, "right"),
            ("Stevens Pass", -121.0890, 47.7457, "right"),
            ("Bremerton", -122.6329, 47.5673, "left"),
            ("Seattle", -122.3321, 47.6062, "right"),
            ("Snoqualmie Pass", -121.4131, 47.4234, "right"),
            ("Yakima", -120.5059, 46.6021, "right"),
            ("Tacoma", -122.4443, 47.2529, "right"),
            ("Shelton", -123.1004, 47.2129, "left"),
            ("Olympia", -122.9007, 47.0379, "left"),
            ("Centralia", -122.9762, 46.7154, "left"),
            ("Chehalis", -122.9654, 46.6598, "right"),
            ("Paradise", -121.7369, 46.7862, "right"),
            ("Aberdeen", -123.8157, 46.9754, "left"),
            ("Victoria", -123.3656, 48.4284, "left"),
            ("Vancouver", -123.1207, 49.2827, "left"),
        ],
    ),
    # True-zoom -- same shared LAT_SPAN as columbia_basin/portland, but
    # lon_span is bumped for the same reason as puget_sound's above (this
    # region sits even further north, 49.05), tuned the same empirical way
    # to land in the same rendered-width band as every other region. City
    # list carried over from the one-off
    # lower-mainland-victoria-lightning-map/ project, since removed (Whistler, Hope, Port
    # Renfrew, and Everett mark this domain's rough N/E/W/S extent there),
    # reused here since it already went through a round of real-world
    # tuning (fixed a double border line and a cut-off Olympic Peninsula
    # highway).
    "lower_mainland_victoria": dict(
        center_lon=-122.93, center_lat=49.05,
        # Both spans shrunk 10% from the true-zoom-derived 5.8/3.6, same
        # ratio preserved, for a modest zoom in -- shrinking just one
        # would change this region's data aspect ratio and, with it, the
        # rendered output's pixel dimensions (see the "same output size"
        # Notes entry), not just how tight the framing looks.
        lon_span=5.22, lat_span=3.24,
        timezone="America/Vancouver",
        # This region's only US territory is the WA sliver at its south
        # edge -- county lines there are just clutter, same reasoning as
        # full_bc's show_counties=False.
        show_counties=False,
        roads_files=["british_columbia_roads.geojson", "washington_roads.geojson"],
        output="lower_mainland_victoria_lightning.png",
        cities=[
            ("Whistler", -122.9574, 50.1163, "right"),
            ("Squamish", -123.1558, 49.7016, "right"),
            ("Sechelt", -123.7556, 49.4742, "left"),
            ("Vancouver", -123.1207, 49.2827, "left"),
            ("Surrey", -122.8490, 49.1913, "right"),
            ("Abbotsford", -122.3045, 49.0504, "right"),
            ("Chilliwack", -121.9514, 49.1579, "right"),
            ("Merritt", -120.7862, 50.1121, "right"),
            ("Hope", -121.4412, 49.3820, "left"),
            ("Nanaimo", -123.9401, 49.1659, "left"),
            ("Courtenay", -124.9805, 49.6841, "right"),
            ("Duncan", -123.7079, 48.7787, "left"),
            ("Victoria", -123.3656, 48.4284, "right"),
            ("Port Renfrew", -124.4204, 48.5541, "right"),
            ("Port Angeles", -123.4307, 48.1181, "right"),
            ("Mt. Vernon", -122.3340, 48.4212, "right"),
            ("Bellingham", -122.4787, 48.7519, "right"),
            ("Everett", -122.2021, 47.9790, "right"),
            ("Seattle", -122.3321, 47.6062, "left"),
        ],
    ),
}


def _basemap_cache_key(cfg):
    """Hash of everything that affects the cached basemap raster's pixel
    content: the region's own geometry/extent params, plus the mtime+size
    (cheap os.stat, not a full re-read) of every source file the static
    layers are drawn from. Editing a REGIONS entry or regenerating a
    shared maps/ file changes this hash automatically -- the cache
    self-invalidates and rebuilds on the next run, no manual "remember to
    rebuild" step to forget."""
    parts = [
        cfg["center_lon"], cfg["center_lat"],
        cfg.get("lon_span", LON_SPAN), cfg.get("lat_span", LAT_SPAN),
        cfg.get("satellite_height", SATELLITE_HEIGHT),
        cfg.get("show_gridlines", False),
        cfg.get("show_counties", True),
        tuple(cfg["roads_files"]),
    ]
    for fname in STATIC_MAP_FILES + list(cfg["roads_files"]):
        st = os.stat(os.path.join(MAPS_DIR, fname))
        parts.append((fname, st.st_mtime_ns, st.st_size))
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]


def _draw_static_layers(ax, pc, cfg):
    """Land, countries, states+lakes, counties, roads -- every layer that
    depends only on the region's own config, never on the polled lightning
    data. This is the expensive part (tens of thousands of road line
    segments alone), which is exactly why it's the part that gets cached
    rather than redrawn on every run."""
    # ---------- lat/lon gridlines (ocean only) ----------
    # Opt-in per region (cfg["show_gridlines"]). cartopy's ax.gridlines()
    # Gridliner ignores the zorder it's given when stacking against other
    # axes content -- its artist always draws itself last regardless of
    # its own zorder attribute (confirmed experimentally: even a
    # zorder=100 land polygon still rendered UNDER a zorder=0.5
    # Gridliner). So the actual grid lines are drawn here by hand instead,
    # as plain ax.plot() lines -- which are normal Line2D artists and do
    # respect zorder -- at zorder=0.95, just under land's zorder=1 below,
    # so land's opaque fill paints over them and they only show up over
    # open water. A real (but line-less) Gridliner is added after roads,
    # further down, purely for its degree-labeled bottom/left edge ticks.
    if cfg.get("show_gridlines"):
        lon_min, lon_max, lat_min, lat_max = region_extent(
            cfg["center_lon"], cfg["center_lat"],
            cfg.get("lon_span", LON_SPAN), cfg.get("lat_span", LAT_SPAN))
        # Padded past the nominal box so lines reach the projection's true
        # (curved, slightly wider) visible edge -- see the native_xlim/
        # native_ylim note in build_map() below for why the nominal box
        # falls short of the actual rendered frame.
        pad_lon = (lon_max - lon_min) * 0.15
        pad_lat = (lat_max - lat_min) * 0.15
        lon_step = _nice_gridline_step(lon_max - lon_min)
        lat_step = _nice_gridline_step(lat_max - lat_min)
        grid_kwargs = dict(transform=pc, color="#7ea6c9", linewidth=0.6,
                            linestyle="--", alpha=0.7, zorder=0.95)
        lat_samples = np.linspace(lat_min - pad_lat, lat_max + pad_lat, 60)
        lon_samples = np.linspace(lon_min - pad_lon, lon_max + pad_lon, 60)
        lon = math.ceil((lon_min - pad_lon) / lon_step) * lon_step
        while lon <= lon_max + pad_lon:
            ax.plot([lon] * len(lat_samples), lat_samples, **grid_kwargs)
            lon += lon_step
        lat = math.ceil((lat_min - pad_lat) / lat_step) * lat_step
        while lat <= lat_max + pad_lat:
            ax.plot(lon_samples, [lat] * len(lon_samples), **grid_kwargs)
            lat += lat_step

        # Degree labels along the bottom (longitude) and left (latitude)
        # edges only -- drawn well above land/roads (zorder=6.5) so they
        # read clearly, unlike the lines themselves just above. Anchored
        # to the axes' true (curved) boundary, not the nominal lat_min/
        # lon_min box edge: NearsidePerspective's real visible boundary is
        # a curve, not the rectangle region_extent() describes (same
        # native_xlim/native_ylim point build_map() makes below when
        # filtering flashes to the frame) -- a label placed at exactly
        # lat_min for every longitude landed outside the actual curved
        # edge everywhere except the two corners, and just vanished
        # (clipped) in between, when this used the nominal edge directly.
        native_xlim, native_ylim = ax.get_xlim(), ax.get_ylim()

        def _visible_edge(lons, lats, pick):
            native = ax.projection.transform_points(pc, np.asarray(lons), np.asarray(lats))
            visible = ((native[:, 0] >= native_xlim[0]) & (native[:, 0] <= native_xlim[1]) &
                       (native[:, 1] >= native_ylim[0]) & (native[:, 1] <= native_ylim[1]))
            if not visible.any():
                return None
            idx = np.where(visible)[0]
            arr = np.asarray(lats) if pick == "min_lat" else np.asarray(lons)
            best = idx[np.argmin(arr[idx])]
            return lons[best], lats[best]

        # Placed in a blended (data-x/axes-y or axes-x/data-y) transform,
        # not at each label's own true-edge (lon, lat) point directly --
        # that put every label at a different height/depth along the
        # frame's curved boundary (correct, but reads as "why are these
        # jumping around" rather than as a neat edge). A blended
        # transform keeps the row/column dead straight, like an ordinary
        # chart border, while still positioning each label under/beside
        # its own meridian/parallel via that native coordinate.
        blended_x = mtransforms.blended_transform_factory(ax.transData, ax.transAxes)
        blended_y = mtransforms.blended_transform_factory(ax.transAxes, ax.transData)
        label_kwargs = dict(fontsize=9, color="#5a584f", zorder=6.5)
        lon = math.ceil(lon_min / lon_step) * lon_step
        while lon <= lon_max:
            pt = _visible_edge([lon] * len(lat_samples), lat_samples, "min_lat")
            if pt:
                native_x, _ = ax.projection.transform_point(*pt, pc)
                hemi = "W" if lon < 0 else "E"
                ax.text(native_x, 0.006, f"{abs(round(lon))}\u00b0{hemi}",
                        transform=blended_x, ha="center", va="bottom", **label_kwargs)
            lon += lon_step
        lat = math.ceil(lat_min / lat_step) * lat_step
        while lat <= lat_max:
            pt = _visible_edge(lon_samples, [lat] * len(lon_samples), "min_lon")
            if pt:
                _, native_y = ax.projection.transform_point(*pt, pc)
                hemi = "N" if lat >= 0 else "S"
                ax.text(0.006, native_y, f"{abs(round(lat))}\u00b0{hemi}",
                        transform=blended_y, ha="left", va="center", **label_kwargs)
            lat += lat_step

    # ---------- land ----------
    land = json.load(open(f"{MAPS_DIR}/land_slim.json"))
    geoms = [shape(f["geometry"]) for f in land["features"]]
    ax.add_geometries(geoms, crs=pc, facecolor="#e3e1da", edgecolor="#9a978c", linewidth=0.4, zorder=1)

    # ---------- countries (US/Canada/Mexico border) ----------
    countries = json.load(open(f"{MAPS_DIR}/countries_slim.json"))
    target_names = {"United States of America", "Canada", "Mexico"}
    c_geoms = []
    for f in countries["features"]:
        props = f["properties"]
        name = props.get("NAME") or props.get("ADMIN") or props.get("name")
        if name in target_names:
            c_geoms.extend(drop_long_segments(shape(f["geometry"]), MAX_BORDER_SEGMENT_DEG))
    ax.add_geometries(c_geoms, crs=pc, facecolor="none", edgecolor="#9a978c",
                       linewidth=1.1, zorder=2)

    # ---------- states + lakes ----------
    admin1_lines = json.load(open(f"{MAPS_DIR}/admin1_boundary_lines.json"))
    raw_geoms = [shape(f["geometry"]) for f in admin1_lines["features"]]
    land_union = unary_union(geoms)
    s_geoms = []
    for g in raw_geoms:
        if g.distance(land_union) <= OFFSHORE_LINE_DISTANCE_DEG:
            s_geoms.extend(trim_offshore_segments(g, land_union, OFFSHORE_LINE_DISTANCE_DEG))

    states = json.load(open(f"{MAPS_DIR}/states_lakes_slim.json"))
    lake_geoms = []
    for f in states["features"]:
        props = f["properties"]
        featurecla = props.get("featurecla", "")
        admin = props.get("admin", "")
        if admin in ("United States of America", "Canada", "Mexico") and "Lake" in featurecla:
            lake_geoms.append(shape(f["geometry"]))
    ax.add_geometries(s_geoms, crs=pc, facecolor="none", edgecolor="#b9b6ac",
                       linewidth=0.8, zorder=3)
    ax.add_geometries(lake_geoms, crs=pc, facecolor="white", edgecolor="#b9b6ac",
                       linewidth=0.7, zorder=3)

    # ---------- counties (WA/OR/ID only -- no-op elsewhere, not a bug) ----------
    # Opt-out per region (cfg["show_counties"] = False): full_bc's US
    # portion is just a Washington/Idaho/Montana sliver at the very edge
    # of a Canada-focused map, where county lines are just clutter, not
    # useful context the way they are for the Columbia-Basin-scale
    # regions this layer was built for.
    if cfg.get("show_counties", True):
        counties = json.load(open(f"{MAPS_DIR}/counties_wa_or_id.geojson"))
        # Clipped to land_union, not drawn as each county polygon's own
        # raw outline: a county's boundary runs down the middle of the
        # water for any county that fronts Puget Sound (that's how county
        # polygons are drawn -- the water is part of the county), so the
        # raw outline crossed open water freely. Intersecting with
        # land_union keeps only the on-land portion of each line, the
        # same idea as trim_offshore_segments() above but via an exact
        # geometric intersection rather than a per-vertex distance check.
        co_lines = []
        for f in counties["features"]:
            clipped = shape(f["geometry"]).boundary.intersection(land_union)
            if not clipped.is_empty:
                co_lines.append(clipped)
        ax.add_geometries(co_lines, crs=pc, facecolor="none", edgecolor="#c7c4b8",
                           linewidth=0.5, zorder=4)

    # ---------- roads ----------
    MOTORWAY = {"motorway", "motorway_link"}
    TRUNK = {"trunk", "trunk_link"}
    PRIMARY = {"primary", "primary_link"}
    MOTORWAY_COLOR = "#8FB8E0"  # pastel blue
    TRUNK_COLOR = "#F2B880"     # pastel orange
    PRIMARY_COLOR = "#E8C9A0"   # lighter/duller pastel orange

    motorway_geoms, trunk_geoms, primary_geoms = [], [], []
    for region_file in cfg["roads_files"]:
        d = json.load(open(f"{MAPS_DIR}/{region_file}"))
        for f in d["features"]:
            hwy = f["properties"].get("highway")
            geom = shape(f["geometry"])
            if hwy in MOTORWAY:
                motorway_geoms.append(geom)
            elif hwy in TRUNK:
                trunk_geoms.append(geom)
            elif hwy in PRIMARY:
                primary_geoms.append(geom)

    ax.add_geometries(primary_geoms, crs=pc, facecolor="none", edgecolor=PRIMARY_COLOR,
                       linewidth=0.9, zorder=4.8)
    ax.add_geometries(trunk_geoms, crs=pc, facecolor="none", edgecolor=TRUNK_COLOR,
                       linewidth=1.1, zorder=5)
    ax.add_geometries(motorway_geoms, crs=pc, facecolor="none", edgecolor=MOTORWAY_COLOR,
                       linewidth=1.3, zorder=6)


def _get_basemap_raster(region_key, cfg, proj, pc, extent):
    """Returns (rgba_array, native_extent) for this region's cached
    basemap, rebuilding it first if the cache is missing or stale (see
    _basemap_cache_key). native_extent is in the axes' own projected
    coordinates (ax.get_extent(crs=proj)), not lon/lat -- imshow-ing the
    raster back with transform=proj and this extent is a direct pixel
    placement, not a re-projection, which is what makes reusing it fast."""
    os.makedirs(BASEMAP_CACHE_DIR, exist_ok=True)
    key = _basemap_cache_key(cfg)
    png_path = os.path.join(BASEMAP_CACHE_DIR, f"{region_key}.png")
    meta_path = os.path.join(BASEMAP_CACHE_DIR, f"{region_key}.json")

    if os.path.exists(png_path) and os.path.exists(meta_path):
        meta = json.load(open(meta_path))
        if meta.get("key") == key:
            return plt.imread(png_path), tuple(meta["native_extent"])

    cache_fig = plt.figure(figsize=(12, 8.3), dpi=200)
    cache_ax = cache_fig.add_axes([0, 0, 1, 1], projection=proj)
    cache_ax.set_facecolor("white")
    cache_ax.set_extent(extent, crs=pc)
    _draw_static_layers(cache_ax, pc, cfg)
    cache_fig.canvas.draw()
    native_extent = cache_ax.get_extent(crs=proj)

    # GeoAxes keeps aspect=1 (equal) between its data extent and its own
    # display box -- when the box's shape (from its [x0,y0,w,h] fraction)
    # doesn't already match the data's true aspect ratio, cartopy shrinks
    # the axes' rendered box within its allocated space (visible via
    # ax.get_position() changing after a draw) rather than distorting the
    # projection. This happens for EVERY axes here, including the real
    # build_map() one -- normally invisible because downstream code reads
    # back the post-shrink ax.get_position() to place the title/legend/
    # etc, and bbox_inches="tight" crops away the unused margin. But it
    # means the raw canvas buffer captured here has that same shrink
    # baked in as blank pixel margin around the actual content -- left
    # uncropped, imshow-ing this bordered image back into a real axes
    # (whose own box has *already* shrunk to the true content bounds, no
    # margin left to absorb) doubles the gap. Crop to the axes' actual
    # post-shrink pixel box so the saved raster is pure content, with
    # zero built-in margin, matching what native_extent actually spans.
    pos = cache_ax.get_position()
    fig_w_px, fig_h_px = (cache_fig.get_size_inches() * cache_fig.dpi).astype(int)
    x0, x1 = int(round(pos.x0 * fig_w_px)), int(round(pos.x1 * fig_w_px))
    y0, y1 = int(round((1 - pos.y1) * fig_h_px)), int(round((1 - pos.y0) * fig_h_px))
    buf = np.asarray(cache_fig.canvas.buffer_rgba())[y0:y1, x0:x1, :]

    # imsave (not fig.savefig) writes exactly this pixel buffer, no
    # further DPI/bbox reinterpretation -- what's captured is what gets
    # replayed.
    plt.imsave(png_path, buf)
    plt.close(cache_fig)
    json.dump({"key": key, "native_extent": list(native_extent)}, open(meta_path, "w"))
    return plt.imread(png_path), native_extent


def build_map(region_key, lightning_path, output_path):
    cfg = REGIONS[region_key]
    extent = region_extent(cfg["center_lon"], cfg["center_lat"],
                            cfg.get("lon_span", LON_SPAN), cfg.get("lat_span", LAT_SPAN))

    proj = ccrs.NearsidePerspective(central_longitude=cfg["center_lon"],
                                     central_latitude=cfg["center_lat"],
                                     satellite_height=cfg.get("satellite_height", SATELLITE_HEIGHT))
    pc = ccrs.PlateCarree()

    fig = plt.figure(figsize=(12, 8.3), dpi=200)
    fig.patch.set_facecolor("#f7f6f2")
    ax = fig.add_axes([0.04, 0.045, 0.92, 0.80], projection=proj)
    ax.set_facecolor("white")
    ax.set_extent(extent, crs=pc)
    # The axes' true visible boundary is a rectangle in this projection's
    # own native x/y (what set_extent actually establishes as xlim/ylim);
    # in lat/lon terms that boundary is a curve, not a rectangle, so
    # ax.get_extent(crs=pc)'s lat/lon bounding box is only an
    # approximation of it -- close at the corners, but short of the true
    # edge at the middle of each side (checked directly: for this
    # projection/domain the true top edge runs ~0.1-0.2deg north of what
    # get_extent() reports, worst at the center longitude). Filtering
    # flashes against that approximate box instead of the real native
    # xlim/ylim was silently dropping real data well inside the visible
    # frame, short of its actual edge. Flashes are filtered directly in
    # native coordinates below instead.
    native_xlim, native_ylim = ax.get_xlim(), ax.get_ylim()

    # ---------- static basemap (land/countries/states/counties/roads) ----------
    # Cached raster, not redrawn from vector data every run -- see
    # _get_basemap_raster's docstring. zorder=0.9 keeps it below every live
    # layer added below (lake fill used to be the lowest of these at 3).
    basemap_img, basemap_native_extent = _get_basemap_raster(region_key, cfg, proj, pc, extent)
    ax.imshow(basemap_img, origin="upper", extent=basemap_native_extent,
              transform=proj, zorder=0.9)

    # ---------- lightning flashes ----------
    data = json.load(open(lightning_path))
    flashes = data["flashes"]
    window_end = datetime.fromisoformat(data["window_end"])

    # Bucket by age band, then plot oldest band first so more recent
    # strikes (drawn last) sit visually on top of older ones where they
    # overlap. Projected to this axes' own native coordinates and checked
    # against its real xlim/ylim (see the native_xlim/native_ylim note
    # above) -- not an approximate lat/lon box -- so flashes fill the
    # frame all the way to its true edge.
    all_lons = np.array([f["lon"] for f in flashes])
    all_lats = np.array([f["lat"] for f in flashes])
    native = proj.transform_points(pc, all_lons, all_lats)
    in_frame = ((native[:, 0] >= native_xlim[0]) & (native[:, 0] <= native_xlim[1]) &
                (native[:, 1] >= native_ylim[0]) & (native[:, 1] <= native_ylim[1]))

    buckets = {label: {"lons": [], "lats": []} for _, label, _ in AGE_BANDS}
    for flash, keep in zip(flashes, in_frame):
        if not keep:
            continue
        lon, lat = flash["lon"], flash["lat"]
        flash_time = datetime.fromisoformat(flash["time"])
        age_hours = (window_end - flash_time).total_seconds() / 3600.0
        label, _ = band_for_age(age_hours)
        buckets[label]["lons"].append(lon)
        buckets[label]["lats"].append(lat)

    total_in_region = sum(len(b["lons"]) for b in buckets.values())

    for max_age, label, color in reversed(AGE_BANDS):
        lons = buckets[label]["lons"]
        lats = buckets[label]["lats"]
        if not lons:
            continue
        ax.scatter(lons, lats, transform=pc, s=10, color=color, alpha=0.65,
                   edgecolor="none", linewidths=0, zorder=7)

    # ---------- city labels ----------
    # 8-way (not just left/right) -- see columbia-basin-alerts-map/
    # build_map.py, where this was first built out, for the full writeup.
    # These are calibrated for a true-zoom region (LON_SPAN/LAT_SPAN, no
    # override) and scaled by how much wider/taller this region's own
    # span is -- a fixed degree offset renders as a much smaller pixel
    # gap in a wide region like "pnw" or "full_bc" than in a true-zoom
    # one, since every region's tight-cropped output lands in roughly the
    # same pixel width/height (see the Notes entry on that) regardless of
    # its nominal span. Without this, full_bc's labels (4x the span of a
    # true-zoom region) sat almost against their dots while
    # columbia_basin's had a clearly visible gap -- same degree offset,
    # very different pixel offset.
    dx_scale = cfg.get("lon_span", LON_SPAN) / LON_SPAN
    dy_scale = cfg.get("lat_span", LAT_SPAN) / LAT_SPAN
    POS_DX = {"right": 0.065 * dx_scale, "below-right": 0.055 * dx_scale, "above-right": 0.055 * dx_scale,
              "left": -0.065 * dx_scale, "below-left": -0.055 * dx_scale, "above-left": -0.055 * dx_scale}
    POS_DY = {"above": 0.045 * dy_scale, "above-left": 0.04 * dy_scale, "above-right": 0.04 * dy_scale,
              "below": -0.045 * dy_scale, "below-left": -0.04 * dy_scale, "below-right": -0.04 * dy_scale}
    POS_HA = {"right": "left", "above-right": "left", "below-right": "left",
              "left": "right", "above-left": "right", "below-left": "right"}
    POS_VA = {"above": "bottom", "above-left": "bottom", "above-right": "bottom",
              "below": "top", "below-left": "top", "below-right": "top"}
    for name, lon, lat, pos in cfg["cities"]:
        ax.plot(lon, lat, marker="o", markersize=4, color="black",
                 transform=pc, zorder=8)
        dx, dy = POS_DX.get(pos, 0), POS_DY.get(pos, 0)
        ha, va = POS_HA.get(pos, "center"), POS_VA.get(pos, "center")
        txt = ax.text(lon + dx, lat + dy, name, transform=pc, ha=ha, va=va,
                       fontproperties=f_med, fontsize=11, color="black", zorder=9)
        txt.set_path_effects([pe.withStroke(linewidth=1.65, foreground="white", alpha=0.6)])

    # ---------- frame ----------
    ax.spines["geo"].set_edgecolor("black")
    ax.spines["geo"].set_linewidth(1.6)

    fig.canvas.draw()
    map_pos = ax.get_position()
    left_x = map_pos.x0
    right_x = map_pos.x1
    top_y = map_pos.y1
    center_x = (map_pos.x0 + map_pos.x1) / 2

    # ---------- logo (bottom-right, ~8% of map width, ~22px inset) ----------
    LOGO_PATH = os.path.join(SCRIPT_DIR, "..", "..", "assets", "ingalls_weather_logo.png")
    if os.path.exists(LOGO_PATH):
        logo_img = plt.imread(LOGO_PATH)
        img_h, img_w = logo_img.shape[0], logo_img.shape[1]
        fig_w_in, fig_h_in = fig.get_size_inches()
        dpi = fig.get_dpi()
        inset_px = 22
        inset_x = inset_px / (fig_w_in * dpi)
        inset_y = inset_px / (fig_h_in * dpi)

        logo_width_fig = 0.08 * (map_pos.x1 - map_pos.x0)
        logo_width_in = logo_width_fig * fig_w_in
        logo_height_in = logo_width_in * (img_h / img_w)
        logo_height_fig = logo_height_in / fig_h_in

        logo_x0 = map_pos.x1 - inset_x - logo_width_fig
        logo_y0 = map_pos.y0 + inset_y
        logo_ax = fig.add_axes([logo_x0, logo_y0, logo_width_fig, logo_height_fig], zorder=20)
        logo_ax.imshow(logo_img)
        logo_ax.axis("off")
    else:
        print(f"NOTE: no logo found at {LOGO_PATH} -- skipping logo placement.")

    # ---------- title / subtitle ----------
    subtitle_y = top_y + 0.018
    title_y = subtitle_y + 0.035
    fig.text(left_x, title_y, "Lightning (Last 24 Hours)",
              fontproperties=f_bold, fontsize=22, color="#2b2a26")
    # BC no longer observes standard time, so the BC regions (bc_interior,
    # full_bc, lower_mainland_victoria -- each with an explicit "timezone"
    # override) always label themselves "PDT" -- not computed from the
    # zone, since zoneinfo's America/Vancouver rules still assume a DST
    # fallback that no longer happens. Every other region sits on the US
    # side (America/Los_Angeles, still observes standard time) and gets a
    # real PDT/PST label computed from that zone.
    region_tz = ZoneInfo(cfg.get("timezone", "America/Los_Angeles"))
    local_time = window_end.astimezone(region_tz)
    tz_label = "PDT" if "timezone" in cfg else local_time.strftime("%Z")
    flash_word = "flash" if total_in_region == 1 else "flashes"
    subtitle = (f"{total_in_region:,} {flash_word} detected — GOES-18 GLM "
                f"{local_time.strftime('%H:%M')} {tz_label}")
    fig.text(left_x, subtitle_y, subtitle, fontproperties=f_reg, fontsize=12, color="#5a584f")

    # ---------- legend ----------
    legend_handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=color,
               markeredgecolor="none", markersize=9, alpha=0.85, label=label)
        for _, label, color in AGE_BANDS
    ]
    legend_loc = cfg.get("legend_loc", "lower left")
    if legend_loc == "upper right":
        legend_anchor = (right_x - 0.012, top_y - 0.012)
    else:
        legend_anchor = (left_x + 0.012, map_pos.y0 + 0.012)
    leg = fig.legend(handles=legend_handles, loc=legend_loc,
                      bbox_to_anchor=legend_anchor,
                      bbox_transform=fig.transFigure,
                      frameon=True, facecolor="white", edgecolor="#d8d5cc",
                      framealpha=1.0, prop=f_reg, fontsize=10, borderpad=0.8)
    leg.get_frame().set_linewidth(0.8)

    # ---------- attribution ----------
    # Built per-region, not a fixed string: full_bc has show_counties=False
    # (no US Census layer drawn -- see _draw_static_layers) and its own
    # roads_source ("Natural Earth", not the usual OpenStreetMap extracts
    # -- see its REGIONS entry), so a hardcoded string would misattribute
    # data that region doesn't actually use.
    attribution_parts = ["NOAA GOES-18 GLM"]
    if cfg.get("show_counties", True):
        attribution_parts.append("US Census (counties)")
    attribution_parts.append(f"{cfg.get('roads_source', 'OpenStreetMap')} (roads)")
    fig.text(center_x, 0.02,
              " / ".join(attribution_parts) + " — Ingalls Weather",
              fontproperties=f_reg, fontsize=9, color="#5a584f", ha="center")

    plt.savefig(output_path, facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    print(f"saved {output_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Render a lightning (last 24 hours) map for one region.")
    ap.add_argument("--region", choices=sorted(REGIONS), default="columbia_basin")
    ap.add_argument("--lightning", default="lightning_last24h.json")
    ap.add_argument("--output", default=None,
                     help="Output PNG path (default: REGIONS[region]['output'])")
    args = ap.parse_args()
    build_map(args.region, args.lightning, args.output or REGIONS[args.region]["output"])
