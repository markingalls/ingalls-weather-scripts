# Ingalls Weather Scripts

Scripts and tools for Ingalls Weather's forecasting, social, and mapping
workflows. Each project lives in its own directory with its own README.

## Projects

- [`columbia-basin-alerts-map/`](columbia-basin-alerts-map/) — generates a
  styled map of active NWS weather alerts across the Columbia Basin for
  Instagram.
- [`western-us-noaa-outlooks/`](western-us-noaa-outlooks/) — generates
  styled Western U.S. maps for a range of NOAA outlooks: CPC extreme heat,
  temperature, and precipitation (6–10 day, 8–14 day, week 3–4); SPC fire
  weather and severe weather; and WPC excessive rainfall.
- [`columbia-basin-temps/`](columbia-basin-temps/) — the canonical
  Columbia Basin temperature map (same domain as
  `columbia-basin-alerts-map/`): high, low, or a specific hour's temps,
  from WM-6 3km, NOAA HRRR, ECMWF IFS, or ECMWF AIFS.
- [`850-700-temp-chart/`](850-700-temp-chart/) — generates a styled
  meteogram of the WindBorne WM-6 ensemble spread for a pressure-level
  temperature at a point (defaults to KPSC / 850 mb), compared against
  long-term climatology.
- [`columbia-basin-lightning-map/`](columbia-basin-lightning-map/) — the
  canonical Columbia Basin lightning map (same domain as
  `columbia-basin-alerts-map/`): the last 24 hours of GLM flash detections,
  sourced from GOES-18.
- [`columbia-basin-lightning-realtime-map/`](columbia-basin-lightning-realtime-map/)
  — real-time companion to `columbia-basin-lightning-map/`: the last 2
  hours of GLM flash detections, with finer 0-30/30-60/60-120 minute
  recency bands for watching an active storm right now.
- [`columbia-basin-lightning-daily-map/`](columbia-basin-lightning-daily-map/)
  — 5-day rolling archive of full-day lightning summaries, one map per
  region per day (Columbia Basin, Portland Metro, Pacific Northwest, BC
  Interior), from the same GOES-18 GLM data as the 24h/2h maps.
- [`lower-mainland-victoria-lightning-map/`](lower-mainland-victoria-lightning-map/)
  — one-off map of a single past calendar day's GLM lightning flash
  detections zoomed to Whistler, Hope, Port Renfrew, and Everett (Metro
  Vancouver, the Fraser Valley, southern Vancouver Island, and the
  northwest Puget Sound corridor), sourced from GOES-18.
- [`dew-point-storm-map/`](dew-point-storm-map/) — one-off map of today's
  maximum dew point depression across British Columbia, Washington,
  Oregon, and Idaho, with a dashed red outline where ECMWF IFS's fields
  are consistent with thunderstorms today.
- [`pnw-cpc-hazards-map/`](pnw-cpc-hazards-map/) — the CPC Day 8–14
  heavy snow, heavy precipitation, and high wind hazard outlooks layered on
  one map over the Pacific Northwest and interior West, in CPC's own colors.
- [`wildcad-fires-map/`](wildcad-fires-map/) — the canonical map of
  currently active wildfires across the same domain as
  `dew-point-storm-map/`, merged from WildCAD-E (US dispatch centers),
  CAL FIRE (via NIFC WFIGS), BC Wildfire Service, and Alberta Wildfire.
- [`fire-perimeter-map/`](fire-perimeter-map/) — zoomed local map of a
  single wildfire's current NIFC-mapped perimeter (defaults to the
  Colwash Fire, WA), against county lines, a highway hierarchy, and
  nearby towns, all fetched live for whichever fire it's pointed at.
- [`fire-history-map/`](fire-history-map/) — every wildfire perimeter
  from a given year (default 2026) that falls inside a fixed map domain
  (default: Benton City, WA), each fire a different color, same
  road/town styling as `fire-perimeter-map`.
- [`hrrr-smoke-chart/`](hrrr-smoke-chart/) — generates styled meteograms of
  NOAA HRRR smoke (near-surface as AQI or raw µg/m³, or vertically
  integrated) for one or more points over a full 48-hour HRRR cycle
  (defaults to Kennewick, WA and Hermiston, OR).
- [`north-america-time-zones/`](north-america-time-zones/) — map of
  North America's time zones for winter 2026–27, reflecting the Canadian
  provinces/territories that stopped changing clocks in 2026 (B.C.,
  Alberta, Manitoba, N.W.T., parts of northwestern Ontario).
