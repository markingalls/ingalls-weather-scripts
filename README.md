# Ingalls Weather Scripts

Scripts and tools for Ingalls Weather's forecasting, social, and mapping
workflows. Each project lives in its own directory with its own README.

## Projects

Grouped by theme. Folders with a `deploy/` folder run live on the droplet
(see [Deployment](#deployment-digitalocean-droplet)).

### Live site graphics (deployed)

- [`droplet/columbia-basin-alerts-map/`](droplet/columbia-basin-alerts-map/) — active NWS
  alerts for the Columbia Basin, Portland Metro and the wider Pacific
  Northwest, refreshed every 10 minutes.
- [`droplet/columbia-basin-lightning-map/`](droplet/columbia-basin-lightning-map/) — last
  24 hours of GOES-18 GLM lightning for eight regions.
- [`droplet/columbia-basin-lightning-realtime-map/`](droplet/columbia-basin-lightning-realtime-map/)
  — last 2 hours of lightning, with finer recency bands for an active storm.
- [`droplet/columbia-basin-lightning-daily-map/`](droplet/columbia-basin-lightning-daily-map/)
  — 5-day rolling archive of full-day lightning maps.
- [`droplet/wildcad-fires-map/`](droplet/wildcad-fires-map/) — currently active wildfires
  across BC/WA/OR/ID, merged from WildCAD-E, CAL FIRE, BC Wildfire and
  Alberta Wildfire.
- [`droplet/western-us-noaa-outlooks/`](droplet/western-us-noaa-outlooks/) — CPC heat,
  temperature and precipitation outlooks (6–10 day to seasonal), SPC fire
  and severe weather, and WPC excessive rainfall over the Western U.S.
- [`droplet/hrrr-smoke-chart/`](droplet/hrrr-smoke-chart/) — HRRR near-surface and
  vertically integrated smoke meteograms over a 48-hour cycle.
- [`droplet/pressure-gradient-chart/`](droplet/pressure-gradient-chart/) — multi-day
  station-to-station pressure gradient (onshore/offshore flow), observed
  and forecast.
- [`droplet/tri-cities-7day-forecast/`](droplet/tri-cities-7day-forecast/) — TV-style
  7-day forecast strip for the Tri-Cities (or any NWS point).
- [`droplet/850-700-temp-chart/`](droplet/850-700-temp-chart/) — WM-6 ensemble spread
  meteogram for a pressure-level temperature against climatology; its
  seeded climatology feeds `droplet/850mb-live-charts/`.
- [`droplet/850mb-live-charts/`](droplet/850mb-live-charts/) — live Chart.js 850 mb
  temperature charts for nine PNW cities, drawn in the visitor's browser.
- [`droplet/tempest-live-charts/`](droplet/tempest-live-charts/) — live Chart.js charts of
  the Hermiston Tempest station (temperature, wind, pressure, precip).
- [`droplet/image-hit-stats/`](droplet/image-hit-stats/) — self-hosted hit counts for
  everything served from `images.ingallswx.com`.
- [`droplet/geocaching-dashboards/`](droplet/geocaching-dashboards/) — Geocaching
  Logbook (year in review) and Lifetime Stats (records and QTH grid map),
  plus a landing page; drawn in the visitor's browser from their own Pocket
  Query, so the droplet only serves the scripts.

### Forecast maps

- [`columbia-basin-temps/`](columbia-basin-temps/) — Columbia Basin
  high, low or hourly temperature map from WM-6 3 km, HRRR, ECMWF IFS or
  AIFS.
- [`wm6-synoptic-maps/`](wm6-synoptic-maps/) — WM-6 single-time maps:
  500 mb heights and wind, 850 mb temperature, MSLP and precipitation (two
  frames), and precipitable water.
- [`pnw-low-landfall-map/`](pnw-low-landfall-map/) — WM-6 ensemble
  member tracks and landfall odds for a Pacific low hitting the PNW coast.
- [`pnw-precip-type-map/`](pnw-precip-type-map/) — TV-style "highs and
  weather" map for tomorrow: rain/mix/snow shading and city highs (ECMWF IFS).
- [`dew-point-storm-map/`](dew-point-storm-map/) — today's maximum dew
  point depression with an outline where ECMWF fields favor thunderstorms.
- [`pnw-cpc-hazards-map/`](pnw-cpc-hazards-map/) — CPC Day 8–14 snow,
  precipitation, wind and flooding hazards on one map.
- [`enso-outlook/`](enso-outlook/) — El Niño deck graphics: daily
  Niño-3.4 SST chart, tropical Pacific SST anomaly map, NMME seasonal
  anomalies.
- [`ecmwf-run-comparison/`](ecmwf-run-comparison/) — successive ECMWF runs
  side by side for one valid time, from SatelliteWx screenshots.
- [`model-quad-square/`](model-quad-square/) — a SatelliteWx four-model
  quad re-laid out as a square posting graphic.

### Observations and analysis

- [`blue-mountains-downslope-map/`](blue-mountains-downslope-map/) — RTMA
  temperature with wind streamlines showing downslope flow off the Blues.
- [`rrfs-wind-cross-section/`](rrfs-wind-cross-section/) — RRFS wind cross
  section between two points (default Irrigon to Tollgate).
- [`hermiston-geocolor-map/`](hermiston-geocolor-map/) — GOES-18 GeoColor
  satellite image of the Hermiston area at full resolution.

### Snow

- [`pass-snow-graphic/`](pass-snow-graphic/) — mountain pass snow card
  (Cascades, Blue Mountains, Oregon Cascades presets) from a small JSON file.
- [`snow-level-chart/`](snow-level-chart/) — 5-day WM-6 snow level chart
  for a pass or ski area.
- [`i84-snow-depth-map/`](i84-snow-depth-map/) — Northeast Oregon snow
  depth along I-84 from SNODAS plus station reports.
- [`tahoe-blizzard-warning-map/`](tahoe-blizzard-warning-map/) — Lake Tahoe
  Blizzard Warning map with a highlighted quote from the warning text.
- [`pnw-snowpack-chart/`](pnw-snowpack-chart/) — water-year SWE against the
  median, plus a Washington + North Idaho percent-of-median station map.

### Climatology

- [`pnw-freeze-climatology/`](pnw-freeze-climatology/) — first fall
  freeze date, frost-free days, and how each has changed since 1961–1975.
- [`pnw-snow-climatology/`](pnw-snow-climatology/) — first measurable
  snowfall date and percent of Thanksgivings and Christmases with snow
  (white Christmas).
- [`tri-cities-temp-chart/`](tri-cities-temp-chart/) — 14-day observed
  and forecast highs against the 1991–2020 climatology.
- [`tri-cities-jja/`](tri-cities-jja/) — summer daily-high calendar, plus
  year-by-year departure grid and trend chart.
- [`tri-cities-equal-temp-reel/`](tri-cities-equal-temp-reel/) — reel of
  the parts of the year that share the same normal temperature.
- [`tri-cities-year-review-reel/`](tri-cities-year-review-reel/) — 2026 in
  review on the same year clock: highs, lows, departure, records, precip and
  sunshine, one reel each.

### Tri-Cities and Hermiston forecast and station graphics

- [`tri-cities-day-table/`](tri-cities-day-table/) — single-day forecast
  table at 3-hour steps.
- [`event-forecast-cards/`](event-forecast-cards/) — themed cards for
  Halloween, Thanksgiving and the Crunchwrap Crawl race.
- [`hermiston-station-graphics/`](hermiston-station-graphics/) — monthly
  summary and "This Morning's Low" from the Hermiston station sheet.
- [`station-rankings-graphic/`](station-rankings-graphic/) — top-10 card
  ranking places by temperature, rain, wind gusts, snow depth or snowfall,
  with bars shaded by the repo's color tables, from a small JSON file.
- [`state-extremes-map/`](state-extremes-map/) — a year's hottest, coldest,
  wettest, snowiest and driest spots in Washington, Oregon or British
  Columbia.
- [`question-card/`](question-card/) — square "question for followers" post
  with the logo, from one line of text.

### Fire

- [`fire-maps/`](fire-maps/) — one fire's NIFC perimeter, or every
  perimeter in a domain for a year. (Live active fires:
  `droplet/wildcad-fires-map/` above.)

### Geology and earthquakes

- [`county-geology-map/`](county-geology-map/) — geologic map for any
  Washington or Oregon county, using the shared geology colors.
- [`basement-depth-map/`](basement-depth-map/) — depth to Precambrian
  basement rock around the Nemaha Ridge, with curved geologic-map labels.
- [`columbia-river-basalt-map/`](columbia-river-basalt-map/) — depth to the
  bottom of the Columbia River Basalt across the Columbia Basin.
- [`wallowa-earthquakes-map/`](wallowa-earthquakes-map/) — every M3.0+
  earthquake on record in and around Wallowa County.

### Time, travel and video

- [`north-america-time-zones/`](north-america-time-zones/) — winter
  2026–27 time zones after western Canada stopped changing clocks.
- [`pnw-sunrise-map/`](pnw-sunrise-map/) — sunrise clock time across the
  PNW on the first fall-back without B.C./Alberta changing.
- [`kennewick-longest-day-chart/`](kennewick-longest-day-chart/) — the
  25-hour fall-back day in Kennewick.
- [`psc-flight-connections-map/`](psc-flight-connections-map/) — every
  airport reachable from PSC with zero or one layover.
- [`low-tracking-radar-loop/`](low-tracking-radar-loop/) — storm-following
  NEXRAD radar loop reel (1080x1920 MP4).
- [`cold-airmass-reel/`](cold-airmass-reel/) — reel (1080x1920 MP4) that
  follows an arctic airmass to the PNW along WM-6 700 mb back-trajectories,
  shading 700 mb temps below −15 °C.

## Shared resources

- [`maps/`](maps/) — reusable basemap data shared across mapping scripts:
  coastlines, borders, counties, roads and ~3 km Pacific Northwest
  terrain. Also holds the shared geology color
  table (`geology_classes.json`) and the crosswalks into it from USGS SGMC
  (`geology_sgmc.py`), WA DNR 1:100k (`geology_wadnr.py`) and DOGAMI OGDC-7
  (`geology_ogdc.py`); every geology map uses these, so rock classes keep
  the same colors across counties and states. Run
  `python3 geology_classes_preview.py` inside `maps/` to render a swatch
  sheet of the whole table. `curved_labels.py` is the shared curved lettering
  and callout style for regional geologic maps.
- [`assets/`](assets/) — shared brand assets (logo, etc.).

## Deployment (DigitalOcean droplet)

The live images at `images.ingallswx.com` are built by cron jobs on a
DigitalOcean droplet, from a checkout of this repo at
`/opt/ingalls-weather-scripts` that tracks **`main`**. Each deployed
project has a `deploy/` folder with its cron entry point and a
`crontab.example`; `droplet/tri-cities-7day-forecast/deploy/DEPLOY.md` is the
first-time droplet setup walkthrough (droplet, nginx, DNS, SSL, deploy key,
clone). To ship a change, merge it to `main`, then on the droplet:

```
cd /opt/ingalls-weather-scripts && git pull --ff-only
```

## Deployment conventions

Every project's cron entry point (`deploy/publish_*.py`, `deploy/
build_and_publish.py`, or equivalent) should take an `fcntl.flock`-based
exclusive, non-blocking lock on a `state/run.lock` file around its whole
run: try to acquire it, and if a previous invocation still holds it (still
running when the next scheduled tick fires -- a slow upstream fetch, a
larger-than-usual render, etc.), log that and exit cleanly instead of
running a second pass concurrently. This is what keeps a slow tick from
compounding into several overlapping runs competing for the same CPU.
Every current cron entry point in this repo follows this pattern --
`droplet/columbia-basin-alerts-map/deploy/publish_alerts.py` is a good short
reference for the exact shape (open the lock file, try/except
`BlockingIOError` around `fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)`,
release in a `finally`). Apply the same pattern to any new project's
cron entry point when it's built, even if the work itself seems too cheap
to ever realistically overlap -- consistency here is cheap, and it means
one less thing to remember to add later once it stops being cheap.
