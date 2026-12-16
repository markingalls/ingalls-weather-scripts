# Tropical Pacific SST Anomaly Map

Seven-day mean sea surface temperature anomaly across the tropical
Pacific (120°E–80°W, 34°S–34°N) against the 1991–2020 daily normal, with
the Niño-3.4 box outlined and labeled (house label style: name on a 50%
black box, value above) with its own 7-day mean anomaly.

Default canvas is 1234×750 px, a 2× render of a 617×375 px slide
placeholder. The latitude range runs to ±34° rather than ±20° so the map
fills that box.

## Usage

```bash
bash setup.sh                           # first time / fresh environment only
python3 build_map.py                    # week ending on the latest OISST day
python3 build_map.py --end 2026-12-12   # week ending on a given day
```

Output: `output/tropical_pacific_sst_anom_<end date>.png`.

## Data

NOAA OISST v2.1 daily (0.25°) via NOAA PSL's THREDDS NetCDF Subset
Service: `sst.day.mean.<year>.nc` for the week and
`sst.day.mean.ltm.1991-2020.nc` for the same days of the normal. Only the
map's box is downloaded (a few MB). The newest ~2 weeks are preliminary.

## Notes

- The color scale runs to ±5 °C in 0.5 °C steps, white within ±0.5 °C. A
  very strong El Niño runs past +4 °C off South America, so ±4 °C saturated.
- Land is `maps/world_countries_50m.json`.
