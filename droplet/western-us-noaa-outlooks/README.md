# Western U.S. NOAA Outlook Maps

Renders NOAA outlook products over the same Western U.S. frame (Great Basin
/ Desert Southwest / Interior West domain), styled to match Ingalls
Weather's regional-scale map house style. One script, one `--product` flag
per outlook.

## Products

| `--product`   | Outlook                                    | Source |
|---------------|---------------------------------------------|--------|
| `heat_d8_14`  | Extreme Heat, Day 8–14 (default)             | CPC |
| `temp_6_10`   | Temperature Outlook, 6–10 Day                | CPC |
| `precip_6_10` | Precipitation Outlook, 6–10 Day              | CPC |
| `temp_8_14`   | Temperature Outlook, 8–14 Day                | CPC |
| `precip_8_14` | Precipitation Outlook, 8–14 Day              | CPC |
| `temp_wk34`   | Temperature Outlook, Week 3–4                | CPC |
| `precip_wk34` | Precipitation Outlook, Week 3–4              | CPC |
| `spc_fire`    | Fire Weather Outlook, Day 1 (categorical)     | SPC |
| `spc_fire_day2` | Fire Weather Outlook, Day 2 (categorical)   | SPC |
| `spc_fire_day3` | Fire Weather Outlook, Day 3 (probabilistic Dry T + Wind/RH) | SPC |
| `spc_fire_day4` | Fire Weather Outlook, Day 4 (probabilistic Dry T + Wind/RH) | SPC |
| `spc_fire_day5` | Fire Weather Outlook, Day 5 (probabilistic Dry T + Wind/RH) | SPC |
| `spc_fire_day6` | Fire Weather Outlook, Day 6 (probabilistic Dry T + Wind/RH) | SPC |
| `spc_fire_day7` | Fire Weather Outlook, Day 7 (probabilistic Dry T + Wind/RH) | SPC |
| `spc_fire_day8` | Fire Weather Outlook, Day 8 (probabilistic Dry T + Wind/RH) | SPC |
| `spc_severe`  | Severe Weather (Categorical) Outlook, Day 1  | SPC |
| `spc_convective_day2` | Severe Weather (Categorical) Outlook, Day 2 | SPC |
| `spc_convective_day3` | Severe Weather (Categorical) Outlook, Day 3 | SPC |
| `spc_severe_day4` | Severe Weather Outlook, Day 4 (probabilistic 15%/30%) | SPC |
| `spc_severe_day5` | Severe Weather Outlook, Day 5 (probabilistic 15%/30%) | SPC |
| `spc_severe_day6` | Severe Weather Outlook, Day 6 (probabilistic 15%/30%) | SPC |
| `spc_severe_day7` | Severe Weather Outlook, Day 7 (probabilistic 15%/30%) | SPC |
| `spc_severe_day8` | Severe Weather Outlook, Day 8 (probabilistic 15%/30%) | SPC |
| `spc_wind_day1` | Wind Probability Outlook, Day 1            | SPC |
| `spc_wind_day2` | Wind Probability Outlook, Day 2            | SPC |
| `spc_hail_day1` | Hail Probability Outlook, Day 1            | SPC |
| `spc_hail_day2` | Hail Probability Outlook, Day 2            | SPC |
| `wpc_precip`  | Excessive Rainfall Outlook, Day 1            | WPC |
| `drought_monitor` | U.S. Drought Monitor (D0–D4)             | NDMC |
| `temp_seasonal` | Temperature Outlook, next 3-month season (e.g. Dec–Feb) | CPC |
| `precip_seasonal` | Precipitation Outlook, next 3-month season | CPC |

## Usage

```bash
bash setup.sh                        # first time / fresh environment only
python build_map.py                  # heat_d8_14 (default)
python build_map.py --product temp_8_14
python build_map.py --product spc_severe
```

Each product's current KML/KMZ is fetched live over HTTPS — no manual
download step. Output PNG lands in `output/` (filename varies by product,
e.g. `western_us_temp_8_14.png`).

### Slide-sized regional crops

`--region wa_n_idaho` renders a compact Washington + North Idaho crop at
1116×598 px (2× a 558×299 slide placeholder) instead of the Western U.S.
map: a two-line title, the map on the left, and the legend and logo in a
column on the right. Crops live in `SLIDE_REGIONS` in `build_map.py`.

```bash
python build_map.py --product temp_seasonal --region wa_n_idaho
python build_map.py --product precip_seasonal --region wa_n_idaho
```

The seasonal products read `seastemp_latest.zip` / `seasprcp_latest.zip`
from `ftp.cpc.ncep.noaa.gov/GIS/us_tempprcpfcst/`. Each zip holds one KML
per lead; `lead1_*.kml` is the next season (Dec–Feb from the mid-November
issuance, Jan–Mar after the mid-December one).

