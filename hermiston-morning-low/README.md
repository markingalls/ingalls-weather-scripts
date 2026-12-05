# Hermiston Morning Low Graphic

Generates a square (1080×1080) TV-style "This Morning's Low" graphic for
the Hermiston weather station for Ingalls Weather's Instagram: the low as a
big temperature-colored number, how it compares with yesterday morning, a
"coldest morning since …" callout, and a 7-morning bar strip. Same palette,
fonts, and logo/title arrangement as `tri-cities-7day-forecast/`.

## Data source

The station's daily summary Google Sheet, **Hermiston Weather** — one tab
per month (`December 2026`, …), day number in column B and temperature
Low/Mean/High in columns C/D/E, data starting on row 4. The script reads
the sheet exported as `.xlsx` (File → Download → Microsoft Excel), since
that keeps every month tab in one file. Rows without a numeric low (e.g.
`No data`) are skipped.

## Usage

```bash
bash setup.sh                       # first time / fresh environment only

# save the sheet export as hermiston_weather.xlsx in this directory, then:
python3 build_graphic.py            # today's low (Pacific time)
python3 build_graphic.py --date 2026-12-05
python3 build_graphic.py --xlsx ~/Downloads/Hermiston\ Weather.xlsx
```

Output: `hermiston_morning_low.png`.

## Notes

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