- [`pnw-sunrise-map/`](pnw-sunrise-map/) — map of local sunrise clock time
  across the Pacific Northwest and southern B.C./Alberta for a given date
  (defaults to Nov 1, 2026, when B.C. and Alberta don't fall back).
- [`kennewick-longest-day-chart/`](kennewick-longest-day-chart/) — chart
  comparing the 25-hour fall-back day, the 24-hour summer solstice, and the
  23-hour spring-forward day in Kennewick, with sunrise/sunset shading.
- [`tri-cities-7day-forecast/`](tri-cities-7day-forecast/) — generates a
  TV-style 7-day forecast graphic for the Tri-Cities: day-of-week, high/low
  temps, and a daytime-condition icon per day, from the NWS forecast.
- [`halloween-trick-or-treat-forecast/`](halloween-trick-or-treat-forecast/)
  — Halloween-themed spin on `tri-cities-7day-forecast/`: three cards
  (default 16:00, 18:00, and 20:00) for trick-or-treat night in the Tri-Cities,
  Yakima, or Hermiston, with feels-like temps, precip chance, wind, and
  what-to-wear tips.
- [`crunchwrap-crawl-forecast/`](crunchwrap-crawl-forecast/) — taco-themed
  race-day forecast for the Tri-Cities Crunchwrap Crawl: three cards for the
  start, last year's winning time, and cutoff, with feels-like temps, precip chance,
  wind, and runner tips.

- [`tri-cities-day-table/`](tri-cities-day-table/) — generates a
  single-day forecast table for the Tri-Cities (defaults to the next
  Wednesday): temperature and chance of precip at 3-hour steps, from NWS
  hourly and the ECMWF ensemble.

- [`thanksgiving-forecast/`](thanksgiving-forecast/) — autumn-themed
  Thanksgiving Day forecast for the Tri-Cities: four cards (default 07:00,
  11:00, 15:00, 19:00) with feels-like temps, precip chance, wind, and
  holiday tips.

- [`hermiston-morning-low/`](hermiston-morning-low/) — generates a
  square TV-style "This Morning's Low" graphic for the Hermiston weather
  station, from the station's daily-summary Google Sheet.
- [`tri-cities-temp-chart/`](tri-cities-temp-chart/) — generates a styled
  14-day chart of Tri-Cities daily high temperature: 7 days observed
  (xmACIS) and 7 days forecast (WindBorne MetaMesh), against 1991-2020
  daily climatology (percentile shading and normal from xmACIS; record
  highs pooled across Tri-Cities-area stations).
- [`tri-cities-jja-calendar/`](tri-cities-jja-calendar/) — generates a
  wall-calendar-style graphic of Tri-Cities daily high temperature across
  meteorological summer (June-July-August): one cell per day, shaded on a
  purple-to-maroon spectrum by that day's departure from the 1991-2020
  average (xmACIS).
- [`tri-cities-jja-history/`](tri-cities-jja-history/) — companion
  graphics to `tri-cities-jja-calendar`: a year-over-year grid of
  Tri-Cities JJA high-temperature departure from the 1991-2020 average
  (years across as columns, June/July/August/season as rows), plus a
  line chart of raw JJA mean high across the station's full usable
  period of record (back to 1894) against that same average (xmACIS).

- [`pnw-snowpack-chart/`](pnw-snowpack-chart/) — generates a styled
  water-year (Oct 1 – Aug 1) chart of Pacific Northwest snowpack: this
  year's regional snow-pillow snow water equivalent across WA, OR, ID
  (NRCS SNOTEL), and southern BC's Pacific Northwest drainages (BC River
  Forecast Centre) against the 1991-2020
  daily median.

- [`snow-level-chart/`](snow-level-chart/) — generates a styled 5-day
  snow level chart from the WindBorne WM-6 temperature profile, with dotted
  reference lines; built-in sites for Snoqualmie Pass and Mount Hood.

- [`rrfs-wind-cross-section/`](rrfs-wind-cross-section/) — styled
  vertical cross section of NOAA RRFS winds from the ground to 700 mb
  along a line (defaults to Irrigon to Tollgate, OR), shaded with the
  Tempest station wind chart's color table, with barbs and terrain.

- [`blue-mountains-downslope-map/`](blue-mountains-downslope-map/) —
  one-off map of the latest NOAA RTMA 2m temperature with 10m wind
  streamlines and terrain contours over the Tri-Cities, Walla Walla, and
  northern Blue Mountains, to show downslope flow off the Blues warming
  Pendleton and Hermiston.

