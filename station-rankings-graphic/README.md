# Station rankings graphic

A 1920 x 1080 Ingalls Weather card that ranks places by one value: the
coldest or warmest temperatures, rain totals, peak wind gusts, snow depth
or snowfall. You give it a small JSON file.

There are two columns (one column for five places or fewer). Each row has
the rank, the place name and a detail line (source and time), then a thick
bar and the value on the right. The bar is shaded with the metric's color
table, from the bar's start value on the left to that place's value, so a
color always means the same amount.

```
./setup.sh                                          # once: matplotlib + Poppins
python build_graphic.py examples/sample-rain.json   # -> output/sample-rain.png
python build_graphic.py my.json -o card.png
```

## Fetching observations

`fetch_obs.py` pulls observations from api.weather.gov (plus MesoWest for
gaps) for a region preset and writes the card JSON for one metric:

```
python fetch_obs.py --metric wind_gust         # peak gusts, today 00:00 to now
python fetch_obs.py --metric low               # coldest temperatures
python fetch_obs.py --metric high              # warmest temperatures
python fetch_obs.py --metric rain              # rain totals since 00:00
python fetch_obs.py --metric snow_depth        # latest snow depth
python fetch_obs.py --metric low --date 2026-12-21   # a past day runs 00:00-24:00; the card shows just the date
python build_graphic.py examples/columbia-basin-lows-2026-12-21.json
```

Output goes to `examples/<preset>-<gusts|lows|highs|rain|snow-depth>-<date>.json`.
Snowfall isn't automated: stations don't report it, so write that card's
JSON by hand.

- **Presets** (`presets.json`) list counties by NWS county code plus the
  kicker. `columbia-basin` is the NWS Pendleton counties minus Deschutes,
  Jefferson, Wasco, Sherman and Crook, plus Adams, Grant (WA), Whitman,
  Garfield, Asotin and Baker. A preset's `west_of_cutoff` drops a county's
  stations west of a longitude: `columbia-basin` keeps Klickitat only east of
  about Biggs Jct/Goldendale (120.83°W). `lake-tahoe` is the NWS Greater
  Lake Tahoe Area (forecast zones CAZ072 and NVZ002) plus the Sierra crest
  above it: zone CAZ133 east of 120.35°W, which has the Palisades Tahoe,
  Ward Mountain and Donner Summit stations. `zones` limits a preset to
  forecast zones, and `zone_west_of_cutoff` trims one by longitude.
  `tahoe-mammoth` adds Mono County (zone CAZ073) to it.
- **Values from api.weather.gov** use every observation in the window plus
  the METAR remarks:

  | Metric | From |
  |---|---|
  | `wind_gust` | largest gust, or the `PK WND` remark (the peak since the previous hourly report, which can fall between the 5-minute obs) |
  | `high` / `low` | highest/lowest temperature, or the 6-hour max/min groups (`1snTTT` / `2snTTT`) for 6-hour periods inside the window |
  | `rain` | sum of the hourly `Pxxxx` groups in the routine hourly METARs (airports) |
  | `snow_depth` | latest `4/sss` group (airports) |

- **Railroad stations are left out of temperatures** (Union Pacific, `UP###`
  / `UR###`). They're notoriously bad.
