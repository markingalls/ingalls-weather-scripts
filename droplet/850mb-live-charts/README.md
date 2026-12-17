# 850mb-live-charts

Live, interactive Chart.js versions of the 850 mb temperature charts (the
WM-6 ensemble spread against the 1991-2020 climatology) for the nine cities
on the site: Tri-Cities, Hermiston, Portland, Seattle, Spokane, Eugene,
Bellingham, Bend and Prince George. This replaces the
`850-700-temp-chart/deploy/publish_charts.py` cron job, which fetched and
rendered nine PNGs every 3 hours (72 matplotlib renders a day) whether or
not anyone was looking. Same idea as
[`tempest-live-charts`](../tempest-live-charts/) for Current Conditions.

Now nothing runs until someone opens the page:

```
browser (WordPress page, Custom HTML block: widget.html)
   │  GET https://images.ingallswx.com/api/wm6/850?loc=tricities
   ▼
nginx on the droplet ── proxy_cache: serves its copy while still fresh
   │  (only on a miss)
   ▼
server.py (127.0.0.1:8096, systemd) ── its own per-city cache
   │  (only once that copy has passed a 3-hourly refresh time)
   ▼
WindBorne WM-6 point forecast (+ climatology, read from disk)
```

- **Only the 00, 03, 06, ... 21z runs are served.** WM-6 runs hourly, each
  ready around HH:50, but the server asks WindBorne for a specific run by
  `initialization_time`: the 00z run from 00:50 to 03:50 UTC, the 03z run
  from 03:50 to 06:50, and so on. The in-between runs are never shown. A
  city's copy is kept until the next window opens, so WindBorne is asked at
  most eight times a day per city, only for cities somebody actually opens.
