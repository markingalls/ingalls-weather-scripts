# Tri-Cities Summer (JJA) High Temperature Graphics

Tri-Cities daily high temperature across meteorological summer (June-July-August) against the 1991-2020 average, from ACIS: a wall-calendar view of one summer, plus longer-run views (a year-by-year departure grid and a trend chart) that share one history fetch.

| Graphic | Scripts |
|---|---|
| [One-summer calendar](#one-summer-calendar) | `build_calendar.py`, `fetch_jja_highs.py` |
| [History grid and trend chart](#history-grid-and-trend-chart) | `build_history_grid.py`, `build_trend_chart.py`, `fetch_jja_history.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## One-summer calendar

Generates a wall-calendar-style graphic of Tri-Cities daily high
temperature across meteorological summer (June-July-August): a real
month grid (Sunday-Saturday columns) for each of the three months, one
cell per day showing that day's observed high and its departure from the
1991-2020 average, both from ACIS (the same backend behind
xmacis.rcc-acis.org). Each cell is shaded on a diverging purple-to-maroon
scale by that departure -- purple/blue for a below-normal day, white for
a day right at normal, orange through red to maroon for an above-normal
day -- so a summer's hot/cool stretches read at a glance instead of
requiring you to read every number.

Defaults to **KPSC** (Tri-Cities Airport, Pasco, WA) and the most
recently *completed* JJA, but any ACIS station and any year works.

### Files

- `fetch_jja_highs.py` -- pulls daily high temperature (element `maxt`),
  the NCEI 1991-2020 mean daily normal, and the departure from that
  normal, for June 1 - August 31 of a given year, from ACIS. Writes
  `jja_highs.json`. No API key needed. ACIS's `normal` element flag
  exposes NCEI's own mean-based daily normal directly, and a `departure`
  flag returns observed-minus-normal already computed server-side, both
  requested in the same call as the raw `maxt` column -- so, unlike
  [`tri-cities-temp-chart`](../tri-cities-temp-chart/)'s percentile
  climatology (which ACIS has no direct element for), there's nothing to
  compute client-side here.
- `build_calendar.py` -- renders `jja_highs.json` into
  `output/tri_cities_jja_calendar_<year>.png`.
- `requirements.txt` / `setup.sh` -- Python dependencies.

### Usage

```bash
bash setup.sh                      # first time / fresh environment only

# Default: KPSC / Pasco, WA, most recently completed JJA
python3 fetch_jja_highs.py
python3 build_calendar.py

# A specific year or station
python3 fetch_jja_highs.py --year 2025
python3 fetch_jja_highs.py --sid "KPDX 5" --station KPDX --label "Portland, OR"
python3 build_calendar.py
```

### Notes

- **Source**: ACIS (xmACIS), station `KPSC 5` by default (see
  `tri-cities-temp-chart/README.md` for KPSC's alternate station-id
  forms). Both the observed high and the normal/departure come from the
  same `StnData` call, so they're always internally consistent.
- **"Departure from average" is NCEI's mean-based 1991-2020 daily
  normal**, not the P50/median climatology
  [`tri-cities-temp-chart`](../tri-cities-temp-chart/) plots -- that
  project computes its own percentiles client-side specifically because
  ACIS has no percentile-of-distribution element; this one wants exactly
  the mean-based normal ACIS's `normal` flag already provides, which is
  the conventional definition of "departure from normal" (e.g. NWS CF6
  climate reports).
- **Default year**: the current year once September has started (that
  JJA is over), otherwise last year (this year's JJA isn't finished yet).
  Override with `--year`.
- **Color scale**: a diverging colormap from purple (-15°F) through blue
  to white (0°F, i.e. no shading -- a day right at normal gets no color
  at all) through orange, red, to maroon (+15°F), built in
  `build_calendar.py` as `DEPARTURE_CMAP`/`DEPARTURE_STOPS` and clipped
  beyond ±15°F rather than extrapolated further. Edit those constants to
  adjust the anchor colors or the ±15°F range.
- **Layout**: each month is its own small axes drawn as a real Sunday-
  first calendar grid (`calendar.Calendar(firstweekday=6)`), not a
  GitHub-style contribution heatmap -- day number top-left of each cell,
  the high (bold) and signed departure (small) centered below it, white-
  halo text throughout so it stays legible over every cell color. All
  three months share one `fixed_rows` grid height (the most weeks any of
  the three needs) so cell size and the month titles above each grid line
  up consistently even when one month has fewer calendar weeks than the
  others. A missing day (ACIS `M`) shades gray with just an "M" -- no
  departure text.
- Chart styling (fonts, colors, logo placement) mirrors
  `tri-cities-temp-chart/build_chart.py` -- edit `build_calendar.py`
  directly to adjust.

## History grid and trend chart

Companion graphics to the [one-summer calendar](#one-summer-calendar):
instead of one summer's daily highs, longer-run views of Tri-Cities JJA
(June-July-August) high temperature vs. the 1991-2020 average. Two charts
share one `fetch_jja_history.py`/`jja_history.json` pipeline:

- **History grid** (`build_history_grid.py`) -- a year-over-year grid of
  JJA daily-high *departure* from normal: years across as columns,
  June/July/August average departure stacked as rows, a gap, then the
  full-season average departure as a bottom row. Purple-blue-white-orange-
  red-maroon departure spectrum, same fonts/branding as the calendar, on
  the same 16x9 canvas. Meant for a handful of recent years side by side
  (defaults to 2019-present) -- one column per year doesn't scale to
  decades.
- **Trend chart** (`build_trend_chart.py`) -- a line chart of *raw* JJA
  mean high temperature across the station's full usable period of
  record (back to 1894 -- see Notes), against a single 1991-2020 average
  reference line. Meant for the opposite case: the long run, not a
  handful of recent years.

### Files

- `fetch_jja_history.py` -- pulls daily high temperature, the NCEI
  1991-2020 mean daily normal, and the departure, for every JJA day from
  `--start-year` through `--end-year`, from ACIS, in one `StnData` call
  spanning the whole range (the non-summer months that come back too are
  just filtered out client-side). Writes `jja_history.json`: per year, the
  June/July/August/season average departure and the raw season mean high
  (`maxt_mean`); at the top level, the constant 1991-2020 JJA mean high
  itself (`normal_mean_high`, the mean of the 92 unique JJA calendar days'
  ACIS `normal` values -- fixed regardless of which year(s) you query, so
  it comes out the same whether `--start-year`/`--end-year` cover one
  year or thirty). No API key needed.
- `build_history_grid.py` -- renders `jja_history.json` into
  `output/tri_cities_jja_history_<start>-<end>.png`. Defaults to reading
  `jja_history.json`.
- `build_trend_chart.py` -- renders `jja_history.json` into
  `output/tri_cities_jja_trend_<start>-<end>.png`. Defaults to reading
  `jja_history_full.json` (a separate file, since the trend chart wants
  the full period of record while the grid wants only a handful of recent
  years -- see Usage).
- `requirements.txt` / `setup.sh` -- Python dependencies.

### Usage

```bash
bash setup.sh                      # first time / fresh environment only

# History grid: Tri-Cities Area / PSCthr, 2019 through the most recently completed JJA
python3 fetch_jja_history.py
python3 build_history_grid.py

# Trend chart: full usable period of record, back to 1894 (see Notes) --
# a separate --output so it doesn't overwrite the grid's jja_history.json
python3 fetch_jja_history.py --start-year 1894 --output jja_history_full.json
python3 build_trend_chart.py

# A specific range or station (either chart)
python3 fetch_jja_history.py --start-year 2015 --end-year 2025
python3 fetch_jja_history.py --sid "KPDX 5" --station KPDX --label "Portland, OR"
```

### Notes

- **Source**: ACIS (xmACIS), station `PSCthr 9` by default -- ACIS's
  "Tri-Cities Area" *threaded* station, which splices the area's older
  COOP records together with the modern KPSC airport record into one
  long, largely gap-free daily series back to 1894-02-01. This is
  deliberately not KPSC alone (`KPSC 5`, what
  the [one-summer calendar](#one-summer-calendar) and
  `tri-cities-temp-chart` use): KPSC's own raw daily data is essentially
  missing 1946-1997, so its own *usable* period of record only starts in
  1998 -- fine for a percentile climatology or a recent-years grid, not
  for a century-plus view. PSCthr and KPSC return identical
  maxt/normal/departure for the modern period both cover (spot-checked),
  so switching to PSCthr doesn't change the history grid's output at all,
  only what the trend chart can reach further back.
- **Even PSCthr has a few gap years**: 1900-1903 entirely, and partial
  seasons in 1905, 1954-56, and 1978-79 (confirmed by pulling its full
  period of record and counting valid JJA days per year).
  `build_trend_chart.py`'s `MIN_SEASON_DAYS` (80) drops any year short of
  a usable JJA regardless of range requested, and the observed line is
  plotted with real gaps (`NaN` for a dropped year) rather than a
  straight connector across one -- a straight line through a 4-6 year gap
  would read as smoothed/interpolated data it isn't.
- **The grid's color scale is +-10°F, not the calendar's +-15°F.** A
  single day's high can swing far from normal; a month's or a season's
  *average* can't -- at +-15°F nearly every cell would land pale and
  washed out. +-10°F was picked because it comfortably covers KPSC's
  record (2021's +9.4°F June, driven by the late-June Pacific Northwest
  heat dome, is the only month close to it) without either clipping
  routinely or making ordinary months all look alike. Re-check
  `DEPARTURE_VMAX` in `build_history_grid.py` if a much longer or hotter
  range pushes past it.
- **A year's season average is the mean of that year's individual daily
  departures (or, for the trend chart, raw highs) across all of
  June/July/August**, not the mean of its own three monthly averages --
  equivalent unless a year has very different amounts of missing data
  across its three months, which none currently do (`n_days` in
  `jja_history.json` records the actual count).
- **The trend chart's reference line and each year's raw mean can differ
  from that year's season *departure* by a few hundredths of a degree** --
  ACIS's `normal` and `departure` elements are each independently rounded
  to the nearest whole degree before being returned, so `maxt - normal`
  doesn't always exactly equal the `departure` column for a single day.
  Immaterial at any scale this chart displays; `normal_mean_high` is
  computed directly from the `normal` column rather than backed out of
  `departure`; see `fetch_jja_history.py`'s `normal_by_day`.
- Styling (fonts, colors, logo placement, background-aware cell text
  color in the grid) mirrors `build_calendar.py`
  and `tri-cities-temp-chart/build_chart.py` -- edit `build_history_grid.py`
  / `build_trend_chart.py` directly to adjust.
