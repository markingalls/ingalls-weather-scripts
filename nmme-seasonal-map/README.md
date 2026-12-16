# NMME Seasonal Anomaly Map — Northwest

Two side-by-side panels over Washington, Oregon and Idaho: the North
American Multi-Model Ensemble (NMME) ensemble-mean 3-month temperature
anomaly (°F) and precipitation anomaly (inches, season total).

Default canvas is 970×776 px, a 2× render of a 485×388 px slide
placeholder.

## Usage

```bash
bash setup.sh                                  # first time / fresh environment only
python3 build_map.py                           # latest run, Dec–Feb
python3 build_map.py --run 202612 --season JFM
```

Output: `output/nmme_<season>_<run>_northwest.png`. The run's per-city
values (nearest native 1° grid point) are printed to the console.

## Data

NOAA CPC's realtime NMME ensemble-mean anomalies (1° grid, vs each model's
own hindcast climatology):
`https://ftp.cpc.ncep.noaa.gov/NMME/realtime_anom/ENSMEAN/<YYYYMM>0800/`,
files `NMME.tmp2m.<YYYYMM>.ENSMEAN.anom.nc` (K) and
`NMME.prate.<YYYYMM>.ENSMEAN.anom.nc` (mm/s). Downloads are cached in
`data/`. The subtitle's model count is the number of individual models in
that run's directory (5 for the December 2026 run: CanESM5, CFSv2,
GEM5.2-NEMO, NCAR CCSM4, NCAR CESM1).

## Notes

- Season temperature is the mean of the three target months; precipitation
  is the three months' totals summed (mm/s × seconds in each month).
- Contours come from a bilinear 0.25° resample of the 1° grid, for looks
  only. Coastal cells mix ocean and land, so the wet signal right on the
  coast partly reflects the ocean.
- The ocean is masked in light gray; its large precipitation anomalies
  otherwise pull the eye off land.