- **If a run is late** (not out yet at :50, WindBorne answers 400 "No
  forecast outputs found"), the previous 3-hourly run is served and the new
  one is tried again every 5 minutes until it's out. An open page follows
  the same 5-minute retry. Simultaneous visitors share one fetch
  (`proxy_cache_lock` and server.py's per-city lock).
- **If WindBorne is down:** the last good copy is served, the subtitle
  says "forecast update delayed", and it's tried again after 5 minutes.
- **Climatology** never changes, so it's read from the files
  `850-700-temp-chart/deploy/seed_climatology.py` already put in
  `850-700-temp-chart/deploy/climatology/` on the droplet, and smoothed with
  the same harmonic fit as `build_chart.py` (checked against it: the
  curves match to a millionth of a degree). A city with no seeded file is
  fetched from NOAA PSL once and kept in `/var/lib/850mb-live-charts/`.
- The charts are drawn in the visitor's browser, so the droplet does no
  image rendering at all.

The page has two button rows, **State / Province** (British Columbia,
Oregon, Washington) and **Location** (that state's cities, alphabetical),
and always opens on Washington > Tri-Cities. Picking a state opens its
first location. Temperatures are always °C, as is usual for upper-air
charts. Then the chart: the ensemble mean (green),
the 25–75th and 10–90th percentile bands, a faint 1st–99th band behind
them, and the climatology (dashed orange), with a dotted line at the
current time. Hovering or tapping shows the mean, both percentile ranges
and the climatology at that time (Pacific, 24-hour). The y-axis is fixed
to the p10/p90 envelope plus 5 °C, as on the PNG. The image button
saves a square 1080×1080 PNG (title, chart, logo, sources), through the
share sheet on phones and tablets so **Save Image** puts it in Photos.
While the page is open it reloads itself a minute after each 3-hourly
refresh time; a hidden tab catches up when shown again.

`widget.html` options, on the `#wm6-widget` div:

- `data-loc="seattle"` opens on that city instead of Tri-Cities.
- `data-buttons="0"` hides both button rows, for a page that shows one city.

## Files

| File | What it is |
| --- | --- |
| `server.py` | Data API. Python standard library only, so no venv is needed. |
| `widget.html` | What goes in the WordPress Custom HTML block: markup, styles and one `<script src>` line. |
| `static/wm6-widget.js` | The chart code, served at `images.ingallswx.com/wm6/wm6-widget.js` (kept out of the block because WordPress breaks `&&` in inline scripts). ASCII only, since nginx serves it without a charset. |
| `deploy/850mb-live-charts.service` | systemd unit. |
| `deploy/.env.example` | Template for `.env` (`WB_API_KEY`). |
| `deploy/nginx-cache.conf` | `proxy_cache_path`, goes in `/etc/nginx/conf.d/`. |
| `deploy/nginx-locations.conf` | `/api/wm6/` and `/wm6/` locations for the 443 server block. |

The logo comes from tempest-live-charts' `/widget/` location.

### API

- `GET /api/wm6/850?loc=<slug>`: one city (`tricities`, `hermiston`,
  `portland`, `seattle`, `spokane`, `eugene`, `bellingham`, `bend`,
  `princegeorge`; default `tricities`). Returns the label, station,
  coordinates, `level`, `model`, `init` (the WM-6 run), `climo_period`,
  `fetched_at`, `stale`, `locations`, and `series`: `t` (epoch seconds),
  `mean`, `p01`, `p10`, `p25`, `p75`, `p90`, `p99` and `climo`, all °C to
  0.1.
- `GET /api/wm6/health`: returns `ok`.

## Switching over

Run all of these on the droplet as root.

1. **Pull.**

   ```bash
   cd /opt/ingalls-weather-scripts && git pull --ff-only
   ```

2. **Key.** Use the same `WB_API_KEY` value that is in `crontab -l`.

   ```bash
   cd /opt/ingalls-weather-scripts/droplet/850mb-live-charts && cp deploy/.env.example .env && chmod 600 .env && nano .env
   ```

3. **Check the climatology files are there** (they should list nine
   files; any that are missing get fetched on first use, so this is just
   a sanity check):

   ```bash
   ls -l /opt/ingalls-weather-scripts/droplet/850-700-temp-chart/deploy/climatology/
   ```

4. **Service.**

   ```bash
   cp /opt/ingalls-weather-scripts/droplet/850mb-live-charts/deploy/850mb-live-charts.service /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now 850mb-live-charts
   ```

   ```bash
   curl -s localhost:8096/api/wm6/health; curl -s "localhost:8096/api/wm6/850?loc=tricities" | head -c 300; echo
   ```

   The first should print `ok`, the second the start of a JSON forecast.
   If not, check `journalctl -u 850mb-live-charts -n 50`.

5. **nginx.** Add the cache zone:

   ```bash
   cp /opt/ingalls-weather-scripts/droplet/850mb-live-charts/deploy/nginx-cache.conf /etc/nginx/conf.d/850mb-live-charts.conf
   ```

   Back up the site config, add the include line right after the
   tempest-live-charts one, and check where it landed:

   ```bash
   cp /etc/nginx/sites-available/images /root/images.nginx.bak2
   ```

   ```bash
   sed -i '\#include /opt/ingalls-weather-scripts/droplet/tempest-live-charts/deploy/nginx-locations.conf;#a\    include /opt/ingalls-weather-scripts/droplet/850mb-live-charts/deploy/nginx-locations.conf;' /etc/nginx/sites-available/images
   ```

   ```bash
   grep -n "listen\|include /opt" /etc/nginx/sites-available/images
   ```

   Test and reload:

   ```bash
   nginx -t && systemctl reload nginx
   ```

   Run this twice: the first should show `X-Cache-Status: MISS`, the
   second `HIT`, both with `Access-Control-Allow-Origin: *`.

   ```bash
   curl -s -o /dev/null -D - "https://images.ingallswx.com/api/wm6/850?loc=tricities" | grep -i "x-cache\|access-control\|cache-control"
   ```

6. **WordPress.** Try it on a draft page first: a Custom HTML block with
   all of `widget.html`, then preview. Once it looks right, replace the
   PNG `<img>` block(s) on the 850 mb page with it and update the page.
   If each city has its own page, give each its own block with
   `data-loc` set (and `data-buttons="0"` if the buttons aren't wanted).

7. **Retire the PNG job.** Once the page is switched, remove the
   `850-700-temp-chart/deploy/publish_charts.py` line from `crontab -e`
   and the old images:

   ```bash
   rm /var/www/images/850mb_*.png
   ```

   Anything else that still links to those PNGs (Instagram bio links,
   other pages) will break, so check first. `850-700-temp-chart` itself
   stays: its `fetch_forecast.py` + `build_chart.py` are still how to
   make a one-off PNG for Instagram, and its `deploy/climatology/` files
   are what this service reads, so don't delete that folder.

To **roll back**, put the cron line back and the old Custom HTML block
(WordPress keeps page revisions).

## Updating later

After `git pull`:

- If `server.py` changed, run `systemctl restart 850mb-live-charts`.
- If the `.service` file changed, copy it to `/etc/systemd/system/` and
  `systemctl daemon-reload` before the restart.
- If `static/wm6-widget.js` changed, nothing else. Browsers pick it up
  within 5 minutes.
- If `deploy/nginx-locations.conf` changed, `nginx -t && systemctl reload nginx`.
- Only a change to `widget.html` needs pasting into WordPress again.
- Adding a city: add it to `LOCATIONS` in `server.py` and under its
  state in `REGIONS` in `static/wm6-widget.js`. Its climatology is fetched on first use.

## Notes

- `image-hit-stats` counted the `850mb_*.png` loads. Page views now show
  up as `/api/wm6/850` requests in `images-access.log`.
- Chart.js 4.6.3 from jsDelivr with a pinned SRI hash, Poppins from Google
  Fonts, both as on the Current Conditions page.
- Times on the page are 24-hour Pacific; the init time is UTC.

## Testing locally

```bash
WB_API_KEY=... LISTEN_PORT=8096 python3 server.py
```

Then point a copy of `widget.html` at it by setting the root div's
`data-api` to `http://127.0.0.1:8096/api/wm6/850`. `WB_BASE_URL`,
`PSL_BASE_URL` and `CLIMATOLOGY_DIR` can be pointed at a stand-in server
or folder.
