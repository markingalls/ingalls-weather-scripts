# Pacific Northwest First Snowfall Date Map

A styled, gridded map of the Pacific Northwest shaded by the date by which
half of winters have had their first measurable snowfall (≥ 0.1"), over the
1991–2020 normals period -- the same definition as NOAA Climate.gov's
"first dates" maps. It covers WA/OR/ID plus the parts of BC, AB, MT, WY,
UT, NV, and CA that are visible in the frame. It's built from ACIS daily
station data (the backend
behind xmACIS / SC-ACIS: NWS COOP, first-order airport, CoCoRaHS, and
GHCN-fed Canadian daily records) and spread onto a ~3 km terrain grid.

It's the same style, domain, gridding, borders, and labels as
[`../thanksgiving-snow-climatology-map/`](../thanksgiving-snow-climatology-map/).

## Files

- `fetch_climatology.py` — for every station in the map's bounding box
  (the frame plus 1° of padding), pulls each snow season's first
  ≥ 0.1" snowfall date, 1890–the most recent complete season, and writes
  `output/first_snowfall.json`. ACIS computes the per-season first date
  server-side, so the pull is ~14 requests rather than every daily
  reading; it still takes several minutes. Then `--normals-daily` pulls
  the daily Sep–Jun snowfall for the 1991–2020 seasons (~30 requests) and
  adds, per station-season, the missing days *before* the first snow.
- `build_map.py` — computes each station's 50% first-snow date and
  how often it snows at all, grids both against terrain, and renders the
  map (~10 s). The terrain grid is the shared
  [`../maps/pnw_terrain_3km.npz`](../maps/) (ETOPO 2022), re-fetched from
  NCEI only if it's missing.
- `requirements.txt` / `setup.sh` — Python + system dependencies (cartopy
  needs GDAL, apt-only) and the Poppins fonts.

Shared basemap data lives one level up in [`../maps/`](../maps/), and the
Ingalls Weather logo (top-right inside the frame) in
[`../assets/ingalls_weather_logo.png`](../assets/ingalls_weather_logo.png).

## Usage

```bash
bash setup.sh                           # first time / fresh environment only
python3 fetch_climatology.py            # once (several minutes)
python3 fetch_climatology.py --normals-daily   # then this (a few minutes)
python3 build_map.py                    # output/first_snowfall.png
python3 build_map.py --min-seasons 30   # stricter station filter
```

## Methodology notes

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
- **Gridding** is the Thanksgiving map's terrain-aware method, run twice:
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
- **Colors** run early to late with the same palette as the Thanksgiving
  map: magenta for first snow before October through pale blue for
  mid-January or later. "Snowier" reads the same way on both maps. The
  bins are fixed half-month steps.
- **COOP observation time.** Most COOP observers read their gauges around
  7 AM, and ACIS files the reading under that date. A COOP first-snow
  date can therefore be the morning after the snow fell, which is
  negligible against an average spread over weeks.
- **Borders** use the same line-based fix as `western-us-noaa-outlooks/`:
  the WA/BC duplicate line is trimmed and the offshore state-waters lines
  are dropped.