- [`tri-cities-equal-temp-reel/`](tri-cities-equal-temp-reel/) — renders
  a vertical FB/IG reel (MP4) of a year-clock pie that lights up the
  periods of the year sharing the same 1991-2020 normal daily average
  temperature at KPSC, as a temperature sweeps from coldest to warmest.

- [`pnw-precip-type-map/`](pnw-precip-type-map/) — TV-style "forecast
  highs and weather" map of the Pacific Northwest for tomorrow: rain / mix /
  snow shading (light/moderate/heavy) and highs at select cities, from
  ECMWF IFS.

- [`hermiston-monthly-summary/`](hermiston-monthly-summary/) — generates a
  square monthly weather summary graphic for the Hermiston, OR station from
  the Hermiston Weather sheet, colored with the sheet's own per-value colors.
- [`la-alerts-map/`](la-alerts-map/) — one-off square variant of
  `columbia-basin-alerts-map/` for Greater Los Angeles, including coastal
  and offshore marine alerts.
- [`tpw-wm6-ensemble-map/`](tpw-wm6-ensemble-map/) — one-off map of total
  precipitable water for a single valid time, from the WindBorne
  WeatherMesh-6 global ensemble mean, spanning Hawaii to the northwest
  corner of Saskatchewan.
- [`tempest-live-charts/`](tempest-live-charts/) — live Chart.js
  temperature/dew point, wind/gust and sea-level pressure charts for the
  Current Conditions page, drawn in the visitor's browser from a small
  cached data API on the droplet (`images.ingallswx.com/api/tempest/day`,
  at most 5 minutes old, fetched only when someone is looking). Each chart
  saves a square PNG. Replaces the three `tempest-*-chart` PNG cron jobs
  below.
- [`tempest-temp-chart/`](tempest-temp-chart/) — generates a styled
  same-day temperature chart from a personal WeatherFlow Tempest station:
  air temperature and dew point lines across the full 24-hour local
  calendar day, with current-conditions readouts and the day's low and
  high circled and labeled. Formerly deployed at `images.ingallswx.com/hermiston_temp.png`; retired from the droplet in favor of `tempest-live-charts/`.
- [`tempest-wind-chart/`](tempest-wind-chart/) — sibling to
  `tempest-temp-chart/`, same station and same styling: a wind speed
  line plus gust dots across the full 24-hour local calendar day, with
  current-conditions wind (direction + mph) and gust readouts and the
  day's peak gust circled and labeled. Formerly deployed at `images.ingallswx.com/hermiston_wind.png`; retired from the droplet in favor of `tempest-live-charts/`.
