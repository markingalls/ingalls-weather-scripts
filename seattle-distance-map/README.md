# Seattle Distance Map

Companion to [`../hawaii-full-map/`](../hawaii-full-map/)'s
Honolulu-to-Kure line, for a sense of scale: the same distance -- the
WGS84 geodesic from downtown Honolulu to Kure Atoll, **1,371 mi /
2,207 km** -- laid out from Seattle along the great circle toward Omaha.
Seattle to Omaha is itself 1,370 mi, so the line ends just ~1.5 mi past
downtown Omaha (across the Missouri in Council Bluffs, IA) -- under a
pixel at this scale, so Omaha's marker doubles as the line's end.

(An earlier version pointed the line toward Denver instead; Seattle to
Denver is only 1,021 mi, so it overshot into the Oklahoma Panhandle.
Omaha makes the cleaner comparison.)

Same full-bleed look as the Hawaii maps: pastel-blue ocean, land tone and
state lines from the Columbia Basin palette, logo bottom-right, no
title, frame, or margin -- and, unlike the others, no legend. No weather
data.

## Usage

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py   # render output/seattle_distance_map.png
```

The distance and end point are computed at render time with `pyproj`
(`Geod.inv` for Honolulu->Kure, then `Geod.fwd` from Seattle along its
initial azimuth toward Omaha), and the line is drawn with cartopy's
`ccrs.Geodetic()` transform, so it is the true great circle, not a
straight line in lon/lat. The script prints the Seattle-Omaha distance
and the computed end point. Change `SEATTLE` / `OMAHA` (or the Honolulu /
Kure pair) at the top of `build_map.py` to try other routes.

## Data

Shared basemap files in [`../maps/`](../maps/): `countries_slim.json`
(US/Canada/Mexico land and borders), `admin1_boundary_lines.json` (state
and province lines), and `states_lakes_slim.json` (lakes only). All are
clipped to the map's neighbourhood and densified (`shapely.segmentize`,
0.1 deg) before drawing -- without that, long near-straight runs like
the 49th-parallel border draw as visible straight chords in the curved
NearsidePerspective view (same fix as `tpw-wm6-ensemble-map/`).
