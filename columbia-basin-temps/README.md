# Columbia Basin Temperature Map

The canonical styled map of 2m temperatures over the Columbia Basin (same
domain as [`../droplet/columbia-basin-alerts-map/`](../droplet/columbia-basin-alerts-map/):
North Bend, WA down to the Baker City, OR corridor). Supersedes the old
`columbia-basin-wm6-temps/` (WM-6 3km-only, high-only) — everything that
could do is one mode of this script.

Supports four forecast sources plus the latest observed analysis (RTMA),
all at full native resolution, and six metrics:

| `--source`     | Model                          | Native resolution | Via |
|----------------|---------------------------------|--------------------|-----|
| `wm6-3km` (default) | WindBorne WeatherMesh-6     | 3 km               | WindBorne API (needs `WB_API_KEY`) |
| `hrrr`         | NOAA HRRR CONUS                 | 3 km               | Herbie, from AWS Open Data / NOMADS |
| `ecmwf-ifs`    | ECMWF IFS                       | 0.25°, 3-hourly steps | Herbie, from ECMWF Open Data |
| `ecmwf-aifs`   | ECMWF AIFS                      | 0.25°, 6-hourly steps | Herbie, from ECMWF Open Data |
| `rtma`         | NOAA RTMA / RTMA-RU **analysis** (current conditions, not a forecast) | 2.5 km, hourly / 15-min | Herbie, from AWS Open Data (`noaa-rtma-pds`) |

| `--metric`        | Definition |
|--------------------|------------|
| `high` (default)  | Max hourly 2m temp, 8am-8pm local time — the daytime window that reliably contains the daily peak. |
| `low`             | Min hourly 2m temp, 2am-9am local time — the pre-dawn window that reliably contains the daily trough. Not a true overnight low spanning midnight into the next morning; see Notes. |
| `time`            | Temp at one specific local hour, via `--hour H` (0-23). |
| `fire`            | Peak SPC-style fire weather risk (None/Elevated/Critical/Extreme) over all 24 local hours. `wm6-3km` only -- see Notes and Fire weather below. |
| `current`         | Latest RTMA 2m temperature analysis -- what it is right now. `rtma` only (and the default with it). See "Current temperatures" below. |
| `min_rh`          | Lowest 2m relative humidity over all 24 local hours. `wm6-3km` only -- same continuous colormap/colorbar style as `high`/`low`/`time`, just %RH instead of °F/°C. See Notes. |

## Usage

```bash
bash setup.sh                                              # first time / fresh environment only
export WB_API_KEY=...                                       # only needed for --source wm6-3km
python build_map.py                                         # WM-6 3km high, coming Sunday
python build_map.py --source hrrr --metric low --date 2026-07-12
python build_map.py --source ecmwf-ifs --metric time --hour 17 --date 2026-07-12
python build_map.py --source ecmwf-aifs --date 2026-07-12
python build_map.py --metric fire --date 2026-07-12
python build_map.py --metric min_rh --date 2026-07-12
python build_map.py --source rtma                           # current temps, newest RTMA / RTMA-RU
python build_map.py --source rtma --time "2026-12-20 15:45" # a past analysis (UTC, 24-hour)
python build_map.py --source rtma --product rtma            # hourly RTMA only
```

`wm6-3km` fetches hourly gridded forecasts directly from the WindBorne API
(one per hour the requested metric's local-hour window needs — 13 for
`high`, 8 for `low`, 1 for `time` — each ~90 MB, since the wm-6-3km archive
only serves whole-run snapshots with every surface variable even though
only `temperature_2m` is used).

