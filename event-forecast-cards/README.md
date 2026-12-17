# Event Forecast Cards

Themed spins on `../droplet/tri-cities-7day-forecast/` for one event or holiday: a few time-of-day cards instead of seven day cards, same canvas, fonts, logo placement and weather-icon font. Each event has its own fetch and build script and its own forecast file. Halloween (trick-or-treat night), Thanksgiving Day, and the Tri-Cities Crunchwrap Crawl race are built so far; the next event can start from whichever is closest.

| Graphic | Scripts |
|---|---|
| [Halloween trick-or-treat](#halloween-trick-or-treat) | `build_halloween.py`, `fetch_halloween.py` |
| [Thanksgiving](#thanksgiving) | `build_thanksgiving.py`, `fetch_thanksgiving.py` |
| [Crunchwrap Crawl](#crunchwrap-crawl) | `build_crunchwrap_crawl.py`, `fetch_crunchwrap_crawl.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## Halloween trick-or-treat

A Halloween-themed spin on [`droplet/tri-cities-7day-forecast/`](../droplet/tri-cities-7day-forecast/):
instead of seven day cards, three time-of-day cards (default **16:00, 18:00,
and 20:00** local) for trick-or-treat night, on a dark night-sky background
with a full moon, bats, and jack-o'-lanterns. Same canvas size, fonts,
logo placement, icon font, and card layout conventions as the 7-day.

Preset locations (each one's airport ASOS, so NWS/ECMWF/MetaMesh all
describe the same spot):

| `--location` | Point | MetaMesh station |
|---|---|---|
| `tri-cities` | KPSC, Pasco, WA | `kpsc` |
| `yakima` | KYKM, Yakima, WA | `kykm` |
| `hermiston` | KHRI, Hermiston, OR | `khri` |

### Usage

```bash
bash setup.sh                 # first time / fresh environment only
export WB_API_KEY=...         # optional -- see "Temperature" below

for loc in tri-cities yakima hermiston; do
  python3 fetch_halloween.py --location $loc
  python3 build_halloween.py --location $loc
done
# -> tri_cities_trick_or_treat_forecast.png, yakima_..., hermiston_...

# Other dates/times
python3 build_halloween.py --location yakima --date 2026-10-31 --hours 17 19 21
```

`--date` defaults to **tomorrow** in the location's own timezone (meant to
be run the evening before Halloween); the forecast feeds only reach a few
days out, so render within ~3 days of the target date.

### What each card shows

- **Time** and a **light label** — `DAYLIGHT` before sunset, `DUSK` within
  35 minutes after (civil twilight this far north in late October),
  `AFTER DARK` past that. The dusk/dark cards get a pumpkin-orange outline.
  Sunset itself (in the subtitle) is computed from NOAA's solar equations
  in `sunset_local()` — accurate to about a minute, no extra dependency.
- **Condition icon + text** from the NWS hourly forecast at that hour. NWS's
  own day/night flag picks the glyph: after dark, sun glyphs swap to their
  moon twin (the icon font places each night glyph at the day glyph's
  codepoint + 1). Overcast uses a plain cloud with no sun or moon, unlike
  the 7-day's `CLOUDYday`, which reads wrong next to "Cloudy" at night.
- **Temperature** — MetaMesh `temperature_2m` at that exact hour when
  `WB_API_KEY` is set and MetaMesh covers the station; otherwise NWS's
  own hourly temperature. The attribution line reads `NWS/ECMWF/MetaMesh` only
  when all three cards came from MetaMesh.
- **Feels like** — from the same source as the temperature: MetaMesh's
  `apparent_temperature` alongside a MetaMesh temp, otherwise NWS gridpoints
  `apparentTemperature`. Mixing the two put "feels like" above the actual
  temperature on a cool evening.
- **Chance of precip** — the share of the 50 ECMWF IFS ensemble members
  (Open-Meteo) with more than 0.25 mm (~0.01") in the 2 hours centered on
  the card's time, rain vs. snow by the median member's snowfall. It is
  hidden below 20%, and at 70% or higher it replaces the condition icon
  with plain rain/snow. These are the same thresholds the 7-day uses, applied
  to a window that fits a walk around the neighborhood.
- **Wind** — NWS hourly speed/direction (rounded to 5 mph, "Calm" at 0),
  plus gusts from the gridpoints feed when over 20 mph.
- **Costume tips** — up to two lines from `costume_tips()`: a what-to-wear
  line keyed to feels-like temperature (or rain/snow gear at ≥50% precip),
  then "umbrella just in case" for a lower precip chance, a hat warning for
  gusts ≥25 mph, or a glow-stick/flashlight reminder once it's dark.

## Thanksgiving

An autumn-themed spin on [`droplet/tri-cities-7day-forecast/`](../droplet/tri-cities-7day-forecast/),
built from the [Crunchwrap Crawl](#crunchwrap-crawl) cards:
four cards across Thanksgiving Day in the Tri-Cities.

| Card | Default |
|---|---|
| **TURKEY TROT** | 07:00 |
| **TRAVEL + PREP** | 11:00 |
| **DINNER TIME** | 15:00 |
| **PIE + LEFTOVERS** | 19:00 |

The theme uses a deep roasted-brown background, cream cards, and burnt-orange,
gold and cranberry accents. Decorations are a cartoon turkey, maple leaves,
pumpkin pies, and a row of fallen leaves along the bottom. All of it is drawn
in matplotlib from plain shapes.

### Usage

```bash
bash setup.sh                 # first time / fresh environment only
export WB_API_KEY=...         # optional -- MetaMesh temps; NWS hourly otherwise

python3 fetch_thanksgiving.py
python3 build_thanksgiving.py      # -> thanksgiving_forecast.png

# Other hours/labels
python3 fetch_thanksgiving.py --hours 8 12 16 20
python3 build_thanksgiving.py --hours 8 12 16 20 --labels "Trot" "Kickoff" "Dinner" "Pie"
```

`--date` defaults to this year's Thanksgiving (the fourth Thursday of
November), or next year's once it has passed. `--labels` takes one label per
`--hours` entry. `fetch_thanksgiving.py` takes `--lat`/`--lon`/`--label`/`--station`
like the 7-day's fetch scripts, defaulting to KPSC.

### Data

The sources and per-card logic are the same as the Crunchwrap Crawl
and Halloween cards:

- NWS hourly conditions, with night icons after dark.
- MetaMesh temperature and feels-like, falling back to NWS without a key.
- Chance of precip from the 50-member ECMWF ensemble, over the 2 hours
  centered on each card.
- NWS sustained wind and direction.
- **Gusts from NOAA RRFS** (3km CONUS, `GUST:surface`) at each card's hour.
  `fetch_thanksgiving.py` picks the newest 00/06/12/18Z cycle, which runs to
  84h, that NOMADS has already published far enough out. It then
  byte-range downloads just the gust record (about 1.2 MB) from each hour's
  GRIB2 file and takes the grid point nearest KPSC. It falls back to NWS's
  gridded gusts if RRFS can't be reached, and adds RRFS to the attribution
  line when it's used. Pass the same `--date`/`--hours` to
  `fetch_thanksgiving.py` as to `build_thanksgiving.py`.
- Sunrise and sunset from NOAA's solar equations, which drive the
  `BEFORE DAWN`/`DAWN`/`DAYLIGHT`/`DUSK`/`AFTER DARK` label.

**Holiday tips** (`holiday_tips()`) replace the costume and runner tips.

The first line is what to wear, keyed to feels-like. When the precip chance
is 50% or higher, it's rain or snow gear instead.

The second line is one nudge, in this priority order:

1. Fog on the roads, or freezing fog at 32° and below. Fog is common in the
   Tri-Cities' late-November inversions.
2. Umbrella or road caution when the precip chance is lower.
3. A turkey-fryer warning when wind or gusts reach 15 mph or more.
4. Headlights at dawn, at dusk, or in the dark.

**Layout:** the rain/snow chance is centered as one icon-plus-label unit, and
it's left blank when there's no chance. Wind is always on the row beneath
it, so it lines up across all four cards.

## Crunchwrap Crawl

A taco-shop-themed spin on [`droplet/tri-cities-7day-forecast/`](../droplet/tri-cities-7day-forecast/),
built from the [Halloween](#halloween-trick-or-treat) cards:
three cards for the Tri-Cities Crunchwrap Crawl, one per key moment of the
race:

| Card | Default | Why |
|---|---|---|
| **START** | 08:00 | gun time |
| **LAST YEAR WINNER - 4:59:24** | start + 4:59:24 (12:59) | where last year's winner would cross the line |
| **CUTOFF - 12:00:00** | start + 12:00:00 (20:00) | the time limit, where the last finishers are |

The card shows the actual clock time (12:59), but the weather on it comes
from the nearest top of the hour (13:00), since every feed here is hourly.

Deep purple background, white cards, magenta/cheese accents, a grilled
hexagonal crunchwrap with hot-sauce packets, tacos, and a checkered
finish-line strip. All of it is drawn in matplotlib from plain shapes and
food colors. It deliberately uses **no restaurant logos or slogans**, which
are trademarked and would make this read as an official or sponsored
graphic.

### Usage

```bash
bash setup.sh                 # first time / fresh environment only
export WB_API_KEY=...         # optional -- MetaMesh temps; NWS hourly otherwise

python3 fetch_crunchwrap_crawl.py
python3 build_crunchwrap_crawl.py      # -> crunchwrap_crawl_forecast.png

# Different date/start/record/limit
python3 build_crunchwrap_crawl.py --date 2027-11-06 --start 07:30 --winner 4:52:10 --limit 12:00:00
```

`--date` defaults to the coming Saturday (today, if run on a Saturday).
`fetch_crunchwrap_crawl.py` takes `--lat`/`--lon`/`--label`/`--station` like the
7-day's fetch scripts, defaulting to KPSC.

### Data

Same sources and per-frame logic as the Halloween cards
(see [above](#halloween-trick-or-treat) for detail): NWS hourly conditions with night icons after
dark, MetaMesh temperature and feels-like (NWS fallback without a key),
chance of precip from the 50-member ECMWF ensemble over the 2 hours centered
on each card, and NWS wind/gusts. Differences:

- **Sunrise and sunset** are both shown (a race spans the whole day), and
  the light label covers `BEFORE DAWN`/`DAWN` as well as
  `DAYLIGHT`/`DUSK`/`AFTER DARK`.
- **Runner tips** (`runner_tips()`) replace the costume tips. They're keyed
  to feels-like but run about 15–20° lighter than what you'd tell a
  spectator, since runners warm up fast. Below that is a second nudge: pack a
  light shell for a lower rain chance, gusts of 25 mph or more, a headlamp
  and reflective gear in the dark, or a throwaway layer at a cold start.
- `fetch_crunchwrap_crawl.py` retries Open-Meteo on HTTP 429. The free tier
  rate-limits per egress IP, and shared cloud IPs trip it intermittently.
