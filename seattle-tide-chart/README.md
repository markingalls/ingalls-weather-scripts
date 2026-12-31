# Seattle Tide Chart

One local day at a NOAA tide gauge: observed water level against the
forecast (astronomical) tide, with every high and low labeled in feet above
MLLW and 24-hour local time. Same canvas, fonts and colors as
[`tri-cities-temp-chart`](../tri-cities-temp-chart/).

```bash
bash setup.sh                              # fresh environment only
python fetch_tide.py --date 2026-12-28     # writes tide.json
python build_chart.py                      # output/seattle_tide_2026-12-28.png
```

`--station <id>` charts another CO-OPS gauge (add `--tz` outside Pacific
time). Flood lines appear only for stations listed in `NWS_GAUGE` in
`fetch_tide.py`.

## Notes

- **Forecast** is NOAA's tide prediction: sun and moon only, no storm surge.
  The gap between the lines is the weather's contribution.
- **Observations** are preliminary 6-minute data until NOAA verifies them.
- **Flood stages** come from the NWS gauge page (EBSW1), converted from feet
  above MHHW to MLLW.
- **When the CO-OPS data API is down** (it sometimes returns 504s),
  `fetch_tide.py` gets observations from CO-OPS ERDDAP and computes the
  prediction from the station's harmonic constituents. For 2026-12-28 that
  was within 0.03 ft of the official prediction all day;
  `python tide_harmonics.py` checks it against NOAA's published extremes.