`hrrr` / `ecmwf-ifs` / `ecmwf-aifs` are fetched at full native resolution
via [Herbie](https://herbie.readthedocs.io), which pulls each model's own
free GRIB2 distribution directly from its source (NOAA's AWS Open
Data/NOMADS for HRRR, ECMWF's Open Data program for IFS/AIFS) using
byte-range requests, so only the `temperature_2m` record is downloaded
from each file, not the whole multi-GB archive. No API key needed. A full
run takes well under a minute.

IFS publishes 3-hourly steps and AIFS 6-hourly — coarser than
wm6-3km/hrrr's hourly steps — so `--metric time` snaps to the nearest step
actually available (`fetch_ecmwf()`'s `snap_fxx_list()`), and the map's
title reflects the local hour that was actually plotted, not necessarily
the one requested; a console note explains the substitution when one
happens. `high`/`low` just reduce over whichever native steps fall in the
window (so IFS gets ~4-5 samples across the daytime window, AIFS ~2).

### Current temperatures (`--source rtma`)

Current temperatures: the numbers are **station observations** (airport
METARs, plus three non-airport stations where no airport reports) and the
color shading is the newest NOAA RTMA (Real-Time Mesoscale
Analysis) 2m temperature. No API keys: Herbie pulls just the
`TMP:2 m above ground` record from NOAA's `noaa-rtma-pds` AWS bucket, and
the obs come from the aviationweather.gov data API (METARs) and the NWS
API, api.weather.gov (everything else). A run takes about 20
seconds.

- **Domain:** tighter than the forecast maps (`CURRENT_DOMAIN`): the
  Cascades on the west end (about 122°W, so Stampede Pass is on it), the
  same east end (Spokane / Pullman / Lewiston), about 44.95-47.9°N. The
  latitude span is trimmed along with the longitude span so the frame
  keeps the same shape and fills the figure the same way. Seattle,
  Portland and Baker City are off this map. It has its own basemap cache
  entry (`basemap_cache/overlay_current.*`).
- **Which analysis:** by default the newest of hourly RTMA or the
  15-minute Rapid Update (RTMA-RU), looking back up to 4 hours
  (`select_rtma()`, same logic as
  [`../blue-mountains-downslope-map/`](../blue-mountains-downslope-map/)).
  Hourly RTMA wins a tie. `--time "YYYY-MM-DD HH:MM"` (UTC, 24-hour) picks
  a specific analysis; `--product rtma|rtma_ru` restricts to one.
- **Numbers:** for each label, the ob closest to the RTMA valid time and
  within 45 minutes of it (`fetch_station_obs()`, `METAR_MAX_OFFSET_MIN`):
  METAR first, then the NWS API for any id METAR didn't cover. Othello,
  Goldendale and Enterprise have no reporting airport, so they use the
  nearest good station at about the town's elevation: Othello `TOTHE`
  (MesoWest, 4 km), Goldendale `E0859` Centerville (CWOP, 12 km W) and
  Enterprise `PC557` Hurricane (MesoWest, 1 km). Joseph State Airport
  (KJSY) is a METAR site but hasn't been reporting. Tri-Cities averages Pasco (KPSC) and Richland
  (KRLD). A label with no ob in that window shows the name only. Many
  AWOS sites report whole °C only, so their °F values step by about 2°.
  The console prints each ob, its local time, and the RTMA value at the
  town for comparison.
- **Labels** (`CURRENT_LABELS`) use the default Ingalls Weather
  value-at-a-location style (`draw_value_label()`; see the repo's
  CLAUDE.md): no dot, name centered on the town on a 50% black box,
  temperature in bold just above. Stampede Pass, Wenatchee, Ellensburg,
  Yakima, Sunnyside, Goldendale (nudged up 10 pt), The Dalles (down 6
  pt), Moses Lake, Othello, Tri-Cities, Hermiston, Pendleton (nudged down
  14 pt, clear of Hermiston), Lexington, Walla Walla, La Grande,
  Enterprise, Spokane, Pullman and Lewiston. Airports left out for
  crowding a neighbor are listed in the comment above the list.
- **Title/subtitle:** "Current Temperatures"; the subtitle is only the
  valid date and time, local then UTC, 24-hour (e.g. `Sunday 2026-12-20
  08:00 PST (16:00z)`). The data sources are credited in the bottom line.
- Same fixed color table, colorbar, borders, highways and logo as the
  forecast metrics. The raster is drawn with bilinear smoothing so RTMA's
  2.5 km detail doesn't stair-step.
- Output: `output/columbia_basin_rtma_current_<YYYYMMDD_HHMM>z.png`.
- `--file` works here too: an npz with the *native* `lat`/`lon`/`temp_k`
  plus `meta_kind="valid"`, `meta_value` (ISO UTC valid time) and
  optionally `meta_model` (`rtma` or `rtma_ru`). Obs are still fetched
  live for that time.

The forecast metrics (`high`/`low`/`time`) still use the full domain and
the older dot + side-label city style sampled from the resampled grid.

### Fire weather (`--metric fire`)

Plots peak fire weather risk instead of temperature, using [SPC's Fire
Weather Outlook criteria](https://www.spc.noaa.gov/misc/about.html#FireWx):
a cell reaches **Elevated**, **Critical**, or **Extreme** once that tier's
sustained 10m wind, 2m relative humidity, and 2m temperature thresholds
are all met *simultaneously* in any single hour of the 24 local hours of
the target date (`compute_fire_category_grid()`; relative humidity is
derived from `temperature_2m`/`dewpoint_2m` via the Magnus formula, wind
from `wind_u_10m`/`wind_v_10m`). SPC's own criteria also require this to
hold for >= 3 consecutive hours; this script doesn't enforce that minimum
duration, so it will flag brief spikes SPC's own product wouldn't:

| Tier | Sustained wind | RH | Temp |
|------|-----------------|-----|------|
| Elevated | ≥ 15 mph | ≤ 25% | ≥ 55°F |
| Critical | ≥ 20 mph | ≤ 20% | ≥ 60°F |
| Extreme  | ≥ 30 mph | ≤ 13% | ≥ 70°F |

SPC's RH thresholds are regional (it publishes a critical-RH-by-region
map); this domain sits in the Columbia Basin's own "≤20%" critical band,
so that's what's fixed into `FIRE_CATEGORIES` rather than sampled
per-pixel. The western fringe of this map's domain (Portland/Salem/Puget
Sound, west of the Cascades) is technically in a more humid SPC region
(≤25%/≤30%), so fire risk there may be modestly under-reported.

Needs all 24 hourly wm6-3km grids (rather than high/low's 13/8-hour
window), and only wm6-3km, since Herbie's hrrr/ecmwf-ifs/ecmwf-aifs paths
fetch just `temperature_2m` — no dewpoint or wind components (yet).

Since most of the map has no fire risk on a given day, this metric styles
its basemap like `../droplet/columbia-basin-alerts-map/build_map.py` instead of
the temperature metrics' bare-white-water/no-fill-land look: land is
filled `#e3e1da` (below the risk raster, via `draw_land()`'s `zorder`
param) and state/international borders use that map's softer beige-gray
(`#b9b6ac`/`#9a978c`) instead of the temperature metrics' dark brown, so
a plain "no risk anywhere" area still reads as a finished map rather than
missing data. It also saves with `bbox_inches="tight"` (same as the
alerts map), since its single legend row needs less room below the frame
than the temperature metrics' colorbar-plus-tick-labels do -- without it
the fixed canvas leaves a dead strip at the bottom.

### Lowest relative humidity (`--metric min_rh`)

Plots the day's lowest 2m relative humidity instead of temperature, using
the same continuous-colormap rendering as `high`/`low`/`time` (fixed color
scale, colorbar with tick labels below the map, bare-outline coastline,
dark-brown borders) rather than `fire`'s discrete swatch style — just %RH
in place of °F/°C. Relative humidity is derived from
`temperature_2m`/`dewpoint_2m` via the Magnus formula
(`compute_min_rh_grid()`), reduced to each cell's minimum across all 24
local hours of the target date. `RH_COLOR_TABLE` is a fixed 0-100% scale
(not rescaled per map): dry reads red/orange, wet reads blue, so the same
shade always means the same %RH across every map this script renders.

Needs all 24 hourly wm6-3km grids (like `fire`), and only wm6-3km, since
Herbie's hrrr/ecmwf-ifs/ecmwf-aifs paths fetch just `temperature_2m` — no
dewpoint.

Output PNG lands in `output/`. To render from a previously-saved grid
instead of fetching live (useful for testing, or to avoid re-fetching),
pass `--file path/to/snapshot.npz` — see `fetch_wm6_3km()` /
`fetch_hrrr()` / `fetch_ecmwf()` / `fetch_wm6_3km_24h()` in
`build_map.py` for the npz layout: `lat`, `lon`, plus `temp_k`
(high/low/time), `category` (fire, already reduced via
`compute_fire_category_grid()`), or `rh_pct` (min_rh, already reduced via
`compute_min_rh_grid()`), plus `meta_kind`/`meta_value` for the subtitle's
"Init ..." line — omit both and it reads "unknown". `--source` /
`--metric` / `--hour` still need to be passed alongside `--file` since the
snapshot only holds the grid, not the labels.

## Files

- `build_map.py` — fetches from whichever source was requested, reduces to
  the requested metric, and renders the map. Map domain, city labels, color
  table, and the high/low hour windows are all defined near the top — edit
  directly to adjust.
- `requirements.txt` / `setup.sh` — Python + system dependencies (cartopy
  needs GDAL, and cfgrib/eccodes -- GRIB2 decoding for hrrr/ecmwf-ifs/
  ecmwf-aifs -- needs libeccodes, both only installing via apt, not pip).
- `basemap_cache/` — not committed, gitignored, and needs no manual setup
  — caches the coastline/admin-line/roads overlay as a single transparent
  raster PNG so a normal run doesn't re-render it from vector data every
  time. See "Basemap raster caching" below.

Shared basemap data lives one level up in [`../maps/`](../maps/):
`admin1_boundary_lines.json` / `admin0_boundary_lines.json` (state/province
and international borders), `land_slim.json` (coastline), and
`washington_roads.geojson` / `oregon_roads.geojson` / `idaho_roads_north.geojson`
(highways — one file per state, no separate/duplicate regional extract).
US state lines in `admin1_boundary_lines.json` are Census TIGER/Line
boundaries (not Natural Earth's 10m generalization), so they track rivers
like the WA/OR border tightly instead of visibly cutting corners — see
Notes. The Ingalls Weather logo lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

## Notes

- The color scale (`TEMP_COLOR_TABLE` in `build_map.py`) is a fixed
  Kelvin-to-RGB curve, not rescaled to each map's min/max — the same color
  always means the same absolute temperature across every map this script
  renders. The colorbar sits below the map, centered, with Fahrenheit ticks
  on the bottom edge and Celsius ticks on the top edge (both are the same
  underlying Kelvin scale, via `secondary_xaxis`) and only draws the slice
  of the table actually visible that day.
- City labels show that spot's forecast value on a second line, sampled
  from the resampled grid, tucked in tight below the name via points-based
  offsets (constant regardless of map scale) rather than degrees.
- Borders are drawn from dedicated boundary-*line* datasets
  (`admin1_boundary_lines.json` / `admin0_boundary_lines.json`), not from
  state/country polygon outlines -- polygon-outline datasets simplify each
  polygon independently, so adjacent shapes' outlines drift apart at
  shared borders (a jagged double line at this map's zoom level); the
  line datasets store each border once, so neighboring regions share
  identical vertices. US state lines are Census TIGER/Line boundaries
  (full legal-boundary precision, e.g. following the Columbia River's
  actual channel rather than Natural Earth's 10m generalization of it),
  merged into a single deduplicated line network the same way and
  simplified to ~20m tolerance -- finer than the map ever resolves, but
  far smaller than TIGER's raw ~1m vertices. International (admin0) and
  Canadian provincial lines are still Natural Earth 10m, since TIGER only
  covers the US.
- **Basemap raster caching**: the coastline/admin-line/roads overlay is
  the same on every run -- only the temperature raster underneath
  actually changes. Redrawing it from vector data (motorway + trunk
  roads alone: ~30,000 line segments) was measured at ~18-21s of this
  project's ~22-27s total render, so `build_map.py` now renders it once
  into a cached raster under `basemap_cache/` and `ax.imshow()`s it back
  on every subsequent run -- a warm run is ~5-6s instead of ~22-27s.
  Unlike the REGIONS-dict map projects (`droplet/columbia-basin-lightning-map`
  etc.), this project has one fixed extent, so there's a single cache
  entry (`overlay.png`), not one per region -- and unlike those
  projects' *opaque* basemap raster (drawn first, everything else on
  top), this one is captured with a **transparent** background and
  drawn *on top* of the live temperature `imshow()` layer, since that's
  where the coastline/roads sit in this map (see `_get_basemap_overlay()`
  for the "outline only, over the color" design and how the transparency
  is captured/preserved). The cache key
  (`_basemap_cache_key()`) hashes the map's own extent/figure params
  plus the `(mtime, size)` of every static `../maps/` file the overlay
  reads from, so regenerating a shared `maps/` file self-invalidates the
  cache automatically on the next run. Deleting `basemap_cache/` entirely
  is always safe; it just costs one slow rebuild on the next run. Not
  committed to git, same as the rendered output PNGs.
- The coastline (`land_slim.json`, the same layer `droplet/columbia-basin-alerts-map`
  uses for its land fill) is drawn outline-only here, with no fill, so it
  traces the Puget Sound without covering up the temperature color over
  water. Highways are motorway + trunk from the WA/OR/ID road files, styled
  the same pastel blue/orange as `droplet/columbia-basin-alerts-map`, and drawn on
  top of the state/international border lines rather than under them.
- Every source's native grid -- wm6-3km's and HRRR's curvilinear projected
  grid, IFS/AIFS's regular 0.25° lat/lon grid -- is cropped to the map bbox
  then resampled onto the same padded regular lat/lon grid before rendering
  (`resample_to_regular_grid()`), so every source renders through identical
  downstream code regardless of its native projection. The padding isn't
  just cosmetic: rendering a curvilinear grid directly leaves a stripe of
  missing data at the corner of the map frame, and the resampled grid
  itself has to be padded past the plotted extent (`RESAMPLE_PAD_DEG`) too,
  or the same gap reappears -- cartopy's `imshow` warps the raster into the
  map projection by inverse-projecting each screen pixel back to lon/lat
  and sampling the source array, and right at the requested extent's edge
  that lookup can land a hair outside the source array's bounds and get
  masked out.
- HRRR's GRIB2 longitude is 0-360°; it's converted to -180..180° before
  cropping, same convention as everything else in this script.
- The `low` metric's 2am-9am window is a same-calendar-day approximation,
  not a true overnight low spanning the previous evening into this
  morning's sunrise — matches how `high`'s daytime window avoids fetching
  all 24 hourly grids, at the cost of missing lows that occur right around
  midnight.
- The LON range is widened symmetrically beyond `droplet/columbia-basin-alerts-map`'s
  original extent so the rendered frame fills to the title's left margin
  and mirrors it on the right, rather than sitting centered with unused
  space on both sides. Just picking a wider degree box doesn't reliably
  land on that outcome: cartopy shrinks the axes to preserve the
  projection's true geographic aspect ratio within `AXES_RECT`, so how
  much frame-width-per-degree that produces isn't obvious ahead of time.
  The actual `LON_MIN`/`LON_MAX` values were derived by rendering once,
  measuring the frame's actual left/right pixel margins (a black-pixel row
  scan) and the title's left inset, then solving for the scale factor that
  makes the frame width equal `image_width - 2 * title_inset_px`.
- `fire` and `min_rh` need all 24 local hours of the target date
  (`fetch_wm6_3km_24h()`), but a same-day request's earliest hours can
  already be in the past relative to the current run's `forecast_zero` --
  those hours are skipped (with a console note) rather than erroring, and
  the day's peak/lowest value is reduced over whichever hours remain.
- wm-6-3km's forecast horizon is short (currently 72 hours); HRRR's is ~48
  hours (18 for non-synoptic-hour init cycles, `select_hrrr_run()` picks
  whichever recent cycle actually covers the requested window); IFS/AIFS
  reach 15 days — `--date` only works within whichever source's horizon.
- Herbie caches downloaded GRIB2 subsets under `~/data/<model>/` (its
  default `save_dir`, outside this repo) rather than this project's own
  `data/`.