- **MesoWest is shutting down:** current data ends before 16:00 PST on
  December 31, 2026 (<https://mesowest.utah.edu/notice.html>), and
  Synoptic Data, its suggested successor, isn't being used. After that
  `fetch_obs.py` prints a warning and runs on api.weather.gov alone, which can
  miss peaks (it had 171 mph for Ward Peak on 2026-12-30; MesoWest had 184)
  and has no mesonet rain or snow depth.
- **MesoWest fill-in.** api.weather.gov drops stretches of
  some mesonet feeds (PacifiCorp, ODOT, NWAC...) and carries no mesonet rain
  or snow depth. For today, every non-airport station near the cutoff
  (within 15 mph, 12°F or 0.5") or with no value is also checked against its
  MesoWest station table (`meso_table_mesodyn.cgi`): the "Max/Min Since 0:00"
  gust or temperature, "Precipitation since local midnight", or the latest
  "Snow depth" (snow networks only: SNOTEL, NWAC). The more extreme value
  wins. A past `--date` gets the same check for gusts and temperatures (the
  table's 24-hour max/min ending 00:00 the next day); past rain and snow
  depth run on api.weather.gov alone.
  The footer reads `Source: NWS + MesoWest` when a listed value came from
  MesoWest; `--all-csv` has a `via` column.
- **Neighbor check (temperature, rain).** A value is dropped as a bad sensor
  when it's more than 12°F past the median of stations within 25 miles (50 where
  stations are sparse) and 1,500 ft of elevation, or for rain, more than 3 × the neighbors' median
  + 0.5". It needs at least 3 neighbors. Gusts aren't checked. Drops are
  printed and land in `--all-csv` with the reason.
- **Picking** follows CLAUDE.md: one station per 10 miles (a preset's
  `spacing_mi` or `--spacing` changes it; the Tahoe presets use 2, and
  stations in a preset's `spacing_exempt` are never skipped); equal values go
  to airports, then other government, ski areas (NWAC), utilities, other,
  then amateur (CWOP); still tied, the station closer to KPSC.
- **Names** come from `station_names.csv` (`id,name,elev_ft`; permanent renames,
  plus an elevation when the NWS one is wrong),
  otherwise the NWS name in title case. Add a row there when one reads
  badly. `--all-csv FILE` writes every station's value and why it was or
  wasn't listed. The detail line is county · source · elevation · time
  (no time for rain totals).

## JSON

```json
{
  "metric": "temperature",
  "units": "F",
  "order": "asc",
  "title": "Coldest Lows This Morning",
  "subtitle": "Overnight lows through 09:00 PST · Friday, December 19",
  "footer": "NWS + CoCoRaHS + AgWeatherNet",
  "entries": [
    {"name": "Pendleton", "source": "NWS", "time": "07:15 PST", "value": 12},
    {"name": "Tri-Cities", "detail": "Average of 3 · 07:00 PST", "value": 17}
  ]
}
```

| Key | Default | |
|---|---|---|
| `metric` | `temperature` | `temperature`, `rain`, `wind_gust`, `snow_depth`, `snowfall` |
| `units` | `F` / `in` / `mph` / `in` | temperature `F` or `C`; rain `in` or `mm`; wind `mph`, `km/h` or `kt`; snow `in` or `cm` |
| `order` | `desc` | `desc` puts the highest first (wettest, windiest, warmest); `asc` puts the lowest first (coldest) |
| `title` | (required) | big title |
| `subtitle` | none | line under the title. Use 24-hour times |
| `kicker` | metric name | small green label above the title (`TEMPERATURE`, `RAINFALL`, ...) |
| `footer` | `Ingalls Weather` | bottom left: sources, and `SAMPLE DATA` when the numbers are made up |
| `decimals` | per unit | `°F` 0, `°C` 1, `in` rain 2, snowfall 1, depth 0, wind 0 |
| `scale` | auto | `[start, end]`: the bar's left value and the right end of its track |
| `scale_note` | `Bar: 0" (left) to 1" (right)` | bottom right. `""` hides it |
| `limit` | 10 | how many places to show, at most 10 |

Entries are sorted for you, and ties share a rank. Entries with a `null`
value are left off. Use `detail` for any text on the second line, or
`source` and `time`, which are joined as `NWS · 07:15 PST`.

## Bars and colors

- **Amounts** (rain, gusts, snow): the bar starts at 0 on the left. The track
  ends at a round number just above the top value.
- **Temperature**: the bar starts at the "mild" side and runs toward the
  extreme one. For `asc` (coldest), warm is on the left and cold on the
  right; for `desc` (warmest), it's the other way round. The auto scale
  starts far enough past the least extreme value that the shortest bar
  still shows. Set `scale` when a fixed reference reads better, such as
  `[32, -10]` to start at freezing.
- Light colors (pale rain green, pale snow blue) are darkened in the value
  text so it reads on the white card. The bars keep the table colors.

The color tables are copied from the repo's maps, so a card matches them:

| Metric | Table | From |
|---|---|---|
| temperature | `TEMP_COLOR_TABLE` (K) | `columbia-basin-temps/build_map.py` |
| rain | `RAIN_RGB_COLORS`, stops stretched to 0-3" totals | `wm6-synoptic-maps/build_pnw_mslp_precip_map.py` |
| wind gust | `WIND_COLOR_TABLE` (m/s) | `rrfs-wind-cross-section/build_chart.py` |
| snow depth, snowfall | `DEPTH_COLORS`, smoothed | `i84-snow-depth-map/build_map.py` |

## Examples

- `examples/manitoba-coldest.json`: real observations (Manitoba, December 18,
  2026), in °C, with a fixed 0 to −22 °C scale.
- `examples/sample-rain.json`, `sample-wind-gusts.json`,
  `sample-snow-depth.json`: made-up numbers to show each metric. Their
  footers say `SAMPLE DATA`.
