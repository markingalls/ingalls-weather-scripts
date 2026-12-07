# Honolulu Basemap

Styled reference map of urban Honolulu -- Pearl Harbor east to Koko
Crater -- in the same full-bleed look as [`../hawaii-map/`](../hawaii-map/):
pastel-blue ocean, Columbia Basin land/road palette, Poppins labels,
NearsidePerspective projection, legend bottom-left and logo bottom-right,
no title, frame, or margin. No weather data: land with Census urban-area
shading, interstates, state highways, the local street grid, airport
runways, neighborhood and water labels, three summits (Diamond Head,
Koko Crater, Punchbowl), and an HNL airport label.

## Usage

Run from inside this directory (paths to `../maps/` and `../assets/` are
relative to it):

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py   # render output/honolulu_map.png
```

## Data

Oʻahu basemap files in [`../maps/`](../maps/) -- all but the runways
built from US Census TIGER/Line 2023:

- `oahu_land.geojson` -- every 2020 Census block on Oʻahu with land area
  (`tl_2023_15_tabblock20`, `ALAND20 > 0`), dissolved into one land
  polygon. Census delineates separate water blocks along the shore, so
  this gives a full-resolution coastline -- Pearl Harbor's lochs, Ford
  Island, the Ala Wai, Kuapā Pond -- where the 1:500k
  `counties_hawaii.geojson` used by `hawaii-map/` is far too coarse at
  city scale. Simplified to ~3 m.
- `oahu_roads.geojson` -- Honolulu County primary (S1100), secondary
  (S1200), and ramp (S1630) roads from `tl_2023_15003_roads`. Ramps are
  kept in the file but not drawn here.
- `honolulu_local_roads.geojson` -- local streets (S1400) from the same
  file, clipped to the map's area, drawn as a faint street-grid texture.
- `oahu_urban_areas.geojson` -- 2020 Census urban areas on Oʻahu
  (`tl_2023_us_uac20`: Honolulu; Kailua--Kaneohe; Laie--Hauula;
  Pupukea), clipped to the island. Shaded a shade darker than land, and
  clipped again to `oahu_land` at render time so the fill stops at the
  shoreline.
- `oahu_runways.geojson` -- every open, non-water runway on Oʻahu (HNL,
  Kalaeloa, Kāneʻohe Bay MCAS, Wheeler, Dillingham, Ford Island), built
  as true-width rectangles from [OurAirports](https://ourairports.com/data/)'
  runway end coordinates and widths (public domain).

(OpenStreetMap, the source of the Columbia Basin road files, wasn't
reachable from the build environment, so these are Census-only.)

## Notes

- Extent, neighborhood / water labels, summits, and the airport are all
  defined near the top of `build_map.py` -- edit directly to adjust.
- Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so labels use a
  left single quote (U+2018), the usual typographic stand-in.
