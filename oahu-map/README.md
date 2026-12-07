# Oʻahu Basemap

Styled reference map of the whole island of Oʻahu, in the same
full-bleed look as [`../hawaii-map/`](../hawaii-map/) and
[`../honolulu-map/`](../honolulu-map/): pastel-blue ocean, Columbia Basin
land/road palette, Poppins labels, NearsidePerspective projection,
legend bottom-left and logo bottom-right, no title, frame, or margin. No
weather data: land with Census urban-area shading, interstates, state
highways, runways, 15 towns, the Waiʻanae and Koʻolau ranges, and
Māmala / Kāneʻohe bays.

## Usage

Run from inside this directory (paths to `../maps/` and `../assets/` are
relative to it):

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py   # render output/oahu_map.png
```

## Data

Reuses the Oʻahu files `honolulu-map/` already draws from (see its
README for how each was built) -- no new data:

- `oahu_land.geojson` -- dissolved 2020 Census land blocks (full-resolution
  shoreline).
- `oahu_urban_areas.geojson` -- 2020 Census urban areas, clipped to land
  at render time.
- `oahu_roads.geojson` -- Census primary (S1100) and secondary (S1200)
  roads. The local street grid `honolulu-map/` draws is left off here:
  at island scale it just greys out the towns.
- `oahu_runways.geojson` -- OurAirports runways as true-width rectangles.

## Notes

- Extent, towns, range labels, and bay labels are all defined near the
  top of `build_map.py` -- edit directly to adjust.
- Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so labels use a
  left single quote (U+2018), the usual typographic stand-in.
