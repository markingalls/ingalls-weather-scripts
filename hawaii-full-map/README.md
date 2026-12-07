# Full Hawaiian Chain Basemap

Styled reference map of the entire Hawaiian chain -- Kure Atoll to the
Big Island -- in the same full-bleed look as
[`../hawaii-map/`](../hawaii-map/), [`../oahu-map/`](../oahu-map/), and
[`../honolulu-map/`](../honolulu-map/): pastel-blue ocean, Poppins labels,
NearsidePerspective projection, legend bottom-left and logo bottom-right,
no title, frame, or margin. No weather data.

The Northwestern Hawaiian Islands (Papahānaumokuākea) are a pixel or two
across at this scale, so each one is circled -- a fixed 38 km-radius ring,
drawn in projected metres so every ring is the same true size and wide
enough to enclose the scattered islets of French Frigate Shoals and Pearl
and Hermes Atoll -- and labelled with its English and Hawaiian names.
Midway Atoll is geographically part of the chain but is a U.S. territory,
not part of the State of Hawaiʻi, so its ring is dashed and the legend
says so.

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