- [`tempest-pressure-chart/`](tempest-pressure-chart/) — sibling to
  `tempest-temp-chart/`, same station and same styling: a sea-level
  pressure line (station pressure reduced via the standard barometric
  formula and the station's own elevation) across the full 24-hour local
  calendar day, with a current-conditions pressure readout and the day's
  high and low circled and labeled. Formerly deployed at `images.ingallswx.com/hermiston_pressure.png`; retired from the droplet in favor of `tempest-live-charts/`.
- [`pressure-gradient-chart/`](pressure-gradient-chart/) — generates
  styled multi-day (3 days by default) pressure-gradient charts between
  pairs of NWS stations (station A minus station B pressure), with a
  dotted zero line labeled "Onshore Flow" above and "Offshore Flow"
  below. Seven pairs deployed live (see `deploy/pairs.py`): AST-PDX,
  PDX-DLS, PDX-GEG, PDX-HRI, SEA-ELN, HRI-ALW, DLS-HRI, each bracketing a
  Pacific Northwest terrain gap or valley. Sourced from `api.weather.gov`'s
  per-station feed at each station's own ~5-minute reporting cadence
  (NWS ASOS/AWOS specials, not just the hourly METAR). Deployed live at
  `images.ingallswx.com/<slug>_gradient.png` per pair (e.g.
  `pdx_hri_gradient.png`), refreshed every 15 minutes. A second version
  per pair (`fetch_metamesh_gradient.py` + `build_forecast_chart.py`)
  plots the past day's observed gradient (solid) plus the next 5 days
  from WindBorne MetaMesh (dashed), deployed live at
  `images.ingallswx.com/<slug>_gradient_forecast.png` (refreshed hourly).

- [`elida-moisture-pnw-map/`](elida-moisture-pnw-map/) — one-off map of
  WM-6's ensemble chance of TPW > 1" (max over the next 10 days) tracking
  the moisture plume from Tropical Storm Elida up toward the Pacific
  Northwest.

- [`500mb-height-wind-map/`](500mb-height-wind-map/) — one-off map of 500
  mb geopotential height (contoured every 6 dam) and wind speed (shaded
  purple from 30 kt), from the WindBorne WeatherMesh-6 global ensemble
  mean, centered on Portland, OR and spanning north to SE Alaska.
- [`mslp-precip-map/`](mslp-precip-map/) — one-off map of mean sea level
  pressure (contoured every 4 hPa) and 3-hour accumulated precipitation
  (shaded in a standard QPF ramp), from the WindBorne WeatherMesh-6 global
  ensemble mean, same Portland-to-SE-Alaska domain as
  `500mb-height-wind-map/`.

- [`pnw-first-freeze-map/`](pnw-first-freeze-map/) — climatology map
  (same domain as `dew-point-storm-map/`) of each NOAA GHCN-Daily
  station's 1991-2020 average first fall date its low temperature drops
  to ≤32°F, plotted as dots across BC/WA/OR/ID.
- [`pnw-first-freeze-change-map/`](pnw-first-freeze-change-map/) —
  companion to `pnw-first-freeze-map/`: each long-record station's change
  in average first freeze date between 1961-1975 and 2006-2020.
- [`pnw-frost-free-days-map/`](pnw-frost-free-days-map/) — companion to
  `pnw-first-freeze-map/`: each station's 1991-2020 average frost-free
  period length (days between the last spring and first fall freeze).
- [`pnw-frost-free-days-change-map/`](pnw-frost-free-days-change-map/) —
  companion to `pnw-frost-free-days-map/`: each long-record station's
  change in average frost-free period length between 1961-1975 and
  2006-2020.

- [`pnw-low-landfall-map/`](pnw-low-landfall-map/) — reusable
  Instagram-portrait map of a Pacific surface low's landfall across the
  WindBorne WM-6 ensemble. It shows all 128 member tracks, the ensemble
  mean track (or cluster means when landfall is bimodal), and the chance
  of landfall within 100 km along the outer coast.

- [`pnw-mslp-precip-map/`](pnw-mslp-precip-map/) — one-off map of MSLP
  isobars + 3-hour precip over the Pacific Northwest for a single valid
  time, from WindBorne WM-6, with snow colors wherever ~3 km terrain sits
  above the model's freezing level.

- [`wm6-850mb-map/`](wm6-850mb-map/) — one-off map of 850 mb temperature
  and geopotential heights over the Pacific Northwest, with closed lows
  marked, from the WindBorne WeatherMesh-6 global ensemble mean, using the
  standard Ingalls temperature color table.

- [`county-earthquake-map/`](county-earthquake-map/) — one-off map of
  Washington, Oregon, and Idaho counties shaded by the largest earthquake
  on record in each, from the USGS ComCat catalog.

- [`wallowa-earthquakes-map/`](wallowa-earthquakes-map/) — map of every
  M3.0+ earthquake on record in and around Wallowa County, OR from USGS
  ComCat, with the most recent quake in red and circles sized by
  magnitude.
- [`wallowa-geology-map/`](wallowa-geology-map/) — geologic map of
  Wallowa County (USGS SGMC units and faults) with highways, cities, and
  the most recent M3+ earthquake marked.
- [`county-geology-map/`](county-geology-map/) — reusable 4:5 geologic
  map for any Washington or Oregon county (`--state OR --county Baker`),
  from WA DNR's 1:100,000 map or DOGAMI's OGDC-7, using the shared
  geology colors.

- [`high-surf-vs-coastal-flood/`](high-surf-vs-coastal-flood/) — static
  explainer graphic contrasting NWS High Surf and Coastal Flood alerts
  (cause, threat, who's at risk, what to do, and alert levels in official
  NWS colors).

- [`pnw-museums-list/`](pnw-museums-list/) — generates a styled,
  to-do-style Instagram graphic of a Pacific Northwest museum bucket
  list.

- [`psc-flight-connections-map/`](psc-flight-connections-map/) — US +
  southern Canada and world maps of every airport reachable from PSC with
  0 or 1 layovers, colored by layover airport, scraped from Wikipedia's
  airport "Airlines and destinations" tables.

- [`puget-sound-tornado-warnings-map/`](puget-sound-tornado-warnings-map/)
  — one-off map of every polygon-era (2007+) NWS Seattle Tornado Warning,
  over western Washington, with the most recent warning day highlighted
  (built for the 26 Nov 2026 King County warning).

- [`low-tracking-radar-loop/`](low-tracking-radar-loop/) — a 9:16
  Facebook Reel radar loop (KLGX by default) on a satellite basemap where
  the camera follows a surface low, tracked in HRRR MSLP, as it makes
  landfall. The workflow and house style for making new ones are in
  [`.claude/skills/radar-loop/SKILL.md`](.claude/skills/radar-loop/SKILL.md).

- [`lake-county-fireball-map/`](lake-county-fireball-map/) — one-off
  square graphic of the Dec 2, 2026 fireball over Lake County, OR,
  triangulated from GOES-18 and GOES-19 GLM detections and drawn over
  the GOES-18 infrared image.

- [`thanksgiving-snow-climatology-map/`](thanksgiving-snow-climatology-map/)
  — gridded map of how often the Pacific Northwest has had snow on Thanksgiving
  (measurable snowfall, or snow on the ground), built from every ACIS
  station's full period of record plus terrain, with major cities labeled.
- [`pnw-first-snowfall-map/`](pnw-first-snowfall-map/) — companion
  gridded map of the date by which half of winters have had their first
  measurable snowfall (NOAA's "first dates" method, 1991–2020) across the
  same Pacific Northwest domain, from ACIS stations plus terrain, with
  "Rare" where snow skips most winters.

- [`hermiston-geocolor-map/`](hermiston-geocolor-map/) — square,
  post-ready GOES-18 GeoColor satellite map of the Hermiston area at ABI's
  full 0.5 km resolution, from the newest 5-minute scan, with highways and
  cities styled like the geologic maps.

- [`hawaii-map/`](hawaii-map/) — styled reference basemap of the main
  Hawaiian Islands (land, counties, major roads, towns, summits) in the
  same look as the Columbia Basin maps; no weather data.
- [`honolulu-map/`](honolulu-map/) — companion city-scale basemap of urban
  Honolulu (Pearl Harbor to Koko Crater) in the same full-bleed style:
  full-resolution Census shoreline, street grid, neighborhoods; no
  weather data.
- [`oahu-map/`](oahu-map/) — island-scale Oʻahu basemap in the same
  full-bleed style: towns, ranges, urban-area shading, runways; no
  weather data.
- [`hawaii-full-map/`](hawaii-full-map/) — the entire Hawaiian chain, Kure
  Atoll to the Big Island, with every Honolulu County island (Oʻahu and
  the Northwestern Hawaiian Islands) circled in red; same full-bleed
  style, no weather data.
- [`seattle-distance-map/`](seattle-distance-map/) — the Honolulu-to-Kure
  distance (1,371 mi) laid out from Seattle along the great circle,
  for scale; Seattle to Omaha (1,370 mi) is a near-exact match.
- [`image-hit-stats/`](image-hit-stats/) — small self-hosted hit-count
  dashboard for everything served from `images.ingallswx.com`, built from
  the droplet's nginx access log.

## Shared resources

- [`maps/`](maps/) — reusable basemap data shared across mapping scripts:
  coastlines, borders, counties, roads, ~3 km Pacific Northwest terrain,
  and Hawaii-only counties, roads, and Oʻahu land (used by `hawaii-map/`,
  `honolulu-map/`, and `oahu-map/`). Also holds the shared geology color
  table (`geology_classes.json`) and the crosswalks into it from USGS SGMC
  (`geology_sgmc.py`), WA DNR 1:100k (`geology_wadnr.py`) and DOGAMI OGDC-7
  (`geology_ogdc.py`); every geology map uses these, so rock classes keep
  the same colors across counties and states. Run
  `python3 geology_classes_preview.py` inside `maps/` to render a swatch
  sheet of the whole table.
- [`assets/`](assets/) — shared brand assets (logo, etc.).

## Deployment (DigitalOcean droplet)

The live images at `images.ingallswx.com` are built by cron jobs on a
DigitalOcean droplet, from a checkout of this repo at
`/opt/ingalls-weather-scripts` that tracks **`main`**. Each deployed
project has a `deploy/` folder with its cron entry point and a
`crontab.example`; `tri-cities-7day-forecast/deploy/DEPLOY.md` is the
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
`columbia-basin-alerts-map/deploy/publish_alerts.py` is a good short
reference for the exact shape (open the lock file, try/except
`BlockingIOError` around `fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)`,
release in a `finally`). Apply the same pattern to any new project's
cron entry point when it's built, even if the work itself seems too cheap
to ever realistically overlap -- consistency here is cheap, and it means
one less thing to remember to add later once it stops being cheap.
