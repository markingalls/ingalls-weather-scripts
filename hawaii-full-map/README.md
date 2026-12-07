# Full Hawaiian Chain Basemap

Styled reference map of the entire Hawaiian chain -- Kure Atoll to the
Big Island -- in the same full-bleed look as
[`../hawaii-map/`](../hawaii-map/), [`../oahu-map/`](../oahu-map/), and
[`../honolulu-map/`](../honolulu-map/): pastel-blue ocean, Poppins labels,
NearsidePerspective projection, legend bottom-left and logo bottom-right,
no title, frame, or margin. No weather data.

Every island in Honolulu County is circled in red: Oʻahu, plus each
Northwestern Hawaiian Island (Papahānaumokuākea) that belongs to the
state, all of which are part of the City and County of Honolulu. Those
outlying islands are a pixel or two across at this scale, so the ring is
also what makes them findable -- a fixed 38 km-radius ring,
drawn in projected metres so every ring is the same true size and wide
enough to enclose the scattered islets of French Frigate Shoals and Pearl
and Hermes Atoll -- and labelled with its English and Hawaiian names.
(Oʻahu's ring is larger, 52 km, to enclose the whole island.) Midway
Atoll is geographically part of the chain but is a U.S. territory, not
part of Honolulu County or the State of Hawaiʻi, so its ring is dashed
grey-blue instead of red and the legend says so.

A dashed great-circle line runs from downtown Honolulu to Kure Atoll,
drawn with cartopy's `ccrs.Geodetic()` transform (the true shortest path
on the globe, not a straight line in lon/lat) and labelled with its WGS84
geodesic distance from `pyproj` (1,371 mi / 2,207 km). The label sits
`GC_LABEL_FRAC` of the way along the arc rather than at its midpoint,
which falls on Gardner Pinnacles' ring.

## Usage

Run from inside this directory (paths to `../maps/` and `../assets/` are
relative to it):

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py   # render output/hawaii_full_map.png
```

## Data

No new data: land comes from `../maps/counties_hawaii.geojson` (Census
1:500k), whose Honolulu County polygon already includes every
Northwestern Hawaiian Island that belongs to the state, Nihoa through
Kure -- except Necker (Mokumanamana), which is too small to survive the
1:500k generalization and is circled at its coordinates instead. Midway
isn't in Census state data at all and is likewise circled by coordinate.

## Notes

- The map bounds are fit in *projected* space to the chain's end points
  (`FIT_POINTS`, padded per side by `PAD`) rather than set as a lon/lat
  box: at this width the perspective projection bows parallels enough
  that a lon/lat box clips Kure off the top and squeezes the Big Island
  into the bottom-right corner.
- Outlying islands, label sides, and main-island labels are all defined
  near the top of `build_map.py` -- edit directly to adjust.
- Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so labels use a
  left single quote (U+2018), the usual typographic stand-in.
