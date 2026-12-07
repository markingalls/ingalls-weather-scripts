# Seattle Distance Map

Companion to [`../hawaii-full-map/`](../hawaii-full-map/)'s
Honolulu-to-Kure line, for a sense of scale: the same distance -- the
WGS84 geodesic from downtown Honolulu to Kure Atoll, **1,371 mi /
2,207 km** -- laid out from Seattle along the great circle toward Denver.
Seattle to Denver is only 1,021 mi, so the line runs ~350 mi past Denver
and ends at **36.52° N, 100.02° W**: the southeast corner of the Oklahoma
Panhandle (Beaver County, checked against the Census county polygons),
about 9 mi northeast of Follett, TX.

Same full-bleed look as the Hawaii maps: pastel-blue ocean, land tone and
state lines from the Columbia Basin palette, legend bottom-left, logo
bottom-right, no title, frame, or margin. No weather data.

## Usage

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py   # render output/seattle_distance_map.png
```

The distance and end point are computed at render time with `pyproj`
(`Geod.inv` for Honolulu->Kure, then `Geod.fwd` from Seattle along its
initial azimuth toward Denver), and the line is drawn with cartopy's
`ccrs.Geodetic()` transform, so it is the true great circle, not a
straight line in lon/lat. Change `SEATTLE` / `DENVER` (or the Honolulu /
Kure pair) at the top of `build_map.py` to try other routes; the
end-point label text is hand-written and would need updating.

## Data

Shared basemap files in [`../maps/`](../maps/): `countries_slim.json`
(US/Canada/Mexico land and borders), `admin1_boundary_lines.json` (state
and province lines), and `states_lakes_slim.json` (lakes only). All are
clipped to the map's neighbourhood and densified (`shapely.segmentize`,
0.1 deg) before drawing -- without that, long near-straight runs like
the 49th-parallel border draw as visible straight chords in the curved
NearsidePerspective view (same fix as `tpw-wm6-ensemble-map/`).
