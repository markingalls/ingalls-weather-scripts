# Pacific Northwest Average First Snowfall Map

A styled, gridded map of the Pacific Northwest shaded by the average date
of the season's first measurable snowfall (≥ 0.1"). It covers WA/OR/ID plus
the parts of BC, AB, MT, WY, UT, NV, and CA that are visible in the frame.
It's built from every ACIS station's own period of record (the backend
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
  reading; it still takes several minutes. Only needs re-running once a
  year, after a season ends June 30.
- `build_map.py` — computes each station's average first-snow date and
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
python3 build_map.py                    # output/first_snowfall.png
python3 build_map.py --min-seasons 30   # stricter station filter
```

## Methodology notes

- **Snow season** runs July 1 – June 30. Only complete seasons are used,
  so the season in progress is left out until it ends.
- **Which seasons count.** A season counts for a station only if it has
  at most 30 missing snowfall days between Sep 1 and Jun 30
  (`MAX_MISSING_SEP_JUN_DAYS`). A gap in the fall could hide an earlier
  first snow. July/August gaps are ignored: many COOP sites don't report
  snowfall in summer at all. Stations need at least 20 counted seasons
  (`--min-seasons`).
- **Average first date** is the mean over a station's counted seasons
  that had measurable snow. That's the usual "average first date among
  years with an occurrence" used in NWS/NCEI climate summaries. A trace
  doesn't count.
- **"Rare"** marks places where measurable snow falls in fewer than half
  of winters (`RARE_SEASON_PCT`). There, an average built from only the
  few snowy winters would suggest a first-snow "date" that most winters
  never reach. Those areas are shaded tan, and labels there read "Rare"
  instead of a date.
- **Gridding** is the Thanksgiving map's terrain-aware method, run twice:
  1. The average first-snow day (days after July 1) is gridded from the
     non-Rare stations. The elevation slope is clamped so first snow can
     only come *earlier* with height, by at most 120 days per 1,000 m. It's
     also clipped at the earliest station average (Sep 9), so peaks above
     every station don't extrapolate to dates nothing measured.
  2. The % of seasons with any snow is gridded from all stations, with
     the slope clamped so it can only rise with height. Cells under 50%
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
