# Wildfire Perimeter Maps

Zoomed local maps of mapped wildfire burn perimeters from NIFC, with county lines, a highway hierarchy and nearby towns fetched live: one incident's current perimeter, or every fire in a fixed domain for a given year. For the live regional map of active fires, see `../droplet/wildcad-fires-map/`.

| Graphic | Scripts |
|---|---|
| [Single fire perimeter](#single-fire-perimeter) | `build_perimeter_map.py` |
| [Fire history for a year](#fire-history-for-a-year) | `build_history_map.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## Single fire perimeter

A zoomed local map of a single wildfire's current NIFC-mapped perimeter --
not a point marker like [`../droplet/wildcad-fires-map/`](../droplet/wildcad-fires-map/),
the actual mapped burn-area polygon, against county lines, a highway
hierarchy (interstate/main/minor), and nearby towns, at a scale a regional
map can't provide. Defaults to the Colwash Fire (Yakima County, WA), but
every data layer besides the shared county basemap -- fire perimeter,
zoom/extent, roads, towns -- is fetched live and computed from whichever
fire it's pointed at, so it's meant to be reused for other fires, not
edited per fire.

### Files

- `build_perimeter_map.py` -- fetches one fire's current perimeter from NIFC WFIGS,
  centers the map on it, pulls roads and towns for that area live from
  OpenStreetMap, and renders the map. See its module docstring for the
  full data-source/methodology writeup.
- `requirements.txt` / `setup.sh` -- Python + system dependencies (cartopy
  needs GDAL, apt-only). `setup.sh` also installs the Poppins font used
  for map labels, since it isn't packaged for apt.

Shared basemap data lives one level up in [`../maps/`](../maps/):
`counties_wa_or_id.geojson` (WA/OR/ID only -- a fire outside those three
states renders with no county lines, see the module docstring).

The Ingalls Weather logo (bottom-left on the map) lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                                    # first time / fresh environment only
python3 build_perimeter_map.py                             # Colwash Fire, WA (default)
python3 build_perimeter_map.py --fire-name "Some Other Fire" --state OR
```

The default town/road layers are all fetched automatically, but a fresh
run for a new fire will often want a light touch-up pass, the same way
the Colwash map itself was refined over several rounds -- these don't
require editing the script:

```bash
# Drop an auto-picked town, add one OSM doesn't tag as a village/town
# (e.g. a locally-relevant hamlet)
python3 build_perimeter_map.py --exclude-town Zillah --add-town "Satus,-120.1503,46.2701"

# Widen or narrow the zoom (default is 1.00 x 0.50 degrees, tuned for
# Colwash's elongated footprint -- a more compact fire may want less)
python3 build_perimeter_map.py --zoom-lon-deg 1.5 --zoom-lat-deg 0.8

# Fewer/more auto-fetched town labels (default cap is 10)
python3 build_perimeter_map.py --max-towns 6

python3 build_perimeter_map.py --out output/my_custom_name.png
```

`--exclude-town` and `--add-town` are both repeatable. Run
`python3 build_perimeter_map.py --help` for the full flag list.

### Data sources and methodology

See the module docstring at the top of `build_perimeter_map.py` -- it covers the
WFIGS perimeter query, how the extent/figure layout are computed from the
fire's own bounding box at runtime, the Overpass road/town queries (and
why roads no longer read from a static per-state file), and known
limitations (counties only cover WA/OR/ID; an Overpass outage now means
no roads/towns at all, not just no minor-highway tier, since there's no
static fallback file anymore).

## Fire history for a year

All wildfire burn perimeters from a given year that fall inside a fixed
map domain -- unlike [`build_perimeter_map.py`](build_perimeter_map.py)
(one incident, the map centers and zooms on it), this holds the domain
fixed and shows every fire that intersects it, each a different color. A
fire that extends past the frame is simply clipped there, not a bug to
work around -- cartopy does this automatically.

Defaults to the same domain as `build_perimeter_map.py`'s Second Street Fire
render (Benton City, WA, 2026 season).

### Files

- `build_history_map.py` -- fetches every WFIGS year-to-date perimeter
  intersecting the domain, pulls roads/towns for that area live from
  OpenStreetMap (same approach as `build_perimeter_map.py`, kept as a
  near-duplicate rather than a shared import -- see its module docstring
  for why), and renders the map. See the module docstring for the full
  data-source/methodology writeup.
- `requirements.txt` / `setup.sh` -- same dependencies as
  `build_perimeter_map.py` (cartopy needs GDAL, apt-only; Poppins font for
  labels).

Shared basemap data lives one level up in [`../maps/`](../maps/):
`counties_wa_or_id.geojson` (WA/OR/ID only).

The Ingalls Weather logo (bottom-left on the map) lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                                    # first time / fresh environment only
python3 build_history_map.py                             # Benton City, WA, 2026 (default)
python3 build_history_map.py --year 2025
python3 build_history_map.py --center-lon -120.5 --center-lat 46.6 --label "Yakima" \
    --zoom-lon-deg 1.0 --zoom-lat-deg 0.5
python3 build_history_map.py --local-roads               # add unnumbered local roads (narrow gray)
python3 build_history_map.py --exclude-town Richland
```

Run `python3 build_history_map.py --help` for the full flag list.

### Data sources and methodology

See the module docstring at the top of `build_history_map.py` -- it covers the
WFIGS "Interagency Perimeters YearToDate" query (bbox-intersects, not by
name, since the point is finding every fire in the domain), the
year-filter defensive check, and the same Overpass road/town approach
`build_perimeter_map.py` uses.
