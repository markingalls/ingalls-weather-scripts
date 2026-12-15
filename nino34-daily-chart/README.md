# Daily Niño-3.4 SST Chart

Daily Niño-3.4 (5°S–5°N, 170°W–120°W) sea surface temperature for the
current year as a bold red line, every year since 1982 as thin gray
lines, and the 1991–2020 daily normal dashed. The latest day is labeled
with its value and departure from normal; the two strongest earlier years
(by peak daily SST, e.g. 2015 and 1982) get a darker line and a small
label.

Default canvas is 2304×748 px, a 2× render of a 1152×374 px slide
placeholder (`--width-px`/`--height-px` to change).

## Usage

```bash
bash setup.sh                         # first time / fresh environment only
python3 fetch_nino34.py               # ~1–2 min first run; later runs refetch only the current year
python3 build_chart.py
python3 build_chart.py --end 2026-12-12   # stop the current year at a given day
```

Output: `output/nino34_daily_chart.png`.

## Data

NOAA OISST v2.1 daily, 0.25°, from NOAA PSL's copy
(`sst.day.mean.<year>.nc`, `sst.day.mean.ltm.1991-2020.nc`), subset to the
Niño-3.4 box server-side through PSL's THREDDS NetCDF Subset Service. The
box mean is cos(latitude)-weighted over every grid cell whose center lies
in the box. The last ~2 weeks of the current year are preliminary.

- `nino34_daily.csv`, `nino34_normal.csv` — written by `fetch_nino34.py`
- `cache/` — one CSV per past year, so a rerun only refetches the current year

## Notes

- Feb 29 is dropped so every year shares one 365-day axis.
- Values match NOAA's daily Niño-3.4 from OISST to within a few hundredths
  of a degree; CPC's official weekly/monthly ERSST-based indices (ONI)
  differ somewhat.
