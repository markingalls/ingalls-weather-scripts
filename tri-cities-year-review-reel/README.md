# Tri-Cities Year-in-Review Reels

Vertical (1080x1920) MP4s in the style of
[`tri-cities-equal-temp-reel`](../tri-cities-equal-temp-reel/): a hand runs
clockwise around a year clock and uncovers one full center-to-rim slice per
day, colored by that day's value. Each piece is its own file, to be reviewed
separately and stitched together later.

| # | Piece | Slice color |
|---|---|---|
| 1 | `high` | Daily high (Ingalls temperature color table) |
| 2 | `low` | Daily low (same table) |
| 3 | `mean` | Daily mean minus the 1991–2020 normal; light gray is near normal |
| 4 | `records` | Red hot, blue cold, green precip; the hand pauses on each |
| 5 | `precip` | Daily precipitation; light gray is dry (or a trace) |
| 6 | `sun` | Hours of sunshine |

## Usage

```bash
bash setup.sh                     # first time only
python3 fetch_year.py             # ACIS: temperatures, precip, normals, records
python3 fetch_sunshine.py         # GOES-18 sunshine, 15-25 min for a full year
python3 build_reel.py             # all six -> output/*.mp4, plus a PNG of each final frame
python3 build_reel.py mean sun    # just these
python3 build_reel.py --still     # final frames only
```

`--year` works on all three scripts. `--sweep-seconds` (15), `--hold-seconds`
(4) and `--lead-seconds` (0.6) set the pace.

## Notes

- **Style is imported**, not copied: fonts, layout and the temperature colors
  come from `tri-cities-equal-temp-reel/build_reel.py`.
- **Records use the Tri-Cities Area thread** (`PSCthr 9`, back to 1894), the
  record NWS Pendleton's Pasco climate report uses. The airport alone has
  steady data only since 1998 and would give about 45 "records" for 2026.
  Record warm lows count as hot, record cool highs as cold. Ties count.
- **Departure colors** stop at ±15°F, so bigger departures share the end color.
- **2026-10-14 precip** is missing in ACIS. The airport's hourly reports show a
  trace, so it's filled as zero (`PRECIP_FILL` in `fetch_year.py`).
- **Sunshine is an estimate.** No station here records it. `fetch_sunshine.py`
  takes GOES-18 solar radiation over the airport every 20 minutes and counts a
  scan as sunny by the Météo-France (Olivieri) method from the WMO instruments
  guide. Time with the sun under 3° up isn't counted, so even a cloudless day
  falls short of full daylight. GOES-19 fills scans GOES-18 missed. Both
  were down 11:00–18:00 on 2026-06-29, so those hours come from the AgriMet
  ground sensor in Hermiston (`GAP_SUNNY`). Checked against that sensor: daily hours
  correlate at 0.94, but the satellite gives roughly 10-20% more sun in summer
  and more than that in winter. That sensor also drifts, so which is closer is
  unsettled; treat totals as good to the nearest few hundred hours.
