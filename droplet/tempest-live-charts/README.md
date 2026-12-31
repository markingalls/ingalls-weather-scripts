# tempest-live-charts

Live, interactive Chart.js versions of the Hermiston Tempest charts
(temperature and dew point, wind and gusts, sea-level pressure, and
accumulated precipitation against normal) for
<https://ingallswx.com/graphics/current-conditions/>. This replaces the
`tempest-temp-chart`, `tempest-wind-chart` and `tempest-pressure-chart`
PNG cron jobs, which rebuilt six images every 5 minutes and every hour
whether or not anyone was looking.

Now nothing runs until someone opens the page:

```
browser (WordPress page, Custom HTML block: widget.html)
   │  GET https://images.ingallswx.com/api/tempest/day?date=YYYY-MM-DD
   ▼
nginx on the droplet ── proxy_cache: serves its copy while still fresh
   │  (only on a miss)
   ▼
server.py (127.0.0.1:8095, systemd) ── its own per-day cache
   │  (only when that copy is older than 5 minutes)
   ▼
WeatherFlow Tempest REST API + NWS forecast high (cached 30 min)
```

- **Today:** data is at most 5 minutes old. The first visitor after the
  5 minutes are up triggers one fetch, and everyone else shares it.
  Simultaneous visitors share a single fetch too, through
  `proxy_cache_lock` and server.py's per-day lock.
- **Archive days** (the 5 "Archive Date" buttons): cached for 6 hours
  once the day has been over for 2 hours.
- **If Tempest is down:** the last good copy is served, and the subtitle
  says "station data delayed".
- The charts themselves are drawn in the visitor's browser, so the
  droplet does no image rendering at all.

Above the charts, a **Current Conditions dashboard** (shown with
"Current") is all dials:

- **Temperature:** a dial from -40 to 120 °F (-40 to 50 °C), colored
  like the temperature color table, with two smaller dials beside it for
  dew point (-20 to 80 °F / -30 to 30 °C, dew point colors) and relative
  humidity (0-100%). Each dial shows its unit (°F/°C, %) inside, above
  the number, as the wind and pressure dials do. Under those are the day's `H: 46.4° at 14:35` and
  `L: 32.8° at 06:10`.
- **Wind:** a compass with a green line toward where the wind comes from
  and the bearing (e.g. `245°`) under the center dot, drawn over the
  line ("Calm" when still); beside it a speedometer, 0-60 mph (0-100
  km/h, raised in whole steps when a gust goes past), colored like the
  wind table, with a thick needle for the wind and a thin one for the
  gust, the speed in bold and the gust smaller beneath it. The day's peak
  gust is underneath.
- **Pressure:** a 950-1050 mb dial with a gray needle for 3 hours ago,
  and the 3-hour trend.
- **Rain:** three gauges the same height: today (0-0.5 in / 0-12 mm),
  and narrower ones for the month so far (0-2 in / 0-50 mm) and the water year from
  October 1, e.g. "WY 2027" (0-10 in / 0-250 mm). Each top goes up to the
  next round number when a total passes it. The rain rate is under the
  gauges.
- **Solar:** a 0-1200 W/m² dial (higher if needed), gray through red
  and orange to white at 1150, with UV and today's
  peak under it.