To render from a file you already have instead of fetching (useful for
testing, or if a source is temporarily down), pass `--file path/to/thing.kml`
(or `.kmz`) — drop such files in `data/` by convention.

## Files

- `build_map.py` — the product registry (`PRODUCTS` dict), KML parsers, and
  map renderer. To add another NOAA outlook, add an entry to `PRODUCTS`
  pointing at a fetch URL, a parser (`parse_kml_named` or
  `parse_kml_extended_data` — see the module docstring for which fits a
  new source), and a style function.
- `requirements.txt` / `setup.sh` — Python + system dependencies (cartopy
  needs GDAL, which only installs via apt, not pip).
- `basemap_cache/` — not committed, gitignored, and needs no manual setup
  — caches the land/state-line/lake/country-line layer as a single raster
  PNG so a normal run doesn't re-load and re-render it from vector data
  every time (this is the same static layer no matter which `--product`
  you render). Self-invalidating; see
  `../columbia-basin-lightning-map/README.md`'s "Basemap raster caching"
  Notes entry for the full write-up — same mechanism here (opaque raster
  drawn first, below every outlook/hazard layer), just a single fixed
  extent instead of one cache entry per region.

Shared basemap data lives at the repo root, two levels up, in [`../../maps/`](../../maps/):

- `land_slim.json`, `countries_slim.json`, `states_lakes_slim.json` —
  coastline / country / state-province+lake boundaries (US, Canada,
  Mexico), clipped to North America and shared across map projects.

The Ingalls Weather logo (placed bottom-right on the map) lives in
[`../../assets/ingalls_weather_logo.png`](../../assets/ingalls_weather_logo.png).

## Notes

- Every product auto-extracts its own valid date/period for the subtitle
  and only legends whichever categories actually fall inside the Western
  US frame that day (nationwide products like the CPC temp/precip and SPC/WPC
  outlooks routinely have shading well outside this map's extent).
- CPC's temperature/precipitation outlooks are a continuous probability
  (33–90% confidence) rather than a handful of fixed categories, so their
  fill color is sampled from a colormap by probability (blue/orange-red for
  temperature, brown/green for precipitation) rather than a hand-picked
  swatch per tier.
- SPC's categorical outlooks (Day 1-3) and Fire Weather outlooks use small,
  fixed category sets (e.g. Marginal / Slight / Moderate / High), styled
  with a hand-picked swatch per category in `build_map.py`. The Wind/Hail
  probability outlooks are a percentage scale (plus a "CIG1" significant-risk
  tier) instead, so those read the fill/stroke colors NOAA already embeds
  in the KML rather than a hand-picked map -- see `spc_prob_style()`.
- SPC only publishes separate Wind and Hail probability outlooks for Day 1
  and Day 2 -- Day 3 only has a combined all-hazard "Probabilistic" outlook,
  not split by hazard type, so there's no `spc_wind_day3`/`spc_hail_day3`.
- Day 3-8 Fire Weather (`spc_fire_day3`..`spc_fire_day8`) is a different
  product from Day 1/2's categorical outlook, not just a further-out day of
  it: probabilistic (10/40% Dry Thunderstorm risk, 40/70% Wind/Low-RH risk)
  rather than the fixed Elevated/Critical/Extreme tiers, issued once daily
  for all six days at once, and fetched straight from NOAA's own ArcGIS
  MapServer rather than IEM (which doesn't carry it) -- see
  `fetch_spc_firewx_prob()`'s comment in `build_map.py`. Uses NOAA's own
  embedded stroke color per tier, like the Wind/Hail probability outlooks
  above, but shaded solid rather than SPC's own hatched-outline rendering,
  matching every other product's style in this file.
- Day 4-8 Severe Weather (`spc_severe_day4`..`spc_severe_day8`) is likewise
  a separate product from the Day 1-3 tornado/wind/hail/categorical family,
  not a further-out day of it: a single combined-severe probability scale
  (15%/30% only, "equivalent to" but not identical in hex to Day 1-3's own
  Slight/Enhanced swatches -- see `SPC_DAY4_8_STYLE` in `build_map.py`),
  issued once daily for all five days at once, fetched from NOAA's ArcGIS
  MapServer (a different service than the fire outlook above) since IEM
  doesn't carry it either. A quiet day has no usable valid/expire field at
  all (unlike the fire outlook's placeholder), so its date subtitle is
  computed directly from the product's fixed daily schedule instead of a
  fetched field -- see `date_from_day4_8_schedule()`.
- WPC's excessive rainfall outlook uses a small, fixed category set too,
  styled with a hand-picked swatch per category in `build_map.py`.
- The map domain, city labels, etc. are all defined near the top of
  `build_map.py` — edit directly to adjust.
