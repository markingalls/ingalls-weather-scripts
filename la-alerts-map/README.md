# Greater Los Angeles NWS Alerts Map (one-off)

Square (2160x2160) social-media variant of `columbia-basin-alerts-map` from the
DigitalOcean branch. County lines + cities + land and coastal/offshore marine
alerts; no roads. Legend sits in its own band below the map so it doesn't hide
offshore zones.

```bash
python3 fetch_alerts.py   # AREA = "CA,PZ"
python3 build_map.py      # -> greater_la_alerts.png
```

County lines come from `../maps/counties_socal.geojson` (Census
cb_2023_us_county_500k, SoCal counties). Needs Poppins fonts in
`/usr/share/fonts/truetype/google-fonts/`.
