# geocaching-dashboards

Two geocaching dashboards and a landing page for ingallswx.com, in the site's
style (Poppins, the Tempest/850 mb chart colors, light with an optional dark
mode). They're ported from the
[geocaching-dashboard](https://github.com/markingalls/geocaching-dashboard)
repo, which this replaces:

- **Geocaching Logbook** (`widget-logbook.html`): a year in review from a My
  Finds Pocket Query. From `geocaching_logbook.html` v1.0.9.
- **Lifetime Stats** (`widget-lifetime.html`): lifetime records and a
  Maidenhead (QTH) grid map. From `lifetime_stats.html` v2.x.6 on that repo's
  unmerged `Lifetime-Stats` branch.
- **Landing page** (`widget-landing.html`): links to the two. Always light (no dark mode).

Unlike the Tempest and 850 mb charts there's no server side at all. The
visitor picks their Pocket Query (.zip or .gpx) and their browser does the
rest, so there's no `server.py`, systemd unit, cron job or cache. The droplet
only serves the scripts:

```
browser (WordPress page, Custom HTML block: widget-*.html)
   │  GET https://images.ingallswx.com/geocaching/gc-common.js, gc-logbook.js ...
   ▼
nginx on the droplet ── static files from static/ (5-minute browser cache)

The Pocket Query never leaves the visitor's device.
```

With no cron entry point, the `flock` convention in the top-level README
doesn't apply here.

## Files

| File | What it is |
| --- | --- |
| `widget-logbook.html`, `widget-lifetime.html`, `widget-landing.html` | What goes in each page's WordPress Custom HTML block: the fonts, one `<div>` and the `<script>` tags. |
| `static/gc-common.js` | Shared code: styles, the title bar and file loader, Pocket Query parsing, formatting, maps, the PNG summary card, and the landing page. |
| `static/gc-logbook.js` | The Logbook. |
| `static/gc-lifetime.js` | Lifetime Stats. |
| `deploy/nginx-locations.conf` | The `/geocaching/` location for the 443 server block. |

The scripts are served from the droplet, not pasted into WordPress, for the
same reason as `hc-widget.js`: WordPress rewrites `&&` in inline scripts.
Everything, including the CSS and markup, is built by the scripts, so a `git
pull` updates the pages. Only a change to a `widget-*.html` file needs
pasting into WordPress again.

Third-party libraries are pinned with SRI hashes and loaded from jsDelivr
only when needed: Chart.js 4.6.3 (same pin as the Tempest charts), Leaflet
1.9.4 and JSZip 3.10.1. The logo for the summary card comes from
`images.ingallswx.com/widget/` (tempest-live-charts), which already sends
the CORS header the PNG export needs.

## What's on each page

Both dashboards share the top bar: **mi / km**, the **image button** (a
square 1080×1080 summary card; phones and tablets get the share sheet, like
the Tempest charts), a **sun/moon** light/dark switch (with no saved choice it
follows the device), and a **help** button. Below it are the file drop box and the
settings: Geocaching name (optional, for titles), UTC offset (decides which
day a find counts on, default `-08:00` as in the originals) and an optional
home point (decimal or `N 46° 12.345` style). Settings, units, dark mode, map
style and grid size are remembered in the visitor's browser
(`localStorage`, `gc.*` keys).

**Logbook** (pick the year; it starts on the latest): five stat tiles, big
moments (streak, biggest day and week, peak month, average D/T, lifetime
milestones like find #3,000 crossed that year, every 100th find of the
year), top countries and regions, finds by month (Chart.js), cache types,
container sizes, a 9×9 D/T grid, a map of the year's finds colored by cache
type with a places table, busiest days, toughest finds, extremes, and a
text summary with a Copy button.

**Lifetime Stats**: five stat tiles, finds by year (Chart.js; toggles to a cumulative line), the QTH grid
map (2-, 4- or 6-character squares shaded by finds, with optional outlines
of empty squares in view), and the records table (streak, biggest
day/month, fastest 100/1,000, distances, extremes, closest/furthest from
home, cache centroid, grid coverage).

### Changes from the originals

- Restyled to the site: Poppins, the Tempest card and button colors, light
  and dark. The cache-type colors on the map stay Geocaching's own.
- Donut charts became ranked bar lists, and the D/T scatter (dots piled on a
  9×9 lattice) became the D/T grid cachers know. Chart colors were checked
  with the dataviz palette validator: the bars use the Tempest chart blue
  `#1d7db0` (`#4f8fc9` dark), and the D/T grid uses a 6-step blue ramp
  (separate steps for dark). The QTH squares use the 10-step color table
  from the geocache_grid repo (1–4 `#fbfbb9` up to 1,000+ `#000000`, 65%
  fill), the same in light and dark.
- Basemaps: CARTO's tiles, which both originals used, now return an
  "API key required" image, so the maps use Esri's light/dark gray canvas
  (labels drawn above the data), OpenStreetMap streets and Esri satellite.
- Fixes: attended events were dated by their event date instead of the
  "Attended" log; Lifetime Stats never excluded locationless caches (it
  compared against the wrong type string) and its QTH tooltips showed a
  stray `$`; the Logbook's Countries tile was capped at 5; Lifetime's map
  setup threw on a missing element.
- Home is optional and has no fake default (the originals used 0, 0 or
  -122.8). Without it, east/west extremes are measured from the middle of
  your finds, and the home-distance records are left out.
- The cache centroid is the center of mass of your finds on the globe (3D
  average of unit vectors), to match Project-GC. The original used the
  geometric median, which sat about 180 km away for a PNW cacher with
  far-off finds.
- New record: largest grid cluster, the biggest group of found-in
  4-character squares joined edge to edge (wrapping at the dateline).
- No `alert()` pop-ups; errors show in the status line.
- Dates are YYYY-MM-DD throughout; nothing shows a time of day.

## Switching over

On the droplet, as root:

1. **Pull.**

   ```bash
   cd /opt/ingalls-weather-scripts && git pull --ff-only
   ```

2. **nginx.** Back up the config, add the include after the first
   `443 ssl` listen line, and check where it landed:

   ```bash
   cp /etc/nginx/sites-available/images /root/images.nginx.bak
   ```

   ```bash
   sed -i '0,/listen .*443 ssl/{/listen .*443 ssl/a\    include /opt/ingalls-weather-scripts/droplet/geocaching-dashboards/deploy/nginx-locations.conf;
   }' /etc/nginx/sites-available/images
   ```

   ```bash
   grep -n "listen\|include /opt" /etc/nginx/sites-available/images
   ```

   ```bash
   nginx -t && systemctl reload nginx
   ```

   To check, this should show `200`, `access-control-allow-origin: *` and
   `cache-control: public, max-age=300`:

   ```bash
   curl -s -o /dev/null -D - https://images.ingallswx.com/geocaching/gc-common.js | grep -i "^HTTP\|access-control\|cache-control"
   ```

3. **WordPress.** Make three pages (drafts first): the landing page and the
   two dashboards. Paste each `widget-*.html` whole into a Custom HTML block.
   The landing block links to `https://ingallswx.com/geocaching/logbook/` and
   `https://ingallswx.com/geocaching/lifetime-stats/`; if the pages end up
   elsewhere, change `data-logbook-url` and `data-lifetime-url` in the block.
   Preview each, load a Pocket Query, and publish.

4. **Archive the old repo.** Once the pages are live, point
   `markingalls/geocaching-dashboard`'s README (and `index.html` on GitHub
   Pages) at the new landing page, then archive the repo on GitHub
   (Settings → Archive this repository). GitHub Pages keeps serving an
   archived repo's site, so the old link still works.

## Updating later

After `git pull`, changes to `static/` reach visitors within five minutes
(browser cache). A change to `deploy/nginx-locations.conf` needs
`nginx -t && systemctl reload nginx`. Only a change to a `widget-*.html`
needs pasting into WordPress again.

## Testing locally

Serve `static/` and point a copy of a widget at it:

```bash
cd droplet/geocaching-dashboards/static && python3 -m http.server 8099
```

In a copy of `widget-logbook.html`, change
`https://images.ingallswx.com/geocaching/` to `http://127.0.0.1:8099/`,
open it in a browser and load a My Finds Pocket Query. Test with a real
Pocket Query, but keep it out of the repo: it holds your finds, logs and
coordinates.
