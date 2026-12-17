# Hermiston Station Graphics

Square graphics built from the Hermiston weather station's **Hermiston Weather** Google Sheet (downloaded as `hermiston_weather.xlsx` next to these scripts): a monthly summary of the station's figures, and a TV-style "This Morning's Low" card. Both read the same sheet export.

| Graphic | Scripts |
|---|---|
| [Monthly summary](#monthly-summary) | `build_monthly_summary.py` |
| [Morning low](#morning-low) | `build_morning_low.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## Monthly summary

Generates a square (1600x1600) monthly weather summary graphic for the
Hermiston, OR station, from the **Hermiston Weather** Google Sheet. It shows
the same set of figures as the monthly text posts on Mastodon:

- Temperature, dew point, humidity, wind speed, pressure -- month low (with
  date), monthly mean, month high (with date)
- Peak solar radiation
- Precipitation -- max rate, wettest day, monthly total
- Lightning -- most strikes in a day, total strikes
- Snow -- snowiest day, max depth, total new snow
- Air quality (AQI) -- best, mean, worst

Each tile is filled with the **exact cell color the sheet uses for that
value** (and the sheet's own black/white text color for it), read straight
from the exported workbook -- extremes take the color of the day cell they
came from, means and totals take the color of the sheet's `Summary` row. So
the graphic always matches the sheet's color scales, including the EPA AQI
categories.

Values are shown in the sheet's own units (°F, %, mph, mb, W/m², in),
not converted.

### Files

- `build_monthly_summary.py` -- reads one month's tab from the exported workbook
  and renders `hermiston_summary_<month>_<year>.png`.
- `requirements.txt` / `setup.sh` -- Python deps and the Poppins font.

### Usage

1. In Google Sheets, open **Hermiston Weather** and choose *File ->
   Download -> Microsoft Excel (.xlsx)*. Save it here as
   `hermiston_weather.xlsx` (it's gitignored).
2. Render:

```bash
bash setup.sh                       # first time / fresh environment only
python3 build_monthly_summary.py            # defaults to last month's tab
python3 build_monthly_summary.py --sheet "November 2026"
python3 build_monthly_summary.py --xlsx ~/Downloads/Hermiston\ Weather.xlsx --sheet "October 2026"
```

### Notes

- Ties are labeled with both dates (`Nov 5 & 8`) or, for three or more,
  a day count (`6 days`).
- Trace precip (`T`) is treated as zero when picking the wettest day.
- The sheet's `Summary` row note (`Days w/o data: N, ...`) is added to the
  footer only when any of those counts is nonzero.
- The snow-total and lightning-total `Summary` cells can be formulas
  (`=SUM(...)`) that openpyxl can't evaluate; those are summed from the
  daily cells instead, still colored by the `Summary` cell.

## Morning low

Generates a square (1080×1080) TV-style "This Morning's Low" graphic for
the Hermiston weather station for Ingalls Weather's Instagram: the low as a
big temperature-colored number, how it compares with yesterday morning, a
"coldest morning since …" callout, and a 7-morning bar strip. Same palette,
fonts, and logo/title arrangement as `droplet/tri-cities-7day-forecast/`.

### Data source

The station's daily summary Google Sheet, **Hermiston Weather** — one tab
per month (`December 2026`, …), day number in column B and temperature
Low/Mean/High in columns C/D/E, data starting on row 4. The script reads
the sheet exported as `.xlsx` (File → Download → Microsoft Excel), since
that keeps every month tab in one file. Rows without a numeric low (e.g.
`No data`) are skipped.

### Usage

```bash
bash setup.sh                       # first time / fresh environment only

# save the sheet export as hermiston_weather.xlsx in this directory, then:
python3 build_morning_low.py            # today's low (Pacific time)
python3 build_morning_low.py --date 2026-12-05
python3 build_morning_low.py --xlsx ~/Downloads/Hermiston\ Weather.xlsx
```

Output: `hermiston_morning_low.png`.

### Notes

- **"Morning low"** is the sheet's daily Low column. For the current day
  (the sheet marks it `Current day`) that's the minimum since midnight,
  which on a normal morning is the overnight/sunrise low. Run it after
  sunrise; a later cold front could still lower the day's value.
- All temperatures are shown to one decimal place, as recorded in the
  sheet. The big number and the today bar are colored by band (`TEMP_BANDS`): purple ≤10°, blue ≤32°, teal ≤45°, green ≤60°,
  orange ≤75°, red above.
- **Callout pill**: finds the most recent earlier day with a low at or
  below today's (`coldest_since()`). If there's none since the cold season
  began (seasons run Jul 1-Jun 30, `season_start()`), it reads "Coldest
  morning so far this season (Winter 2026-27)"; otherwise "Coldest morning
  since <date>"; if yesterday was as cold or colder, no pill is drawn.
- "N.N° colder/warmer than yesterday morning" is hidden when the two lows
  are equal.
- The 7-morning strip's bars start from a floor below the coldest value so
  the coldest bar still has visible height — bar heights show relative
  differences, not values from zero.
