# Hermiston GeoColor Satellite Map

A square (2160 x 2160 px), post-ready GOES-18 GeoColor satellite image of
the Hermiston, OR area from the newest 5-minute CONUS scan. Highways and
city labels match the style of the geologic maps
(`county-geology-map/`): blue freeways, orange US routes, tan state
highways, each with a thin white glow; black city dots with white-haloed
Poppins labels. County lines are faint, and the OR/WA line is dashed.
The two natural gas plants just south of town are red dots: Hermiston
Power Partnership (629 MW) and Hermiston Generating Plant (464 MW). Their
locations come from EIA's Power Plants layer (EIA-860) and are set in
`GAS_PLANTS` in `build_map.py`. They are drawn large, with a white ring
and dark outline, and labeled on their west (upwind) side so the label
never covers their plumes. For a close-up of the plumes, run
`python3 build_map.py --radius-km 25 --out hermiston_geocolor_zoom.png`.

## Files

- `fetch_data.py`: downloads the newest complete GOES-18 ABI L1b CONUS
  scan (`noaa-goes18` on AWS, no key needed). It only gets the GeoColor
  bands: C01, C02 (0.5 km red), C03, C07 and C13. It also fetches Census
  TIGER highways, incorporated places and county lines. Highways are
  classified exactly like the geologic maps (TIGER, refined by the
  repo's OSM extracts in `../maps`). Pass `--time 2026-12-06T19:41` for
  a specific scan (UTC), or `--skip-basemap` to refresh just the
  satellite data.
- `build_map.py`: renders `hermiston_geocolor.png`. Options:
  `--radius-km` sets the half-width of the square (default 60).
  `--pixel-m` sets the output grid spacing (default 200 m).
  `--also-label` labels a city (repeatable). `--out` sets the output path.
- `requirements.txt` / `setup.sh`: Python and system dependencies.

## Usage

```bash
bash setup.sh            # first time / fresh environment only
python3 fetch_data.py
python3 build_map.py
```

## Notes

- **Resolution**: this is the highest resolution GOES-18 offers. Satpy's
  GeoColor/true-color recipe sharpens the 1 km blue and synthetic green
  with the 0.5 km red band (C02) on ABI's native grid, with sun-zenith
  and Rayleigh corrections. Only then is it resampled, once, onto a
  Hermiston-centered Lambert equal-area grid. The CONUS scan is cropped
  to the map first, so a render takes about a minute.
- **Day vs. night**: GeoColor blends day to night between 78° and 88°
  solar zenith. When the sun is above that everywhere on the map,
  GeoColor is exactly its true-color layer, so that layer is what gets
  rendered. Otherwise the full `geo_color` composite is used. Its night
  layers (IR clouds over NASA Black Marble city lights) need static files
  that satpy downloads. As of Dec 2026 the Black Marble URL in satpy is
  broken, so night maps fall back to `true_color_with_night_ir`, and the
  credit line says "(night: IR blend)".