- **Lightning:** strikes in 3 h, last strike, today, the month so far.
  When PurpleAir is set up (see below), **tapping the tile flips it to AQI**
  and back: a 0-500 US EPA
  AQI dial in the official category colors, the category, and the day's
  max and min with their times. The AQI is from PM2.5 with EPA's
  PurpleAir correction (the AirNow Fire and Smoke Map's), from the
  sensor's latest reading; max and min also use its 10-minute averages
  since midnight. On a day with no lightning yet, AQI is the side
  that shows first; a tap still flips it, for the rest of that visit.

The month and water-year totals add up
each earlier day, fetched once in the background; finished days are kept
in `/var/lib/tempest-live-charts/daily_rain.csv` (the unit's
`StateDirectory=`) so a restart doesn't download them again. That file
is a permanent daily archive (`date,rain_mm,strikes`, one line a day,
about 7 KB a year) going back to the station's install date; it feeds
the Precipitation chart's archive menus. An older `daily_totals.json` is
read once and folded into it.
An image button next to the units switch saves the dashboard as a
square 1080×1080 PNG. On phones and tablets every save button (dashboard
and charts) opens the share sheet instead, where **Save Image** puts it
in Photos; computers still download the file. A full-screen button
shows just the dashboard (true full screen where the browser allows it,
otherwise a full-window overlay, as on iPhone), keeps the screen awake
where supported, has a sun/moon button for dark mode (remembered; with no
saved choice it follows the device's light/dark setting; saved images
stay light), switches to a two-column layout on a tall screen (an iPad in portrait: Temperature and Wind full width, the other four two by two, sized up to fill it), shrinks everything to fit the window's height (an iPad
with the browser's bars showing), and refreshes every minute just after
HH:MM:00. Adding
`?pdial=0` to the page address (or `data-pressure-dial="0"` on the
widget) shows a plain pressure chip instead of the dial. These come from the API's `current` block. It's worked out from the
station's readings, with Tempest's own station summary used for feels
like, Rain Check rain totals and lightning history when it answers. A
**°F / °C** switch at the top changes the dashboard and the charts
(°C also switches wind to km/h, rain to mm and lightning distance to km).
Pressure (mb) and solar (W/m²) don't change. The browser remembers the
choice.

Picking an **Archive** date swaps the dashboard for a **Daily Almanac** of
that day in the same tiles, from the API's `daily` block: temperature
(a dial with the day's low-to-high span lit, high/low with times,
average, dew point and humidity ranges), wind (average speed, mostly-from
direction on the compass, peak gust and highest wind with times),
pressure (a range dial, high/low with times, change over the day), rain
(total, max rate, and the month and water year through that date), solar
(peak W/m² and when, max UV, total kWh/m²) and lightning (strikes,
closest and last, month through that date). It saves a square PNG too;
full screen stays with Current.

A Chart row (Temperature / Wind / Pressure) shows one chart at a
time, and the browser remembers the last one picked. While "Current" is
showing, the page refreshes itself every 5 minutes, timed to just after
the server's cache expires; a hidden tab skips refreshes and catches up
when shown again.

The page works at any width. On screens narrower than 520 px the time
axis switches from 3-hour to 6-hour ticks. Each chart has an image-icon
button that saves a square 1080×1080 PNG: title, current readouts, the
chart and the logo.

## Files

| File | What it is |
| --- | --- |
| `server.py` | Data API. Python standard library only, so no venv is needed. |
| `widget.html` | What goes in the WordPress Custom HTML block: markup, styles and one `<script src>` line. |
| `static/hc-widget.js` | The chart code, served at `images.ingallswx.com/widget/hc-widget.js`. It is kept out of the block because WordPress rewrites `&&` in inline scripts (to `&#038;&#038;`), which breaks them on the published page even though the editor preview works. |
| `static/ingalls_weather_logo.png` | Logo for the charts and exports, served at `/widget/`. |
| `deploy/tempest-live-charts.service` | systemd unit. |
| `deploy/.env.example` | Template for `.env` (`TEMPEST_API_KEY`, optional PurpleAir settings). |
| `deploy/nginx-cache.conf` | `proxy_cache_path`, goes in `/etc/nginx/conf.d/`. |
| `deploy/nginx-locations.conf` | `/api/tempest/` and `/widget/` locations for the 443 server block. |

### API

- `GET /api/tempest/day`: today, in Pacific time.
- `GET /api/tempest/day?date=YYYY-MM-DD`: any of the last 7 days.
- `GET /api/tempest/day?live=1`: today, cached only until the next
  HH:MM:00, for the full-screen dashboard's once-a-minute refresh. Every
  viewer shares at most one Tempest fetch per minute. nginx's cache key
  includes `live`, so after this was added nginx needed a reload.
- `GET /api/tempest/aqi`: today's AQI, max and min from PurpleAir
  (404 when it isn't set up). The page calls it only while the AQI side
  is showing.
- `GET /api/tempest/rain`: daily rain in mm from the archive start
  through today (`start`, `today`, `rain_mm`, with `null` for a day
  without data, and `pending`, the days still downloading), for the
  Precipitation chart.
- `GET /api/tempest/health`: returns `ok`.

The day response has the station label, the day's start and end (epoch
seconds), the NWS forecast high (today only), `fetched_at`, `stale`, and
`obs` arrays: `t`, `temp_f`, `dew_f`, `wind_mph`, `gust_mph`, `dir_deg`
and `slp_mb`.

## Switching over

Run all of these on the droplet as root.

1. **Pull.** The checkout tracks `main`.

   ```bash
   cd /opt/ingalls-weather-scripts && git pull --ff-only
   ```

2. **Key.** Use the same `TEMPEST_API_KEY` value that is in `crontab -l`.

   ```bash
   cd /opt/ingalls-weather-scripts/droplet/tempest-live-charts && cp deploy/.env.example .env && chmod 600 .env && nano .env
   ```

3. **Service.**

   ```bash
   cp /opt/ingalls-weather-scripts/droplet/tempest-live-charts/deploy/tempest-live-charts.service /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now tempest-live-charts
   ```

   ```bash
   curl -s localhost:8095/api/tempest/health; curl -s localhost:8095/api/tempest/day | head -c 300; echo
   ```

   The first command should print `ok`, and the second the
   start of a JSON day. If it doesn't, check
   `journalctl -u tempest-live-charts -n 50`.

4. **nginx.** Add the cache zone:

   ```bash
   mkdir -p /var/cache/nginx && cp /opt/ingalls-weather-scripts/droplet/tempest-live-charts/deploy/nginx-cache.conf /etc/nginx/conf.d/tempest-live-charts.conf
   ```

   Ubuntu's nginx doesn't create `/var/cache/nginx`, and `nginx -t`
   fails without it.

   Then include the two `location` blocks from `deploy/nginx-locations.conf`
   in the server block that has `listen 443 ssl`. These commands back up
   the config, add the include line after the first `443 ssl` listen line,
   and show where it landed:

   ```bash
   cp /etc/nginx/sites-available/images /root/images.nginx.bak
   ```

   ```bash
   sed -i '0,/listen .*443 ssl/{/listen .*443 ssl/a\    include /opt/ingalls-weather-scripts/droplet/tempest-live-charts/deploy/nginx-locations.conf;
   }' /etc/nginx/sites-available/images
   ```

   ```bash
   grep -n "listen\|include /opt" /etc/nginx/sites-available/images
   ```

   Test the config and reload:

   ```bash
   nginx -t && systemctl reload nginx
   ```

   To check, run this twice. The first run should show
   `X-Cache-Status: MISS` and the second `HIT`, and both should show
   `Access-Control-Allow-Origin: *`.

   ```bash
   curl -s -o /dev/null -D - https://images.ingallswx.com/api/tempest/day | grep -i "x-cache\|access-control"
   ```

5. **WordPress.** Start with a draft page: add a Custom HTML block, paste
   all of `widget.html` into it, and preview. Once it looks right, open
   the Current Conditions page, replace the old Custom HTML block (the one
   with the PNG `<img>` tags and the Same Time/Archive Date script) with
   the contents of `widget.html`, and update the page.

6. **Retire the PNG jobs.** Done December 2026: the six Tempest cron
   lines and the old `hermiston_*.png` files were removed from the
   droplet, and the `tempest-temp-chart`, `tempest-wind-chart` and
   `tempest-pressure-chart` folders from this repo (still in the git
   history).

To **roll back**, restore the old folders from git history, put the old
Custom HTML block back (WordPress keeps page revisions) and restore the
cron lines.

## Precipitation chart

The fourth button in the chart row, **Precipitation**, plots the
station's accumulated rain (blue) against the PRISM 1991-2020 daily
normal at the station (green), like the old "Highland Hills
Precipitation" page. With it selected the Time row reads **Period:
Month | Water Year**, and drop-down menus pick the month and year (or
the water year, October 1 to September 30). The default is the current
month and water year. Above the chart: Station Total, Normal to Date,
and Percent of Normal with the difference (brown under 75%, teal over
125%). The caption under it says how far the data goes and the full
period's normal. The save button names the file e.g.
`hermiston-precipitation-2026-12-in.png`.

The chart reads `GET /api/tempest/rain`. The first time the new server
starts it downloads every day since the station was installed, one day
at a time in the background (a few minutes; the chart shows what it has
and fills in as it goes). Set `TEMPEST_ARCHIVE_START=YYYY-MM-DD` in
`.env` to start the archive at another date.

## Air quality (PurpleAir)

Optional. Add to `.env` on the droplet, then `systemctl restart
tempest-live-charts`:

```
PURPLEAIR_API_KEY=...        # a READ key from https://develop.purpleair.com
PURPLEAIR_SENSOR_INDEX=...   # the number after "select=" in the sensor's map link
# PURPLEAIR_READ_KEY=...     # only for a private sensor
```

Without both, the day response has no `aqi_available` and the Lightning
tile doesn't flip. PurpleAir is asked only while someone has the AQI
side on screen: the page then calls `/api/tempest/aqi` (and again with
its refreshes while that side stays up), which nginx and the server cache
for 15 minutes (`AQI_CACHE_SECONDS` in `server.py`), so every viewer
shares one PurpleAir refresh per 15 minutes at most, and none at all while nobody is looking at AQI. Each
request gets the 10-minute history since the last one, so the day's max
and min still cover the hours nobody was looking. If PurpleAir doesn't answer
(or the account is out of API points), today's last good reading is kept
and the server waits 5 minutes before trying again. `journalctl -u tempest-live-charts` shows
"air quality: PurpleAir sensor ..." at startup when it's on.

## Updating later

After `git pull`:

- If `server.py` changed, run `systemctl restart tempest-live-charts`.
- If `deploy/tempest-live-charts.service` changed, copy it to
  `/etc/systemd/system/` and run `systemctl daemon-reload` before the restart.
- If `static/hc-widget.js` changed, nothing else is needed. Browsers pick
  it up within 5 minutes.
- If `deploy/nginx-locations.conf` changed, run `nginx -t && systemctl reload nginx`.
- Only a change to `widget.html` needs pasting into WordPress again.

## Notes

- `image-hit-stats` counted the PNG loads. Page views now show up as
  `/api/tempest/day` requests in `images-access.log`. Only cache misses
  reach Python, but nginx logs every request.
- The widget loads Chart.js 4.6.3 from jsDelivr, with a pinned SRI hash,
  and Poppins from Google Fonts.
- Times are 24-hour Pacific throughout.

## Testing locally

```bash
TEMPEST_API_KEY=... LISTEN_PORT=8095 python3 server.py
```

Then point a copy of `widget.html` at it by setting the root div's
`data-api` to `http://127.0.0.1:8095/api/tempest/day`. `TEMPEST_BASE_URL`
and `NWS_BASE_URL` can be pointed at a mock server.
