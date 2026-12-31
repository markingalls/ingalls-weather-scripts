# Snow Chance Table

NWS snow chance every 3 hours for a list of cities: one row per city, one
column per time (24-hour clock). Looks like `tri-cities-day-table/`.
Defaults to Boise, Mountain Home, Twin Falls, Pocatello, Idaho Falls and
Rexburg.

```bash
bash setup.sh    # first time only
python build_table.py --start 2027-01-03T06 --end 2027-01-04T20
```

Writes `output/snow_chance.png`. For other places, repeat
`--city "Name,lat,lon"` and set `--region` and `--tz`.

- **The number** is NWS's probability of precipitation from its gridded
  forecast, rounded to 5%. NWS issues it in 6-hour blocks, so neighboring
  columns often match; it is not a true 3-hour chance.
- **Raindrop + snowflake:** NWS has rain and snow in that period, so the
  number is the chance of either. Rain only shows a dash.
- Each column covers one hour before to two hours after its label, which
  lines up with NWS's blocks (05, 11, 17, 23 Mountain Standard Time).
