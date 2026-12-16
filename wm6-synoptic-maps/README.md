# WM-6 Synoptic Maps

Styled single-valid-time maps from WindBorne's WeatherMesh-6 (WM-6) global model, ensemble mean unless noted: 500 mb heights and wind, 850 mb temperature and heights, MSLP with 3-hour precipitation (a wide Northeast Pacific frame and a tighter Pacific Northwest frame with a snow color table on high terrain), and total precipitable water. Each script fetches its own fields live and saves a snapshot in `output/` (prefixed with the map's name) that `--file` can re-render without re-fetching.

| Graphic | Scripts |
|---|---|
| [500 mb heights and wind](#500-mb-heights-and-wind) | `build_500mb_map.py` |
| [850 mb temperature and heights](#850-mb-temperature-and-heights) | `build_850mb_map.py` |
| [MSLP and precipitation, Northeast Pacific](#mslp-and-precipitation-northeast-pacific) | `build_mslp_precip_map.py` |
| [MSLP and precipitation, Pacific Northwest](#mslp-and-precipitation-pacific-northwest) | `build_pnw_mslp_precip_map.py` |
| [Total precipitable water](#total-precipitable-water) | `build_tpw_map.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## 500 mb heights and wind

One-off styled map of 500 mb geopotential height and wind speed, from
WindBorne's WeatherMesh-6 global ensemble mean, for a single valid time.
Domain is centered on Portland, OR and wide enough north to reach SE
Alaska (Ketchikan/Sitka/Juneau) -- the Northeast Pacific, US West Coast,
Great Basin, and Western Canada in one frame. Rendered under Lambert
Conformal Conic, same projection choice (and same reasoning -- see that
map's README) as
[`build_tpw_map.py`](build_tpw_map.py), re-derived for
this map's own wider-than-tall domain: inverse-transforming the rendered
frame's actual corner pixels back to lon/lat shows the top corners need
~18.3 deg of extra longitude beyond `LON_MIN`/`LON_MAX` and the bottom
edge dips ~4.1 deg south of `LAT_MIN` at its corners, both comfortably
inside `FETCH_PAD_LON_DEG`/`FETCH_PAD_LAT_DEG`.

Heights are contoured every 6 dam (60 m -- the standard synoptic 500 mb
analysis interval, and the user-requested one), labeled with the
conventional truncated 3-digit dam value (e.g. "564" for 5640 m).
Wind speed is shaded in a varied purple ramp starting at 30 kt, fading in
by alpha between 30 and 40 kt (rather than switching on hard at the
floor) so the basemap still shows through faintly right at the edge of
the shaded band -- same fade-in technique as the TPW map's moisture
field, see `WIND_ALPHA_FADE_END_KT`.

### Usage

```bash
bash setup.sh                       # first time / fresh environment only
export WB_API_KEY=...
python build_500mb_map.py --date 2026-08-22 --hour 0      # 2026-08-22 00Z
python build_500mb_map.py --file output/snapshot_500mb_2026-08-22_00z.npz  # re-render without re-fetching
```

`--date`/`--hour` are UTC (500 mb charts are conventionally labeled in Z
time, unlike the TPW map's Pacific-local default) -- `--hour` accepts any
0-23 but 0/6/12/18 (standard synoptic hours) are the sensible choices.
WM-6's global gridded product publishes 3-hourly steps, so the map is
titled off whichever step actually comes back rather than the exact hour
requested.

### Data source

WindBorne WeatherMesh-6 (global, 0.25 deg), ensemble mean of `geopotential`,
`wind_u`, and `wind_v` at 500 hPa, via the WindBorne gridded forecast API
(`WB_API_KEY` required -- get one at
https://app.windbornesystems.com/api_tokens). Geopotential height is
computed from geopotential by dividing by standard gravity
(`STANDARD_GRAVITY`, 9.80665 m/s^2); wind speed is `hypot(wind_u, wind_v)`
converted from m/s to knots.

Fetches an archived run's presigned URL the same way as
[`build_tpw_map.py`](build_tpw_map.py)'s `fetch_wm6_fields()`
(see that README for the full explanation of why -- WM-6 archives a run
shortly after it finishes, at which point only the complete ~2 GB
per-forecast-hour file is servable, so this uses `remotezip` range
requests to pull just the needed zarr entries instead of the whole
archive). One difference from that map: `geopotential`/`wind_u`/`wind_v`
are *pressure-level* variables (25 levels, 10-1000 hPa), and WindBorne's
public docs don't specify how a multi-level variable is laid out inside
the archived Zarr file -- `fetch_pressure_level_field()` in `build_500mb_map.py`
tries a level-specific array first (e.g. `ensemble_mean/geopotential_500`),
then falls back to a single 3D `(level, lat, lon)` array plus a level
coordinate array (trying several likely coordinate names), and raises a
clear error listing everything actually found under `ensemble_mean/` if
neither guess matches. This was written and the rendering pipeline
validated end-to-end against a synthetic snapshot (no `WB_API_KEY` was
available in the environment this was built in) -- the first real fetch
is what actually confirms which archive layout WM-6 uses; if it hits the
fallback error, paste the printed array listing back and the fetch logic
can be adjusted to match.

### Files

- `build_500mb_map.py` -- fetches the ensemble-mean 500 mb geopotential/wind_u/
  wind_v grids for the requested UTC date/hour and renders the map. Map
  domain, height contour interval, and the wind color table are all
  defined near the top -- edit directly to adjust.
- `requirements.txt` / `setup.sh` -- Python + system dependencies (cartopy
  needs GDAL, which only installs via apt, not pip). Identical to
  `build_tpw_map.py`'s.

Shared basemap data lives one level up in [`../maps/`](../maps/):
`countries_slim.json` (full US/Canada/Mexico country polygons -- used here
instead of `land_slim.json`, which is clipped to the Pacific Northwest and
doesn't reach SE Alaska), `states_lakes_slim.json`, and
`admin0_boundary_lines.json`.

Output PNG (and, unless rendering from `--file`, a `.npz` snapshot of the
fetched grid) lands in `output/`.

## 850 mb temperature and heights

One-off styled map of 850 mb temperature (shaded) and geopotential height
(contoured) over the Pacific Northwest for a single valid time, from
WindBorne's WeatherMesh-6 global ensemble mean, with "L" markers at closed
850 mb height lows. The domain (`LON_MIN`..`LAT_MAX`) runs a bit wider than
[`../dew-point-storm-map/`](../dew-point-storm-map/)'s BC/WA/OR/ID frame so
offshore lows and the northern Rockies side of the pattern stay in view.
Rendered under Lambert Conformal Conic, same as
[`build_tpw_map.py`](build_tpw_map.py).

- **Temperature shading** uses Ingalls Weather's standard temperature color
  table -- the same fixed Kelvin-to-RGB curve as
  [`../columbia-basin-temps/`](../columbia-basin-temps/), copied verbatim,
  so a given color means the same absolute temperature on both maps. The
  colorbar shows only the slice of the table visible on the map (rounded
  out to 5 °C), Celsius on the bottom (the upper-air convention) with
  Fahrenheit mirrored on top.
- **Height contours** every 30 m (3 dam, the standard 850 mb interval),
  labeled in dam, drawn black so they stay legible over the table's dark
  cold end. Labels come from a second, invisible contour pass over just the
  visible box: `clabel()` on the padded full grid often put a contour's only
  label out in the off-screen padding.
- **Lows** come from `find_height_lows()`: the same sliding-minimum +
  prominence filter as the TPW map's `find_pressure_extrema()` (a center has
  to sit at least one contour interval below its wider surroundings), plus
  a dedupe step. WM-6's quantized output can leave several separate cells
  tied at a low's exact minimum, which drew three stacked "L"s on one low
  before that step was added. Each "L" carries its central height in dam.

### Usage

```bash
bash setup.sh                       # first time / fresh environment only
export WB_API_KEY=...
python build_850mb_map.py                 # tomorrow, 12:00 PM Pacific
python build_850mb_map.py --date 2026-10-30 --hour 5
python build_850mb_map.py --file output/snapshot_850mb_2026-10-30_12.npz  # re-render without re-fetching
```

`--date` is local (Pacific) time, default tomorrow. `--hour` is the local
target hour (0-23), default 12. WM-6 publishes 3-hourly steps, so the map
is titled off the step that actually comes back (both local and UTC valid
times are shown).

### Data source

WindBorne WeatherMesh-6 (global, 0.25 deg), ensemble mean of
`temperature_850` (K) and `geopotential_850` (m²/s², divided by g for
geopotential height in m), via the WindBorne gridded forecast API
(`WB_API_KEY` required). Fetched exactly like the TPW map: the archived
run's full per-hour zarr zip is opened via presigned URL and only the
needed arrays are range-requested with `remotezip` (a few MB, not ~2 GB).
See [`README.md`](README.md)
for the details. This domain doesn't come near the antimeridian, so that
map's unwrapped crop and split `imshow` workarounds aren't needed here.

### Files

- `build_850mb_map.py` -- fetches the grids and renders the map. Domain, contour
  interval, and color table are defined near the top.
- `requirements.txt` / `setup.sh` -- same dependencies as the TPW map.

Output PNG (and, unless rendering from `--file`, a `.npz` snapshot of the
fetched grid) lands in `output/`.

## MSLP and precipitation, Northeast Pacific

One-off styled map of mean sea level pressure and 3-hour accumulated
precipitation, from WindBorne's WeatherMesh-6 global ensemble mean, for a
single valid time. Same domain, projection, and basemap styling
(including the major-lakes layer) as
[`build_500mb_map.py`](build_500mb_map.py) -- centered on
Portland, OR, wide enough north to reach SE Alaska.

MSLP is contoured every 4 hPa (the standard surface-analysis interval),
with the single deepest low in view marked with a red "L"
(`find_major_low()` -- a plain global minimum within the visible bbox,
not a general multi-center detector, since this map only ever marks the
one dominant low). Precipitation is shaded in a smooth blue -> purple ->
red -> white gradient spanning 0.01-1.5 in, labeled in inches; WM-6's
data comes back in mm, converted only for the color-mapping thresholds
(`PRECIP_MM_STOPS`, derived from `PRECIP_IN_STOPS`).

The domain can be overridden per-render with `--lon-min`/`--lon-max`/
`--lat-min`/`--lat-max` (all four together) for a one-off zoomed view --
e.g. onto a specific storm -- without touching the module-level
`LON_MIN`/`LON_MAX`/`LAT_MIN`/`LAT_MAX`, which stay the project's
standing Portland-to-SE-Alaska default.

### Usage

```bash
bash setup.sh                       # first time / fresh environment only
export WB_API_KEY=...
python build_mslp_precip_map.py --date 2026-09-02 --hour 0      # 2026-09-02 00Z
python build_mslp_precip_map.py --file output/snapshot_mslp_2026-09-02_00z.npz  # re-render without re-fetching
```

`--date`/`--hour` are UTC, same convention as
[`build_500mb_map.py`](build_500mb_map.py).

### Data source

WindBorne WeatherMesh-6 (global, 0.25 deg), ensemble mean of
`pressure_msl` (Pa, converted to hPa) and `total_precipitation_3h` (mm,
used as-is). Both are archived as flat `(lat, lon)` arrays under
`ensemble_mean/` -- confirmed directly against a real archive while
building this, so unlike
[`build_500mb_map.py`](build_500mb_map.py)'s pressure-level
fields there was no array-layout guesswork needed here.
`total_precipitation_3h`'s `long_name` ("ensemble mean of total
precipitation 3 hour") doesn't explicitly document direction, but its
value is treated as the accumulation over the 3 hours *ending* at the
requested valid time -- the standard NWP convention (matches e.g. GFS's
3-hourly APCP) and the one "3-hour precip for a given valid time" implies.

Fetches an archived run's presigned URL the same way as
[`build_tpw_map.py`](build_tpw_map.py)'s
`fetch_wm6_fields()` (see that README for the full explanation of why).

### Files

- `build_mslp_precip_map.py` -- fetches the ensemble-mean MSLP/precip grids for the
  requested UTC date/hour and renders the map. Map domain, MSLP contour
  interval, and the precip color table are all defined near the top --
  edit directly to adjust.
- `requirements.txt` / `setup.sh` -- identical to
  `build_500mb_map.py`'s.

Shared basemap data lives one level up in [`../maps/`](../maps/). Output
PNG (and, unless rendering from `--file`, a `.npz` snapshot) lands in
`output/`.

## MSLP and precipitation, Pacific Northwest

One-off styled map of MSLP isobars and 3-hour precipitation for a single
valid time, from WindBorne's WeatherMesh-6 global model. The domain matches
[`../dew-point-storm-map/`](../dew-point-storm-map/): Prince George BC (N),
Bella Coola BC (W), Winnemucca NV (S), Yellowstone WY (E). Precip is drawn
on a ~3 km terrain grid. Where that terrain sits at or above the model's
freezing level, it gets a snow color table (ice blue to violet) in place
of the rain one (green, yellow, red). So a frontal band crossing the Coast
Mountains or Cascades shows snow on the ridges and rain in the valleys and
fjords, at terrain resolution rather than the model's ~28 km.

The basemap is the same terrain, hillshaded over the pastel land fill from
`build_tpw_map.py`. The precip shading fades in from fully
transparent at 0.01" to nearly opaque by 0.05", and the hillshade
multiplies through it at reduced strength. Its strength eases along with
that fade. A hard switch at the 0.01" floor drew a visible brightness step
across flat terrain.

### Usage

```bash
bash setup.sh                       # first time / fresh environment only
export WB_API_KEY=...
python build_pnw_mslp_precip_map.py                                   # tomorrow, 12z
python build_pnw_mslp_precip_map.py --valid 2026-10-25T06             # deterministic (default)
python build_pnw_mslp_precip_map.py --valid 2026-10-25T06 --product mean   # ensemble mean
python build_pnw_mslp_precip_map.py --file output/snapshot_pnw_mslp_det_2026-10-25T06.npz  # re-render without re-fetching
```

`--valid` is in UTC, `YYYY-MM-DDTHH`, and must be a multiple of 3 hours
(WM-6 publishes 3-hourly steps). The title shows the local (Pacific) time.
The precip is the 3 hours ending at the valid time.

#### Deterministic vs. ensemble mean

`--product det` is the default. Averaging the ensemble's bands, each in a
different place, smears 3-hour precip into a broad, light field. On the
2026-10-25 06z test case the mean peaked at 0.14" and the deterministic
run at 1.9". That washes out the terrain-driven rain/snow split this map
is built to show. `--product mean` is still there, and it's the better
central estimate at long leads.

### Freezing level

WM-6 has no freezing-level field, so `compute_freezing_level()` derives one
per grid column from the chosen product's temperature and geopotential on
17 pressure levels (1000 to 300 hPa). It takes the *highest* 0 °C crossing,
interpolated linearly between the bracketing levels. That's the same
definition as GFS's `HGT:0C isotherm`, and it means a shallow surface cold
pool under a warm layer doesn't pull the freezing level down to the valley
floor. A column that's subfreezing top to bottom counts as snow everywhere.
The freezing level is interpolated bilinearly onto the terrain grid and
compared against terrain height directly. Ocean cells compare at sea
level, not their bathymetric depth.

This is the freezing level, not a snow level. Snow usually reaches about
1,000 ft below it, so the snow shading errs low (if anything, too little
snow). It's also a pure terrain-vs-temperature split, with no surface
p-type: WM-6's `p_type` field sits at the model's own ~28 km terrain, which
would defeat the point of the 3 km grid.

### Data sources

- **WindBorne WeatherMesh-6** (global, 0.25°): `total_precipitation_3h`
  (already in mm per the array's zarr `units` attribute, not meters as
  ERA5/IFS store it), `pressure_msl`, and `temperature_*`/`geopotential_*`
  at each level. Fetched with the same presigned-URL + `remotezip`
  range-request approach as `build_tpw_map.py` (see that README),
  pulling 36 arrays out of the ~2 GB per-hour file. `WB_API_KEY` is
  required.
- **NOAA NCEI ETOPO 2022** (60 arc-second surface elevation), via NCEI's
  THREDDS OPeNDAP server, block-averaged 2×2 to 2 arc-minutes. That's about
  3.7 km N-S and 2.5 km E-W at 47° N. It's cached at
  [`../maps/pnw_terrain_3km.npz`](../maps/) (int16 meters, about 0.7 MB,
  covering 131°W to 106°W and 37°N to 58°N). If that file is missing,
  `fetch_terrain()` regenerates it (about 20 MB of transfer).

MSLP isobars, the L/H markers (`find_pressure_extrema()`), the city list
and the PlateCarree framing all follow the TPW map and the dew-point map.
The pressure-center separation drops to 4° from 6° for this smaller
domain.

### Files

- `build_pnw_mslp_precip_map.py`: fetches the grids for the requested valid time and
  renders the map. The domain, color tables and hillshade strengths are
  defined near the top. Edit them there to adjust.
- `requirements.txt` / `setup.sh`: Python and system dependencies (cartopy
  needs GDAL, which only installs via apt) plus the Poppins font.

Output PNG (and, unless rendering from `--file`, a `.npz` snapshot of the
fetched grids) lands in `output/`.

## Total precipitable water

One-off styled map of total precipitable water (TPW, i.e. total column
water vapour), overlaid with MSLP isobars, for a single valid time, from
WindBorne's WeatherMesh-6 global ensemble. Domain runs from Hawaii (SW) to
central Alberta/
Saskatchewan (NE) -- the North Pacific, US West Coast, Great Basin, and
Western Canada in one frame. Rendered under Lambert Conformal Conic (the
standard NOAA/NWS projection for regional weather maps -- conformal,
shows the earth's actual curvature via converging meridians and bowed
parallels) rather than a flat PlateCarree rectangle; see build_map()'s
comment on projection choice for why that's a real tradeoff at this
domain's size, not just an aesthetic pick (compared against five other
curved projections -- NearsidePerspective, Orthographic, Stereographic,
AzimuthalEquidistant, Gnomonic -- all show the same shape gap, since it's
a function of this domain's angular width, not the specific projection).
The fetch/basemap-clip padding is deliberately asymmetric and generous in
longitude (see `FETCH_PAD_LON_DEG`) to fill in that gap with real,
correctly-located data -- meridians converge toward the pole, so the same
rectangular lon/lat crop that reaches the frame's edges at the domain's
south end falls well short at the north end, and simply padding a few
degrees in every direction (as earlier passes at this map did) doesn't
fix that. Unlike a true perspective/satellite-view projection (which has
a hard horizon cutoff), LambertConformal is conic and has no such limit
-- inverse-transforming the frame's actual corner pixels back to lon/lat
gives a real, finite answer even there, so with enough padding the
corners really do fill in completely (not just mostly); see
`imshow_antimeridian_safe()` for the other half of making that work, once
the padding was wide enough to actually cross the antimeridian. The
bottom two corners need the same treatment along the other axis: the
bounding rectangle's bottom edge dips *below* `LAT_MIN` out at its left/
right corners (worst case ~3.4 deg, versus only ~0.02 deg *above*
`LAT_MAX` at the top corners), so `FETCH_PAD_LAT_DEG` is sized off that
south-corner case rather than the smaller, more visually-obvious-seeming
top one. The color
table runs 0.5"-3.5" TPW, power-law spaced so the middle color lands on
1.5" rather than the range's literal midpoint (2.0") -- more of the
ramp's color variation falls across the more common lower/moderate range,
with the upper range comparatively compressed (see `TPW_IN_MID`).

Land (`LAND_COLOR`, pastel yellow) and ocean (`OCEAN_COLOR`, pastel blue)
are both drawn as a plain basemap fill beneath the TPW field, which fades
in by alpha rather than switching on/off hard at its 0.5" floor -- fully
transparent below it, ramping up to fully opaque by 0.75"
(`TPW_ALPHA_FADE_END_IN`) -- so sparse/dry areas still read as a real map
(dry land vs. dry ocean) instead of blank space, with the TPW color
easing in on top as it picks up. The land fill uses its own loader,
`load_countries_filled()`, rather than reusing `load_countries()`'s
boundary-only geometries: filling those with `facecolor` looked right
almost everywhere, but wherever `MAP_CLIP_BOX` actually cuts a country
open (this domain's northern edge, running through Canada), matplotlib
auto-closes that clipped-open boundary line with a straight chord for
fill purposes -- a diagonal bite out of the land fill near the box edge,
even though the country's actual polygon has real area all the way out to
the box. `load_countries_filled()` clips the polygon itself (keeping
area) instead of its boundary, so the fill reaches the box edge cleanly.

MSLP isobars are drawn on top of everything else (TPW shading and
basemap alike) so they stay legible everywhere, contoured every 4 hPa
(`MSLP_CONTOUR_INTERVAL_HPA`, the standard surface-analysis interval) at
whatever levels the map's actual MSLP range crosses -- unlike the TPW
color table, there's no fixed scale to keep consistent map to map, so the
levels are computed from the data itself each render. `ax.contour()`
handles this domain's antimeridian-crossing, `CENTER_LON`-unwrapped
longitude array without the per-segment splitting `imshow_antimeridian_safe()`
needs, since it transforms each contour vertex through the CRS directly
rather than warping a raster extent.

Surface pressure centers get "L"/"H" markers (red/blue) via
`find_pressure_extrema()`: a sliding min/max filter finds local extrema in
the native-resolution MSLP grid, then a prominence check against a much
wider local-mean window keeps only extrema that clear a full
`MSLP_CONTOUR_INTERVAL_HPA` -- i.e. extreme enough that a drawn isobar
could plausibly close a loop around them. Without that filter, this
field's small terrain-driven MSLP-reduction ripples over the Great
Basin/Rockies -- real local extrema in the strict sense, but not backed by
any actual closed isobar -- got marked just as readily as genuine synoptic
centers, which read as a labeling bug rather than real features. The
letters use Baloo 2 Bold (`BALOO_BOLD_PATH`) rather than this map's usual
Poppins -- at the size a single big letter gets drawn here, Poppins'
fairly square letterforms read differently than Baloo 2's genuinely
rounded, chunky ones, and it's a true bold weight where Poppins only has
Regular/Medium installed. Unlike Poppins (which `setup.sh` installs
system-wide from Google Fonts on every fresh environment), Baloo 2 is
checked into `../assets/fonts/` and loaded directly by path -- it only
ships as a variable font upstream, with no static per-weight file
`setup.sh`'s Poppins step could've grabbed the same way, so committing
the one pre-built static instance this map needs means rendering doesn't
depend on Google Fonts being reachable at setup time.

### Usage

```bash
bash setup.sh                       # first time / fresh environment only
export WB_API_KEY=...
python build_tpw_map.py                 # tomorrow, 12:00 PM Pacific
python build_tpw_map.py --date 2026-07-30 --hour 12
python build_tpw_map.py --file output/snapshot_tpw_2026-07-30_12.npz  # re-render without re-fetching
```

`--date` is local (Pacific) time, default tomorrow. `--hour` is the local
target hour (0-23), default 12 (noon). WM-6's global gridded product
publishes 3-hourly steps, so the map is titled off whichever step actually
comes back (e.g. requesting `--hour 12` can render titled "11:00 AM PT" if
that's the nearest available step) rather than the exact hour requested.

### Data source

WindBorne WeatherMesh-6 (global, 0.25 deg), ensemble mean of
`total_column_water_vapour` and `pressure_msl`, via the WindBorne gridded
forecast API (`WB_API_KEY` required -- get one at
https://app.windbornesystems.com/api_tokens).

Every run this was built against had already moved to archived storage by
the time it was fetched (WM-6 archives a run shortly after it finishes),
at which point the API's `variable=`/`include_distribution=` filtering is
rejected outright and only the complete per-forecast-hour file (every
variable, level, and product -- deterministic, ensemble mean/std, members,
percentiles -- roughly 2 GB compressed) is servable, via a presigned URL
(`as_url=true` with `variable=all`). `fetch_wm6_fields()` in `build_tpw_map.py`
avoids pulling that whole archive: it uses
[`remotezip`](https://github.com/gtsystem/python-remotezip) to make HTTP
range requests against the presigned URL for just the handful of zarr
entries this map needs (the latitude/longitude coordinate arrays and the
TCWV/MSLP ensemble-mean fields, both pulled from the same remote-zip
session since they come out of the same archived run), a few MB total
instead of ~2 GB, then decodes them with `zarr` from a small local
directory built to mirror those entries' paths (zarr's own codec pipeline
handles WM-6's zstd/blosc + zarr v3 sharding-indexed encoding; no manual
codec work needed). MSLP comes back from the archive in Pa and is
converted to hPa right after cropping.

WM-6 (global) is a plain regular 0.25 deg lat/lon grid, unlike the
curvilinear native grids `wm6-3km`/HRRR fetches use elsewhere in this
repo, so the map bbox crop is a direct index slice -- no `griddata`
resampling step needed to handle a curvilinear source. The crop's
longitude bounds are unwrapped around `CENTER_LON` before comparing
against `LON_MIN`/`LON_MAX` (rather than compared as plain -180..180
values), so `FETCH_PAD_LON_DEG`'s generous padding can cross the
antimeridian -- as it does for this map's domain -- without the crop
window splitting into two disjoint, wrongly-ordered pieces. Both fields
are then upsampled (`resample_to_finer_grid()`, linear interpolation via
`RegularGridInterpolator`) to a finer grid before rendering, since WM-6's
native ~28 km spacing is coarser than a screen pixel at this map's zoom
level and would otherwise look blocky (TPW) or faceted (MSLP contours)
once warped into the curved LambertConformal view (a separate step from
the crop/upsample, which is why `scipy` is a dependency -- see
`requirements.txt`).

Rendering that antimeridian-crossing data needs its own workaround:
`ax.imshow(..., extent=[...])` silently fails to warp the portion of an
extent that falls outside standard -180..180 (cartopy's `img_transform`
assumes a plain-range source), which left a blank gap even though the
fetched data was right there. `imshow_antimeridian_safe()` converts back
to standard signed longitude and splits into one `imshow` call per
contiguous piece wherever that wraps, with a small deliberate overlap
between pieces (harmless -- it's the same data on both sides) to paper
over a hairline antialiasing seam at the join.

Country/state/border-line basemap geometries are clipped to the map's bbox
(`MAP_CLIP_BOX`) and densified (`shapely.segmentize`) before being handed
to cartopy: at this domain's size, a real, mostly-straight-in-lon/lat run
like the US/Canada border tracking the 49th parallel for ~2000 km can be
represented with very few vertices, which is fine under PlateCarree but
draws as a visibly wrong straight chord once reprojected into
LambertConformal's curved view without enough intermediate points to bend
along.

### Files

- `build_tpw_map.py` -- fetches the ensemble-mean TPW/MSLP grids for the
  requested local date/hour and renders the map. Map domain and the color
  table are both defined near the top -- edit directly to adjust.
- `requirements.txt` / `setup.sh` -- Python + system dependencies (cartopy
  needs GDAL, which only installs via apt, not pip).
- `basemap_cache/` -- not committed, gitignored, and needs no manual setup
  -- caches two rasters (the land fill drawn beneath the TPW field, and
  the country/state/admin0 line overlay drawn above it) so a normal run
  doesn't re-render either from vector data every time. Self-invalidating;
  see `../columbia-basin-temps/README.md`'s "Basemap raster caching" Notes
  entry for the technique -- this project needs two cached layers instead
  of one since, unlike that project, it has static content on *both*
  sides of the live data (land fill below, borders above).

Shared basemap data lives one level up in [`../maps/`](../maps/):
`countries_slim.json` (full US/Canada/Mexico country polygons -- used
here instead of `land_slim.json`, which is clipped to the Pacific
Northwest and doesn't reach Hawaii), `states_lakes_slim.json` (state/
province polygons, lakes excluded), and `admin0_boundary_lines.json`
(international border line dataset). The Baloo 2 Bold font used for the
L/H markers lives in [`../assets/fonts/`](../assets/fonts/), alongside the
shared logo.

Output PNG (and, unless rendering from `--file`, a `.npz` snapshot of the
fetched grid) lands in `output/`.
