# ENSO and Seasonal Outlook Graphics

Slide-sized graphics for the El Niño winter outlook deck: the daily Niño-3.4 sea surface temperature against every year since 1982, a 7-day tropical Pacific SST anomaly map with the Niño-3.4 box labeled, and NMME seasonal temperature and precipitation anomalies over the Northwest. Each renders at 2x its slide placeholder size by default.

| Graphic | Scripts |
|---|---|
| [Daily Niño-3.4 chart](#daily-nio-34-chart) | `build_nino34_chart.py`, `fetch_nino34.py` |
| [Tropical Pacific SST anomaly map](#tropical-pacific-sst-anomaly-map) | `build_sst_map.py` |
| [NMME seasonal anomaly map](#nmme-seasonal-anomaly-map) | `build_nmme_map.py` |

One `bash setup.sh` and `requirements.txt` cover every script here.

## Daily Niño-3.4 chart

Daily Niño-3.4 (5°S–5°N, 170°W–120°W) sea surface temperature for the
current year as a bold red line, every year since 1982 as thin gray
lines, and the 1991–2020 daily normal dashed. The latest day is labeled
with its value and departure from normal; the two strongest earlier years
(by peak daily SST, e.g. 2015 and 1982) get a darker line and a small
label.

Default canvas is 2304×748 px, a 2× render of a 1152×374 px slide
placeholder (`--width-px`/`--height-px` to change).

### Usage

```bash
bash setup.sh                         # first time / fresh environment only
python3 fetch_nino34.py               # ~1–2 min first run; later runs refetch only the current year
python3 build_nino34_chart.py
python3 build_nino34_chart.py --end 2026-12-12   # stop the current year at a given day
```

Output: `output/nino34_daily_chart.png`.

### Data

NOAA OISST v2.1 daily, 0.25°, from NOAA PSL's copy
(`sst.day.mean.<year>.nc`, `sst.day.mean.ltm.1991-2020.nc`), subset to the
Niño-3.4 box server-side through PSL's THREDDS NetCDF Subset Service. The
box mean is cos(latitude)-weighted over every grid cell whose center lies
in the box. The last ~2 weeks of the current year are preliminary.

- `nino34_daily.csv`, `nino34_normal.csv` — written by `fetch_nino34.py`
- `cache/` — one CSV per past year, so a rerun only refetches the current year

### Notes

- Feb 29 is dropped so every year shares one 365-day axis.
- Values match NOAA's daily Niño-3.4 from OISST to within a few hundredths
  of a degree; CPC's official weekly/monthly ERSST-based indices (ONI)
  differ somewhat.

## Tropical Pacific SST anomaly map

Seven-day mean sea surface temperature anomaly across the tropical
Pacific (120°E–80°W, 34°S–34°N) against the 1991–2020 daily normal, with
the Niño-3.4 box outlined and labeled (house label style: name on a 50%
black box, value above) with its own 7-day mean anomaly.

Default canvas is 1234×750 px, a 2× render of a 617×375 px slide
placeholder. The latitude range runs to ±34° rather than ±20° so the map
fills that box.

### Usage

```bash
bash setup.sh                           # first time / fresh environment only
python3 build_sst_map.py                    # week ending on the latest OISST day
python3 build_sst_map.py --end 2026-12-12   # week ending on a given day
```

Output: `output/tropical_pacific_sst_anom_<end date>.png`.

### Data

NOAA OISST v2.1 daily (0.25°) via NOAA PSL's THREDDS NetCDF Subset
Service: `sst.day.mean.<year>.nc` for the week and
`sst.day.mean.ltm.1991-2020.nc` for the same days of the normal. Only the
map's box is downloaded (a few MB). The newest ~2 weeks are preliminary.

### Notes

- The color scale runs to ±5 °C in 0.5 °C steps, white within ±0.5 °C. A
  very strong El Niño runs past +4 °C off South America, so ±4 °C saturated.
- Land is `maps/world_countries_50m.json`.

## NMME seasonal anomaly map

Two side-by-side panels over Washington, Oregon and Idaho: the North
American Multi-Model Ensemble (NMME) ensemble-mean 3-month temperature
anomaly (°F) and precipitation anomaly (inches, season total).

Default canvas is 970×776 px, a 2× render of a 485×388 px slide
placeholder.

### Usage

```bash
bash setup.sh                                  # first time / fresh environment only
python3 build_nmme_map.py                           # latest run, Dec–Feb
python3 build_nmme_map.py --run 202612 --season JFM
```

Output: `output/nmme_<season>_<run>_northwest.png`. The run's per-city
values (nearest native 1° grid point) are printed to the console.

### Data

NOAA CPC's realtime NMME ensemble-mean anomalies (1° grid, vs each model's
own hindcast climatology):
`https://ftp.cpc.ncep.noaa.gov/NMME/realtime_anom/ENSMEAN/<YYYYMM>0800/`,
files `NMME.tmp2m.<YYYYMM>.ENSMEAN.anom.nc` (K) and
`NMME.prate.<YYYYMM>.ENSMEAN.anom.nc` (mm/s). Downloads are cached in
`data/`. The subtitle's model count is the number of individual models in
that run's directory (5 for the December 2026 run: CanESM5, CFSv2,
GEM5.2-NEMO, NCAR CCSM4, NCAR CESM1).

### Notes

- Season temperature is the mean of the three target months; precipitation
  is the three months' totals summed (mm/s × seconds in each month).
- Contours come from a bilinear 0.25° resample of the 1° grid, for looks
  only. Coastal cells mix ocean and land, so the wet signal right on the
  coast partly reflects the ocean.
- The ocean is masked in light gray; its large precipitation anomalies
  otherwise pull the eye off land.
