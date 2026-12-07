# Hawaii Basemap

Styled reference map of the main Hawaiian Islands (Niʻihau to the Big
Island) in the Columbia Basin maps' style -- same land palette, roads,
Poppins labels, NearsidePerspective projection -- with the pastel-blue
ocean from `tpw-wm6-ensemble-map/`. Full-bleed: no title, frame, or
margin, only the legend (bottom-left) and logo (bottom-right) on top of
the map; the figure is sized to the projection's own aspect ratio so the
map fills it edge to edge. No weather data: just land, county lines,
major roads, six towns, island names, and four summit markers (Mauna
Kea, Mauna Loa, Haleakalā, Waiʻaleʻale). Useful on its own or as the starting point for
any future Hawaii weather map.

## Usage

Run from inside this directory (paths to `../maps/` and `../assets/` are
relative to it):

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py   # render output/hawaii_map.png
```

## Data

Two Hawaii-only basemap files live in [`../maps/`](../maps/):

- `counties_hawaii.geojson` -- the five Hawaii counties from the US
  Census 2023 cartographic boundary file (1:500k, `cb_2023_us_county_500k`),
  coordinates rounded to 1e-5 deg. Doubles as the land/coastline layer:
  the Natural Earth outlines in `countries_slim.json` have only ~540
  vertices for the whole island chain and look blocky at this zoom.
- `hawaii_roads.geojson` -- Census TIGER/Line 2023 primary and secondary
  roads for Hawaii (`tl_2023_15_prisecroads`), lightly simplified.
  `mtfcc` S1100 (interstates H-1/H-2/H-3 and other primary roads) draws
  in the pastel blue used for motorways elsewhere; S1200 (state highways)
  in the pastel orange used for trunk roads.

## Notes

- Extent, cities, island-label positions, and summits are all defined
  near the top of `build_map.py` -- edit directly to adjust. Labels take
  a `side` of `right`, `left`, `above`, or `below`.
- Poppins has no glyph for the Hawaiian ʻokina (U+02BB), so labels use a
  left single quote (U+2018), the usual typographic stand-in.
- The Northwestern Hawaiian Islands are part of the Honolulu County
  polygon but fall outside the map extent and are clipped off.
