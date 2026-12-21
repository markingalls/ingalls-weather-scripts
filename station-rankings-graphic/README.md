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

## Fetching peak gusts

`fetch_gusts.py` pulls observed gusts from api.weather.gov for a region
preset and writes the card JSON:

```
python fetch_gusts.py                          # columbia-basin, today 00:00 to now
python fetch_gusts.py --date 2026-12-21        # a past day runs 00:00-24:00
python build_graphic.py examples/columbia-basin-gusts-2026-12-21.json
```

- **Presets** (`presets.json`) list counties by NWS county code plus the
  kicker. `columbia-basin` is the NWS Pendleton counties minus Deschutes,
  Jefferson, Wasco, Sherman and Crook, plus Adams, Grant (WA), Whitman,
  Garfield, Asotin and Baker.
- **Peak** is the larger of each station's reported gusts and the METAR
  `PK WND` remark (the peak since the previous hourly report, which can fall
  between the 5-minute obs).
- **MesoWest fill-in (today only).** api.weather.gov drops stretches of
  some mesonet feeds (PacifiCorp, ODOT, NWAC...). For today, every non-airport
  station within 15 mph of the cutoff, or with no gust at all, is also checked
  against its MesoWest station table (`meso_table_mesodyn.cgi`, the "Max
  Since 0:00" gust), and the higher value wins. A past `--date` can't use this
  and runs on api.weather.gov alone. The footer reads `Source: NWS + MesoWest`
  when a listed value came from MesoWest; `--all-csv` has a `via` column.
- **Picking** follows CLAUDE.md: one station per 10 miles; equal speeds go
  to airports, then other government, ski areas (NWAC), utilities, other,
  then amateur (CWOP); still tied, the station closer to KPSC.
- **Names** come from `station_names.csv` (`id,name`; permanent renames),
  otherwise the NWS name in title case. Add a row there when one reads
  badly. `--all-csv FILE` writes every station's peak and why it was or
  wasn't listed. The detail line is county · source · elevation · time.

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
