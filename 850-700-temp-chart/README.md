# WM-6 Ensemble Spread Chart

Generates a styled meteogram of the WindBorne WeatherMesh-6 (WM-6) ensemble
forecast for a pressure-level temperature at a single point, shown against
long-term climatology, originally built for Ingalls Weather's Instagram and
now also deployed live on the site for 9 Pacific Northwest cities (see
`deploy/`). Same canvas footprint and fonts as the
[Columbia Basin alerts map](../columbia-basin-alerts-map/), just a chart
instead of a map.

Defaults to **KPSC** (Tri-Cities Airport, Pasco, WA) and **850 mb**, but any
lat/lon and any WM-6 pressure level works.

## Live deployment (`deploy/`) -- being replaced

The site's 850 mb charts are moving to
[`850mb-live-charts`](../850mb-live-charts/), which draws them in the
visitor's browser and asks WindBorne only when someone is looking. Once
that's switched over, the cron job below is removed (see that README's
"Switching over"). Keep `deploy/climatology/` on the droplet: the new
service reads those files.


Published every 3 hours (00:50, 03:50, ... 21:50 UTC) to
`images.ingallswx.com` for: Tri-Cities, Hermiston, and Portland (same
coordinates as `tri-cities-7day-forecast`), plus Seattle, Spokane, Eugene,
Bellingham, Bend, and Prince George, BC. All at 850 mb.

- `deploy/publish_charts.py` — cron entry point. Fetches each
  location's current forecast, builds the chart against that location's
  *cached* climatology (see below), and atomically publishes
  `850mb_<slug>.png` to `/var/www/images/`. One location failing doesn't
  stop the others, same pattern as `tri-cities-7day-forecast`.
- `deploy/seed_climatology.py` — one-time (or re-run-when-locations-change)
  step that fetches and caches each location's climatology under
  `deploy/climatology/<slug>.json`. Climatology is a static 1991-2020
  normal, not something that changes run to run, so it's deliberately
  *not* refetched every hourly cron tick -- that would just be unnecessary
  load on NOAA PSL's public OPeNDAP server for data that never changes.
  `publish_charts.py` hard-fails a location if its cached file is missing
  rather than silently rendering without the climatology overlay.
- `deploy/crontab.example` — the hourly cron line, plus first-run
  instructions for seeding climatology.

## Files

- `fetch_forecast.py` — pulls the current WM-6 ensemble distribution
  (mean, percentiles, std) for a point/level from WindBorne and writes
  `forecast.json`. Requires `WB_API_KEY` in the environment (get one at
  https://app.windbornesystems.com/api_tokens). Run this first, any time
  you want the chart to reflect the latest model run.
- `fetch_climatology.py` — pulls the 1991–2020 long-term-mean climatology at
  full 6-hourly (00/06/12/18Z) precision for the same point/level from
  NOAA's NCEP/NCAR Reanalysis 1, via PSL's public OPeNDAP server. No API key
  needed. Only needs re-running if you change location or level.
- `build_chart.py` — renders `forecast.json` + `climatology.json` into
  `wm6_ensemble_spread.png`.
- `requirements.txt` / `setup.sh` — Python dependencies (no system packages
  needed here, unlike the map projects).

## Usage

```bash
bash setup.sh                      # first time / fresh environment only
export WB_API_KEY=...              # your WindBorne API key

# Default: KPSC, 850 mb
python3 fetch_forecast.py
python3 fetch_climatology.py --lat 46.2647 --lon -119.1189 --level 850
python3 build_chart.py

# Anywhere else, any level -- e.g. KPDX at 700 mb
python3 fetch_forecast.py --lat 45.5898 --lon -122.5951 --station KPDX --label "Portland, OR" --level 700
python3 fetch_climatology.py --lat 45.5898 --lon -122.5951 --level 700
python3 build_chart.py
```

`fetch_climatology.py` takes `--lat`/`--lon`/`--level` explicitly (rather
than reading `forecast.json`) so it can be run once and reused across
multiple forecast refreshes for the same point.

## Notes

- **Climatology source**: NCEP/NCAR Reanalysis 1, native 2.5° grid — we pull
  the nearest grid point via OPeNDAP array-slicing (no full-file download).
  `fetch_climatology.py` pulls NOAA's precomputed 1991-2020 long-term mean
  at full 6-hourly precision (1460 points/year) rather than a monthly
  average, so the raw series already contains the diurnal cycle, not just
  the seasonal one. `build_chart.py` then fits smooth annual + semiannual +
  diurnal + semidiurnal harmonics through those 1460 points -- full
  precision in, smoothed out, but the daily bumps survive the smoothing
  instead of being averaged away with the noise. Just the climatological
  normal is plotted, no spread/range. This is a coarse-resolution
  reanalysis, so treat it as a regional reference rather than a
  station-exact normal.
- **Forecast source**: WM-6's calibrated ensemble percentiles
  (p01/p10/p25/p75/p90/p99) and mean, from the interpolated point-forecast
  endpoint. WM-6 runs 3-hourly out to 360h (15 days); `--max-hour` on
  `fetch_forecast.py` controls how far out to pull.
- Both datasets report temperature in °C already, so `build_chart.py` does
  no unit conversion.
- **Y-axis** is fixed to `min(p10) − 5°C` .. `max(p90) + 5°C` across the
  whole series (not autoscaled), so a couple of extreme p01/p99 members
  don't stretch the axis -- those tails can clip off the top/bottom, which
  is expected.
- **Layering** (back to front): percentile shading, then gridlines, then
  the climatology line, then the ensemble mean line on top.
- Chart styling (fonts, colors, dimensions, logo placement) mirrors
  `columbia-basin-alerts-map/build_map.py` — edit `build_chart.py` directly
  to adjust. The forecast line/shading is a forest green in the spirit of
  the logo's pine tree (`#164f29`); the percentile bands taper it via alpha
  rather than a lighter tint, since lightening this hue at full saturation
  drifts toward blue. Axis spines/ticks are black.
