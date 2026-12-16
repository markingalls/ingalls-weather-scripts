# Pacific Northwest Freeze Climatology Maps

Four station-dot climatology maps over the same BC/WA/OR/ID domain, all from GHCN-Daily daily lows (a freeze is a low of 32°F / 0°C or colder): the average first fall freeze date, the average frost-free period, and how each has changed between 1961-1975 and 2006-2020. Each map has its own fetch script and data file; run the fetch once, then render as often as needed.

| Graphic | Scripts |
|---|---|
| [First freeze date](#first-freeze-date) | `build_first_freeze_map.py`, `fetch_first_freeze.py` |
| [First freeze change](#first-freeze-change) | `build_first_freeze_change_map.py`, `fetch_first_freeze_change.py` |
| [Frost-free days](#frost-free-days) | `build_frost_free_days_map.py`, `fetch_frost_free_days.py` |
| [Frost-free days change](#frost-free-days-change) | `build_frost_free_days_change_map.py`, `fetch_frost_free_days_change.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## First freeze date

A styled climatology map covering the same BC/WA/OR/ID (+ slivers of
NV/MT/WY) domain as [`../dew-point-storm-map/`](../dew-point-storm-map/):
each GHCN-Daily station's 1991-2020 average date its daily low
temperature first drops to ≤32°F (0°C) after July 1, plotted as a
cool-to-warm colored dot (purple/blue in August through orange/red in
December) at that station's own location — no interpolation or shading
between stations, just the stations themselves. Unlike the rest of this
repo's maps, there's no live model or observation fetch here — this is a
climatology, rebuilt only when you want a fresher 30-year window or
denser station coverage.

### Files

- `fetch_first_freeze.py` — discovers GHCN-Daily stations inside the domain
  bbox, pulls each one's daily TMIN for 1991-2020 from NOAA's Access Data
  Service, and writes `first_freeze_climatology.json`: per station, the mean/median day
  (as an offset from July 1, plus a formatted date) its first qualifying
  freeze occurred each year, and how many of the 30 years actually
  qualified.
- `build_first_freeze_map.py` — plots `first_freeze_climatology.json`'s stations as colored dots at
  their own locations and renders the map.
- `requirements.txt` / `setup.sh` — Python + system dependencies (cartopy
  needs GDAL, apt-only). `setup.sh` also installs the Poppins font used
  for map labels, since it isn't packaged for apt.

Shared basemap data lives one level up in [`../maps/`](../maps/):
`land_slim.json`, `states_lakes_slim.json`, `admin1_boundary_lines.json`,
`admin0_boundary_lines.json` — already clipped to US/Canada/Mexico,
including British Columbia.

The Ingalls Weather logo (bottom-left on the map) lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                              # first time / fresh environment only
python3 fetch_first_freeze.py               # writes first_freeze_climatology.json (~2-4 min)
python3 build_first_freeze_map.py                       # reads first_freeze_climatology.json, renders the map
python3 fetch_first_freeze.py --min-years 25  # stricter per-station completeness
python3 build_first_freeze_map.py --climatology data.json --out output/custom_name.png
```

`fetch_first_freeze.py` only needs re-running if you want to refresh the
climatology period or change the completeness threshold — it has nothing
to do with a specific forecast run, so a saved `first_freeze_climatology.json` is good
to re-render from indefinitely.

### Why GHCN-Daily instead of a gridded product, and why not ACIS

There's no single ready-made gridded "first freeze" product that spans
both the US and Canada: PRISM, NOAA's nClimGrid-Daily normals, and NCEI's
own published Freeze/Frost Normals table are all CONUS-only, and this
domain is half British Columbia. NASA/ORNL's Daymet *does* grid daily
Tmin at 1km across all of North America (US, Canada, Mexico in one file),
which would fill in the gaps between stations with real terrain-resolved
data instead of leaving them blank — but as of this writing Daymet's
data-serving backend has moved behind NASA's Earthdata Login (a free
account + token, not a paid one, but still something this script can't
provision on its own), so it was set aside in favor of a source with no
auth step at all.

[`../tri-cities-temp-chart/`](../tri-cities-temp-chart/)'s climatology
uses ACIS (the backend behind xmacis.rcc-acis.org), but ACIS's station
coverage into BC is thin/uncertain, whereas GHCN-Daily — NOAA's global
daily archive — ingests Environment and Climate Change Canada's own
station reports alongside NOAA's, so the same query against the same
backend picks up both sides of the border (confirmed by inspecting the
returned station IDs: both `US*` and `CA*` prefixes come back from a
single request to NCEI's Access Data Service).

### Methodology notes

- **Station discovery**: GHCN-Daily's published `ghcnd-stations.txt` /
  `ghcnd-inventory.txt` metadata files, filtered to stations inside the
  domain bbox whose TMIN inventory span plausibly overlaps 1991-2020
  (firstyear ≤1995, lastyear ≥2018 — a loose prefilter; a station's real
  completeness is checked against its actual fetched daily values, not
  just this inventory range, since the range doesn't guarantee no gaps
  within it). Around 1,400 candidate stations fall in this domain.
- **Daily readings** come from NCEI's Access Data Service
  (`dataset=daily-summaries`), batched ~50 station IDs per request
  (confirmed via manual testing that comma-separated station IDs in one
  request return each station's own rows correctly) rather than one
  request per station, to keep total request count reasonable. The
  service's date range is a single continuous span, so requesting "just
  July-December, every year" isn't directly expressible — the fetch
  spans the full `1991-07-01`..`2020-12-31` continuous range (pulling in
  each year's January-June too, discarded client-side) rather than
  issuing one request per year, trading roughly 2x bandwidth for far
  fewer HTTP requests. Readings are requested pre-converted to whole °F
  (`units=standard`) directly from the service, so no unit-conversion
  step happens client-side.
- **Per station, per year**: the first date on or after July 1 whose TMIN
  reading is ≤32°F, expressed as an offset in days from that year's July
  1 (0-183) rather than an absolute day-of-year — this sidesteps the
  leap-year day-of-year misalignment (Dec 31 is day 366 in a leap year,
  365 otherwise) that would otherwise skew an average taken across leap
  and non-leap years.
- A station is kept only if at least `--min-years` (default 20) of the 30
  candidate years produced a qualifying freeze date — some low-elevation
  or coastal stations don't freeze at all in some years, and any station
  can have data gaps. Both mean and median day-offset are recorded;
  `build_first_freeze_map.py` plots the mean.
- **No interpolation**: `build_first_freeze_map.py` plots each station's own
  mean-offset value as a colored dot at that station's lon/lat — nothing
  is resampled onto a regular grid or shaded between stations. This is a
  deliberate departure from how the other maps in this repo (e.g.
  [`../dew-point-storm-map/`](../dew-point-storm-map/)) fill their whole
  domain with `scipy.interpolate.griddata`: a dense model grid is fair to
  interpolate across, but station coverage here is uneven enough, and
  elevation-driven enough, that a smoothed fill would visually claim more
  than the data supports (see the next bullet).
- **This is a set of station points, not a terrain-resolved grid** —
  treat it as a regional overview, not a precise local forecast.
  Elevation is the single biggest driver of frost timing in this domain
  (a few hundred feet of elevation gain can shift the real average date
  by a week or more), and station density thins out considerably away
  from valleys, airports, and populated areas — especially in interior BC
  and the Cascade/Rocky Mountain high country. Plotting only the actual
  station dots (each with a white halo for legibility against both the
  land fill and the color table's darker shades), rather than an
  interpolated surface, keeps the map honest about where the data is and
  isn't.
- **Color table** runs cool-to-warm as a stand-in for early-to-late:
  purple/blue (August, high mountain interior) through green/yellow
  (September-October) to orange/red (November-December, milder
  low-elevation and coastal areas), fixed day-offset control points in
  `DATE_COLOR_TABLE_OFFSET` (not rescaled per map, so a given shade
  always means the same calendar window across runs).
- Uses `PlateCarree`, same domain/figure geometry/aspect-ratio reasoning
  as [`../dew-point-storm-map/`](../dew-point-storm-map/) — see that
  project's README for why `NearsidePerspective` doesn't fit this bbox
  well.
- No lakes are shaded — `load_states()` drops lake features from the
  states/provinces dataset entirely (not just leaving them unfilled) so
  they don't get drawn as a false state/province border either.

## First freeze change

A styled climatology map, companion to
[`build_first_freeze_map.py`](build_first_freeze_map.py) (same domain, same
freeze definition, same GHCN-Daily source): each long-record station's
change in average first fall freeze date (daily low ≤32°F / 0°C) between
1961-1975 and 2006-2020, plotted as a diverging-colored dot at that
station's own location — blue where the freeze now arrives earlier than
it used to, red where it arrives later. No interpolation or shading
between stations, same reasoning as the sibling map.

### Files

- `fetch_first_freeze_change.py` — discovers GHCN-Daily stations inside the
  domain bbox with a real TMIN record spanning both 1961-1975 and
  2006-2020, pulls each period from NOAA's Access Data Service
  separately, and writes `first_freeze_change.json`: per station, each
  period's mean first-freeze day (as an offset from July 1) and the
  change between them.
- `build_first_freeze_change_map.py` — plots `first_freeze_change.json`'s stations as
  diverging-colored dots at their own locations and renders the map.
- `requirements.txt` / `setup.sh` — same as
  [`build_first_freeze_map.py`](build_first_freeze_map.py).

Shared basemap data lives one level up in [`../maps/`](../maps/). The
Ingalls Weather logo (bottom-left on the map) lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                              # first time / fresh environment only
python3 fetch_first_freeze_change.py               # writes first_freeze_change.json (~5-8 min)
python3 build_first_freeze_change_map.py                       # reads first_freeze_change.json, renders the map
python3 fetch_first_freeze_change.py --min-years 8   # looser per-period completeness
python3 build_first_freeze_change_map.py --climatology data.json --out output/custom_name.png
```

### Why two 15-year windows instead of one 30-year trend

1961-1975 and 2006-2020 are two clean, non-overlapping, equal-length
(15-year) windows near the start and end of GHCN-Daily's practical
station history in this domain, giving a "then vs. now" comparison
simple enough to compute as two independent means rather than a full
per-station linear regression across a noisy ~60-year daily series. This
is a snapshot of change between two eras, not a trend line — it says
nothing about whether the shift was gradual, stepped, or concentrated in
a few anomalous years within either window.

### Why far fewer stations than the sibling map

[`build_first_freeze_map.py`](build_first_freeze_map.py) only needs a
station to have ~20 of 30 years somewhere in 1991-2020, which around
1,400 stations in this domain satisfy. This map needs a station to have
real data on *both ends* of a ~60-year span (roughly 10 of 15 qualifying
years in 1961-1975 *and* 10 of 15 in 2006-2020) — only about 550
candidate stations even plausibly have that, and fewer still survive
after their actual daily values are checked. Long-running COOP
(volunteer/co-op observer) stations tend to survive this filter; newer
automated ASOS/AWOS airport stations, common at many modern
"first-freeze map" locations, generally don't have a 1960s-era record at
all. That's a real selection effect worth keeping in mind: this map's
station set skews toward stations that have been continuously observed
for six decades, not toward the same density/mix of stations the sibling
map shows.

### Methodology notes

- **Station discovery**: same `ghcnd-stations.txt` / `ghcnd-inventory.txt`
  approach as the sibling map, but filtered to TMIN inventory firstyear
  ≤1962 and lastyear ≥2019 (a loose prefilter for spanning both periods;
  real per-period completeness is checked against actual fetched daily
  values, not just this inventory range).
- **Daily readings**: same NCEI Access Data Service batching approach as
  the sibling map (`dataset=daily-summaries`, ~50 station IDs per
  request, `units=standard` for whole-°F readings with no client-side
  unit conversion) — but two separate fetches, one per period, each
  spanning only that period's own ~14.5 continuous years rather than one
  request covering the full 1961-2020 span (which would pull in ~30
  irrelevant intervening years per station).
- **Per station, per period, per year**: the first date on or after July
  1 whose TMIN reading is ≤32°F, expressed as an offset in days from that
  year's July 1 (0-183) — same leap-year-safe approach as the sibling
  map. A period's mean is only computed if at least `--min-years`
  (default 10) of its 15 candidate years produced a qualifying freeze
  date; a station is kept only if *both* periods clear that bar.
- **Change** is `recent_mean_offset_days - early_mean_offset_days`:
  positive means the average first freeze now falls later in the year
  than it did in 1961-1975 (a longer frost-free season, the more commonly
  expected direction under a warming climate); negative means earlier (a
  shorter frost-free season).
- **Color table**: fixed day-offset control points in
  `CHANGE_COLOR_TABLE_DAYS` (not rescaled per map, so a given shade always
  means the same day-count change across runs), diverging around 0 —
  blue for earlier, a light neutral tone near no change, red for later.
  The ±35-day endpoints were chosen from the actual fetched distribution
  (448 kept stations: mean +10.2d, median +9.0d, 5th/95th percentile
  about -4.6d/+31.5d) — wide enough to cover the bulk of stations with
  real contrast, while a handful of individual-station outliers out to
  -64d/+77d (thin/noisy records even after the completeness filter) get
  clipped to the table's end colors rather than stretching the whole
  scale to fit them.
- Same dot styling, station halo, figure geometry, `PlateCarree` domain,
  and no-lakes handling as
  [`build_first_freeze_map.py`](build_first_freeze_map.py) — see that
  project's README for the reasoning behind each. The dot/colorbar alpha
  is a bit higher here (0.55 vs. the sibling map's 0.4), since this map's
  diverging table sits closer to a light neutral tone near 0 and needs
  more saturation to stay legible.

## Frost-free days

A styled climatology map, companion to
[`build_first_freeze_map.py`](build_first_freeze_map.py) (same domain, same
station discovery, same GHCN-Daily source): each station's 1991-2020
average number of frost-free days — the span between the last spring
date and the first fall date its daily low temperature drops to ≤32°F
(0°C) — plotted as a sequentially-colored dot at that station's own
location, short (purple/blue, high mountain interior) to long (gold,
milder low-elevation and coastal areas). No interpolation or shading
between stations, same reasoning as the sibling map.

### Files

- `fetch_frost_free_days.py` — discovers GHCN-Daily stations inside the
  domain bbox (identical filter to
  [`build_first_freeze_map.py`](build_first_freeze_map.py)), pulls each
  one's full-calendar-year daily TMIN for 1991-2020 from NOAA's Access
  Data Service, and writes `frost_free_days_climatology.json`: per station, the
  mean/median number of frost-free days per year and how many of the 30
  years actually qualified.
- `build_frost_free_days_map.py` — plots `frost_free_days_climatology.json`'s stations as sequentially
  colored dots at their own locations and renders the map.
- `requirements.txt` / `setup.sh` — same as
  [`build_first_freeze_map.py`](build_first_freeze_map.py).

Shared basemap data lives one level up in [`../maps/`](../maps/). The
Ingalls Weather logo (bottom-left on the map) lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                              # first time / fresh environment only
python3 fetch_frost_free_days.py               # writes frost_free_days_climatology.json (~4-6 min)
python3 build_frost_free_days_map.py                       # reads frost_free_days_climatology.json, renders the map
python3 fetch_frost_free_days.py --min-years 25  # stricter per-station completeness
python3 build_frost_free_days_map.py --climatology data.json --out output/custom_name.png
```

### Why this needs full calendar years, not just July-December

[`build_first_freeze_map.py`](build_first_freeze_map.py) only needs each
year's July-December half (the first fall freeze), so its fetch starts
July 1. Frost-free period length needs the *last spring* freeze too —
which can fall anywhere from January through June — so this script
fetches the full January 1-December 31 span for every year instead.

### Methodology notes

- **Station discovery**: identical to
  [`build_first_freeze_map.py`](build_first_freeze_map.py) — same bbox,
  same TMIN inventory prefilter (firstyear ≤1995, lastyear ≥2018).
- **Daily readings**: same NCEI Access Data Service batching approach as
  the sibling map (`dataset=daily-summaries`, ~50 station IDs per
  request, `units=standard` for whole-°F readings with no client-side
  unit conversion), but the full `1991-01-01`..`2020-12-31` continuous
  range rather than starting July 1.
- **Per station, per year**: the LAST date on or before June 30 whose
  TMIN is ≤32°F ("last spring freeze") and the FIRST date on or after
  July 1 whose TMIN is ≤32°F ("first fall freeze") — July 1 is the same
  spring/fall boundary the sibling map uses. If both are found that year,
  that year's frost-free length is the exact number of days between them
  via plain `date` subtraction, so leap years are handled automatically
  — no manual day-of-year offset math needed, unlike the sibling map
  (which has to average a *calendar date* across years and specifically
  works around leap-year misalignment; this script only ever averages a
  plain day *count*, which has no such issue).
- A station is kept only if at least `--min-years` (default 20) of the 30
  candidate years produced a qualifying frost-free length (both a spring
  and a fall freeze that year). Both mean and median frost-free days are
  recorded; `build_frost_free_days_map.py` plots the mean.
- **Caveat inherited from the sibling map's July 1 boundary**: a station
  where freezing conditions persist past June 30 (e.g. high mountain
  sites) has its spring search cut off there, and an early-July freeze at
  such a site gets counted as *that year's fall freeze* instead — "a
  frost-free period" isn't a very meaningful concept at a site like that
  to begin with, so this isn't treated as a special case, just carried
  forward as-is from the sibling map's convention.
- **Color table**: fixed day-count control points in `DAYS_COLOR_TABLE`
  (not rescaled per map, so a given shade always means the same season
  length across runs), sequential short-to-long: purple/blue through
  teal/green to gold — a different hue path than the sibling map's
  purple-to-red calendar-date table (which ends in red/orange), so the
  two read as clearly different metrics despite sharing a purple start.
  The 30-230 day endpoints were chosen from the actual fetched
  distribution (1,334 kept stations: mean 120.9d, median 117.2d,
  5th/95th percentile about 31d/227d) — wide enough to cover the bulk of
  stations with real contrast, while a handful of individual-station
  extremes out to 4d/294d (a notorious cold-air-drainage basin at the
  short end, a mild coastal site at the long end) get clipped to the
  table's end colors rather than stretching the whole scale to fit them.
- Same dot styling (alpha 0.4, colorbar included), station halo, figure
  geometry, `PlateCarree` domain, and no-lakes handling as
  [`build_first_freeze_map.py`](build_first_freeze_map.py) — see that
  project's README for the reasoning behind each.

## Frost-free days change

A styled climatology map, companion to
[`build_frost_free_days_map.py`](build_frost_free_days_map.py) (same
domain, same frost-free-period methodology) and to
[`build_first_freeze_change_map.py`](build_first_freeze_change_map.py)
(same two-period comparison design): each long-record station's change
in average frost-free period length between 1961-1975 and 2006-2020,
plotted as a diverging-colored dot at that station's own location — blue
where the season is now shorter than it used to be, red where it's now
longer. No interpolation or shading between stations, same reasoning as
the sibling maps.

### Files

- `fetch_frost_free_days_change.py` — discovers GHCN-Daily stations inside the
  domain bbox with a real TMIN record spanning both 1961-1975 and
  2006-2020 (identical filter to
  [`build_first_freeze_change_map.py`](build_first_freeze_change_map.py)),
  pulls each period's full calendar years from NOAA's Access Data
  Service separately, and writes `frost_free_days_change.json`: per station,
  each period's mean frost-free day count and the change between them.
- `build_frost_free_days_change_map.py` — plots `frost_free_days_change.json`'s stations as
  diverging-colored dots at their own locations and renders the map.
- `requirements.txt` / `setup.sh` — same as
  [`build_first_freeze_map.py`](build_first_freeze_map.py).

Shared basemap data lives one level up in [`../maps/`](../maps/). The
Ingalls Weather logo (bottom-left on the map) lives in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                              # first time / fresh environment only
python3 fetch_frost_free_days_change.py               # writes frost_free_days_change.json (~6-9 min)
python3 build_frost_free_days_change_map.py                       # reads frost_free_days_change.json, renders the map
python3 fetch_frost_free_days_change.py --min-years 8   # looser per-period completeness
python3 build_frost_free_days_change_map.py --climatology data.json --out output/custom_name.png
```

### Why this needs full calendar years, not just July-December

[`build_first_freeze_change_map.py`](build_first_freeze_change_map.py)
only needs each year's July-December half. Frost-free period length
needs the *last spring* freeze too, which can fall anywhere from January
through June, so both period fetches here span the full January
1-December 31 of every candidate year rather than starting July 1 (or,
for the early period, than the sibling map's already-July-anchored
range).

### Why far fewer stations than the frost-free climatology map

Same station-filter story as
[`build_first_freeze_change_map.py`](build_first_freeze_change_map.py)
vs. [`build_first_freeze_map.py`](build_first_freeze_map.py): this map
needs a station to have real data on *both ends* of a ~60-year span
(roughly 10 of 15 qualifying years in 1961-1975 *and* 10 of 15 in
2006-2020), not just somewhere in 1991-2020, so the candidate pool drops
from ~1,400 stations to ~550, and fewer still survive after their actual
daily values are checked. See that project's README for the same
station-selection-effect caveat (this map's stations skew toward
continuously-observed COOP sites, not the same density/mix the
climatology sibling maps show).

### Methodology notes

- **Station discovery**: same filter as
  [`build_first_freeze_change_map.py`](build_first_freeze_change_map.py)
  (TMIN inventory firstyear ≤1962, lastyear ≥2019).
- **Daily readings**: same NCEI Access Data Service batching approach as
  the sibling maps, two separate fetches (one per period), each spanning
  that period's full `<year>-01-01`..`<year>-12-31` range.
- **Per station, per period, per year**: the LAST date on or before June
  30 whose TMIN is ≤32°F and the FIRST date on or after July 1 whose TMIN
  is ≤32°F — same July 1 boundary as
  [`build_frost_free_days_map.py`](build_frost_free_days_map.py). If both
  are found, that year's frost-free length is the exact number of days
  between them via plain `date` subtraction (leap-year-safe by
  construction, no offset-averaging needed since only a day *count* ever
  gets averaged here, never a calendar date). A period's mean is only
  computed if at least `--min-years` (default 10) of its 15 candidate
  years produced a qualifying length; a station is kept only if *both*
  periods clear that bar.
- **Change** is `recent_mean_frost_free_days - early_mean_frost_free_days`:
  positive means the frost-free season now runs longer than it did in
  1961-1975; negative means shorter.
- **Color table**: fixed day-count control points in
  `CHANGE_COLOR_TABLE_DAYS` (not rescaled per map, so a given shade
  always means the same day-count change across runs), diverging around
  0 — blue for shorter, a light neutral tone near no change, red for
  longer. The ±55-day endpoints were chosen from the actual fetched
  distribution (439 kept stations: mean +19.3d, median +18.7d, 5th/95th
  percentile about -7.2d/+50.6d — roughly double the sibling
  first-freeze-change-map's spread, consistent with this metric
  combining both an earlier spring thaw and a later fall freeze), with a
  handful of individual-station outliers out to -90d/+120d clipped to
  the table's end colors rather than stretching the whole scale to fit
  them.
- Same dot styling, station halo, figure geometry, `PlateCarree` domain,
  and no-lakes handling as the sibling maps — see
  [`build_first_freeze_map.py`](build_first_freeze_map.py)'s README for the
  reasoning behind each. The dot/colorbar alpha is 0.55 (vs. the
  climatology sibling's 0.4), same as
  [`build_first_freeze_change_map.py`](build_first_freeze_change_map.py),
  since this diverging table sits closer to a light neutral tone near 0
  and needs more saturation to stay legible.
