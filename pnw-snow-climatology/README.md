# Pacific Northwest Snow Climatology Maps

Gridded snow climatology maps of WA/OR/ID and the visible parts of neighboring states and provinces, both built from ACIS daily station records spread onto the same ~3 km terrain grid: the date by which half of winters have seen their first measurable snowfall, and the percent of Thanksgivings and Christmases that had snow.

| Graphic | Scripts |
|---|---|
| [First snowfall date](#first-snowfall-date) | `build_first_snowfall_map.py`, `fetch_first_snowfall.py` |
| [Holiday snow: Thanksgiving & White Christmas](#holiday-snow-thanksgiving--white-christmas) | `build_holiday_snow_map.py`, `fetch_holiday_snow.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## First snowfall date

A styled, gridded map of the Pacific Northwest shaded by the date by which
half of winters have had their first measurable snowfall (≥ 0.1"), over the
1991–2020 normals period -- the same definition as NOAA Climate.gov's
"first dates" maps. It covers WA/OR/ID plus the parts of BC, AB, MT, WY,
UT, NV, and CA that are visible in the frame. It's built from ACIS daily
station data (the backend
behind xmACIS / SC-ACIS: NWS COOP, first-order airport, CoCoRaHS, and
GHCN-fed Canadian daily records) and spread onto a ~3 km terrain grid.

It's the same style, domain, gridding, borders, and labels as the
holiday maps ([`build_holiday_snow_map.py`](build_holiday_snow_map.py)).

### Files

- `fetch_first_snowfall.py` — for every station in the map's bounding box
  (the frame plus 1° of padding), pulls each snow season's first
  ≥ 0.1" snowfall date, 1890–the most recent complete season, and writes
  `output/first_snowfall.json`. ACIS computes the per-season first date
  server-side, so the pull is ~14 requests rather than every daily
  reading; it still takes several minutes. Then `--normals-daily` pulls
  the daily Sep–Jun snowfall for the 1991–2020 seasons (~30 requests) and
  adds, per station-season, the missing days *before* the first snow.
- `build_first_snowfall_map.py` — computes each station's 50% first-snow date and
  how often it snows at all, grids both against terrain, and renders the
  map (~10 s). The terrain grid is the shared
  [`../maps/pnw_terrain_3km.npz`](../maps/) (ETOPO 2022), re-fetched from
  NCEI only if it's missing.
- `requirements.txt` / `setup.sh` — Python + system dependencies (cartopy
  needs GDAL, apt-only) and the Poppins fonts.

Shared basemap data lives one level up in [`../maps/`](../maps/), and the
Ingalls Weather logo (top-right inside the frame) in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                           # first time / fresh environment only
python3 fetch_first_snowfall.py            # once (several minutes)
python3 fetch_first_snowfall.py --normals-daily   # then this (a few minutes)
python3 build_first_snowfall_map.py                    # output/first_snowfall.png
python3 build_first_snowfall_map.py --min-seasons 30   # stricter station filter
```

### Methodology notes

- **Snow season** runs July 1 – June 30. Only complete seasons are used,
  so the season in progress is left out until it ends.
- **Period.** The 1991–2020 normals: seasons 1991–92 through 2020–21, so
  every fall first-snow date falls within 1991–2020.
- **Which seasons count.** A season counts for a station only if it has
  at most 30 missing snowfall days between Sep 1 and the first snow (or
  Jun 30 if none fell) (`MAX_MISSING_SEP_JUN_DAYS`). Only those days could
  hide an earlier first snow; gaps later in the winter don't matter.
  Stations need at least 20 of the 30 seasons (`--min-seasons`).
- **Neighbor checks on snowless winters.** Some COOP observers (several
  Corps dams among them) log 0 rather than "missing" for snowfall when
  they aren't measuring it, which looks like a snowless winter.
  - A station is dropped outright when, over its whole record, at least
    half of its "no snow" winters are contradicted by close neighbors
    (within 25 km, no more than 30 m higher; at least half of those
    reporting had snow), tested over at least 4 winters. This removes, for
    example, Fern Ridge and Lookout Point dams near Eugene and Jerome, ID.
  - A single "no snow" winter is dropped when at least 2 of those close
    neighbors had snow, or when at least 80% (and at least 3) of stations
    within 50 km and no more than 100 m higher did.
- **Nearby stations are combined.** After the checks above, stations
  within 15 km and 60 m of elevation of each other are merged into one
  record (anchored on the one with the most winters), so a city's short
  CoCoRaHS records, an airport whose snowfall reporting lapsed, or a COOP
  site that moved can together fill out the normals period. Each winter
  comes from a single member -- the highest-ranked one that has it --
  never pooled across gauges, which would inflate how often "some gauge"
  saw snow. A combined record needs 15 winters (`MIN_SEASONS_COMBINED`)
  instead of 20; this is what lets Eugene (airport + in-town CoCoRaHS,
  18 winters) onto the map.
- **First-snow date (NOAA method)** is the date by which half of a
  station's counted seasons have had measurable snow. Snowless seasons
  count as "never", so they push the date later instead of being left out.
  A trace doesn't count. This follows NOAA Climate.gov's "first dates"
  maps; it isn't the plain average of first dates.
- **"Rare"** marks places where measurable snow falls in fewer than 30%
  of winters (`RARE_SEASON_PCT`). Those areas are shaded tan, and labels
  there read "Rare" instead of a date. Where snow falls in 30–50% of
  winters, the half-of-winters date never arrives, so the date shown is
  the median first date among the winters that did have snow.
- **Gridding** is the holiday maps' terrain-aware method, run twice:
  1. The 50% first-snow day (days after July 1) is gridded from the
     non-Rare stations. The elevation slope is clamped so first snow can
     only come *earlier* with height, by at most 120 days per 1,000 m. It's
     also clipped at the earliest station date, so peaks above
     every station don't extrapolate to dates nothing measured.
  2. The % of seasons with any snow is gridded from all stations, with
     the slope clamped so it can only rise with height. Cells under 30%
     become Rare.

  Each fit is a distance-weighted regression on elevation over the
  nearest 30 stations, evaluated at the cell's own ETOPO elevation. Each
  station's residual is then spread back out over ~20 km, so the grid
  honors the stations themselves. Land more than 80 km from any
  qualifying station is drawn as hatched gray "No data" (it's in the
  legend) rather than guessed at. Where stations are sparse (the
  Olympics, the North Cascades crest, central Idaho wilderness), the grid
  leans most on the elevation fit.
- **Labels** follow the repo's default value-at-location convention (see
  `CLAUDE.md` / `blue-mountains-downslope-map`): the name on a 50% black
  box centered on the point, and the bold value above it. The value is
  read from the nearest grid cell, so it matches the shading.
  Tri-Cities is one label at the centroid of Kennewick, Pasco and
  Richland, averaging all three.
- **Colors** run early to late with the same palette as the holiday
  maps: magenta for first snow before October through pale blue for
  mid-January or later. "Snowier" reads the same way on both maps. The
  bins are fixed half-month steps.
- **COOP observation time.** Most COOP observers read their gauges around
  7 AM, and ACIS files the reading under that date. A COOP first-snow
  date can therefore be the morning after the snow fell, which is
  negligible against an average spread over weeks.
- **Borders** use the same line-based fix as `droplet/western-us-noaa-outlooks/`:
  the WA/BC duplicate line is trimmed and the offshore state-waters lines
  are dropped.

## Holiday snow: Thanksgiving & White Christmas

A styled, gridded map of the Pacific Northwest shaded by the percent of
Thanksgivings or Christmases (`--holiday thanksgiving|christmas`) that
had snow. Both holidays share one fetch script and one map builder; only
the date and the wording change. It covers WA/OR/ID plus the parts of BC, AB,
MT, WY, UT, NV, and CA that are visible in the frame. It's built from every ACIS station's
own period of record (the backend behind xmACIS / SC-ACIS: NWS COOP,
first-order airport, CoCoRaHS, and SNOTEL daily records) and spread onto a
~3 km terrain grid. Major cities are labeled with the repo's standard
value-at-location style.

Two versions of each, picked with `--metric`:

- **`snowfall`** (Thanksgiving's default) — measurable snow *fell* on the
  day (daily snowfall ≥ 0.1"; a trace doesn't count).
- **`depth`** (Christmas's default) — snow *on the ground* that morning
  (snow depth ≥ 1"). For Christmas this is NOAA's "white Christmas"
  definition, and the map is titled "White Christmas Climatology".

### Files

- `fetch_holiday_snow.py --holiday <name>` — pulls every year's snowfall
  and snow depth on that holiday for every ACIS station in the map's
  bounding box (the frame plus 1° of padding), 1890–the most recent
  holiday, and writes `output/<holiday>_snow.json`. One `MultiStnData`
  call per year; takes several minutes. Only needs re-running once a
  year, after the holiday. Holiday dates are in its `HOLIDAYS` table.
- `build_holiday_snow_map.py --holiday <name>` — computes each station's percentage from that JSON,
  grids it against terrain, and renders the map (~10 s). No network access
  needed: the terrain grid is cached in
  [`../maps/pnw_terrain_3km.npz`](../maps/) (ETOPO 2022, same file as
  `wm6-synoptic-maps/build_pnw_mslp_precip_map.py`) and re-fetched from NCEI only if it's missing.
- `requirements.txt` / `setup.sh` — Python + system dependencies (cartopy
  needs GDAL, apt-only) and the Poppins font used for map labels.

Shared basemap data lives one level up in [`../maps/`](../maps/), and the
Ingalls Weather logo (top-right inside the frame) in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

### Usage

```bash
bash setup.sh                                           # first time / fresh environment only

# Thanksgiving
python3 fetch_holiday_snow.py --holiday thanksgiving    # once a year (several minutes)
python3 build_holiday_snow_map.py                       # measurable snowfall
python3 build_holiday_snow_map.py --metric depth        # snow on the ground

# White Christmas
python3 fetch_holiday_snow.py --holiday christmas       # once a year (several minutes)
python3 build_holiday_snow_map.py --holiday christmas   # snow on the ground (white Christmas)
python3 build_holiday_snow_map.py --holiday christmas --metric snowfall

python3 build_holiday_snow_map.py --min-years 30        # stricter station filter
```

`--holiday` defaults to `thanksgiving`. Output:
`output/<holiday>_snow_<metric>.png`.

### Methodology notes

- **Christmas** is December 25 every year.
- **Thanksgiving date** follows the actual US holiday each year: the 4th
  Thursday of November from 1942 on; the second-to-last Thursday for
  1939–1941 (Roosevelt's "Franksgiving" — the federal date, used for all
  three states even though Idaho kept the old date); and the last
  Thursday of November before that.
- **Period of record is per station.** Each station uses every holiday
  that station has a valid reading for. Missing years are left out of both
  the numerator and denominator, not counted as "no snow." Stations with
  fewer than `--min-years` valid holidays (default 20) aren't
  used. This means stations aren't all from the same years: a long-running
  COOP site spans 1890s–present, while a SNOTEL site may only cover the
  last ~30 years. The subtitle's year range is the overall span.
- **What doesn't count:** a trace reading counts as no snow. A value ACIS
  flags as accumulated over several days (e.g. `1.0A`) or as part of a
  later total (`S`) is treated as missing, because it can't be pinned to
  the holiday itself.
- **COOP observation time.** Most COOP observers read their gauges once
  a day around 7 AM, and ACIS files that reading under the observation
  date. So a COOP holiday snowfall value is really the 24 hours ending
  that morning. Snow depth is a morning reading too, which is exactly
  what "white Christmas morning" means. First-order airport stations report true calendar
  days. This is the standard caveat for any COOP-based single-day
  climatology.
- **Labels** follow the repo's default value-at-location convention
  (see `CLAUDE.md` / `blue-mountains-downslope-map`): no dot, the name on
  a 50% black box centered on the point, and the bold value above it. The
  value is the nearest grid cell, so it matches the shading under it.
  Tri-Cities is one label at the centroid of Kennewick, Pasco and
  Richland, averaging all three. One deliberate departure from the
  convention: 0% is shown as "0%" rather than name-only, because on this
  map a 0% (Astoria, Portland) is the point, not a missing value.
  Snoqualmie Pass and Pendleton were
  tried and dropped because they crowded Seattle/Wenatchee and
  Tri-Cities.
- **The `depth` map runs much higher in the mountains** than the
  `snowfall` map. Partly that's physics (snow already on the ground counts
  even if none fell that day). Partly it's which stations report: SNOTEL
  sites measure snow depth but not daily snowfall, so high-elevation
  SNOTEL sites (often 100%) appear only on the `depth` map.
- **Color bins are fixed** (`PCT_BINS` / `PCT_COLORS`), not rescaled per
  map, so a shade means the same percentage on every holiday and metric. Under 1%
  gets its own tan so "essentially never" stands apart from "rarely." The
  colorbar uses equal-width blocks rather than a proportional scale, since
  the bins are uneven and most stations sit at the low end.
- **Gridding** (`grid_climatology()` in `build_holiday_snow_map.py`) is a
  much-simplified PRISM-style approach. Holiday snow odds depend
  mostly on elevation, which changes faster than the station spacing in
  the Cascades, Blues, and central Idaho, so plain distance interpolation
  would smear valley and pass stations together. Instead:
  1. At every ~3 km cell, fit a distance-weighted linear regression of
     station % on station elevation, using the 30 nearest stations
     (Gaussian weights, bandwidth at least 40 km), and evaluate it at the
     cell's own ETOPO elevation. The slope is clamped to 0–0.08 % per
     meter: odds can't drop with elevation, and a few stations can't fit a
     wild slope. The cell elevation is clamped to 300 m below / 400 m
     above the neighbors' range, so isolated peaks far above any station
     don't get unbounded extrapolation.
  2. Take each station's residual from that fit and spread it back out
     with short-range (20 km) weights. A nugget term fades the correction
     away from stations, so the grid honors each station where it is and
     relies on the elevation relationship in between.
  3. Lightly smooth (σ = 0.8 cells), clip to 0–100%, and mask to land
     within 60 km of a qualifying station (`MAX_STATION_DIST_KM`).
     For display only, the grid is bilinearly upsampled 4× so bin edges
     render as curves instead of ~3 km stair steps.

  Where stations are sparse, the grid is an estimate rather than a
  measurement. The Olympics, the North Cascades crest, and the central
  Idaho wilderness lean most on the elevation fit. That's especially true
  on the `snowfall` map, which has no SNOTEL sites up high.
- **Borders** use the same line-based approach as
  `droplet/western-us-noaa-outlooks/`. State and country lines come from the
  dedicated admin-1/admin-0 line files. State lines that duplicate the
  US/Canada border are trimmed, which removes the doubled WA/BC line
  through the San Juans. Each coastal state's offshore 3 nm state-waters
  line is dropped, which removes the phantom line along the WA/OR coast
  and through the Strait of Juan de Fuca.
- **Adjacent states and provinces are shaded too**, from the same ACIS
  pull. Canadian stations come through ACIS's GHCN-Daily feed (ECCC and
  CoCoRaHS-Canada sites), so BC/AB coverage is thinner. Land more than
  60 km from every qualifying station is left as muted, unshaded land
  rather than extrapolated, so any gaps read as "no data," not "0%." On the
  Thanksgiving map, BC/AB numbers use the US Thanksgiving date: they show snow odds on that
  late-November day, not on Canadian Thanksgiving, which is in October.
