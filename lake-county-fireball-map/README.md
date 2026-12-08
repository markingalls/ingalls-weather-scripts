# Lake County, OR Fireball Map

A one-off square graphic of the fireball over Lake County, Oregon at
**2:17:36 AM PT on Dec 2, 2026** (10:17:36 UTC). It locates the
fireball from both GOES satellites' Geostationary Lightning Mappers (GLM)
and draws it over the GOES-18 infrared image from the same moment.

## Files

- `build_map.py` -- fetches the data, triangulates the fireball, and
  renders `output/lake_county_fireball.png`. It also writes the
  triangulated track to `output/fireball_triangulation.json` and caches
  the downloaded netCDF files in `output/cache/`.
- `requirements.txt` / `setup.sh` -- Python + system dependencies
  (cartopy needs GDAL, which only installs via apt; Poppins is installed
  by hand).

## Usage

Run from inside this directory (paths to `../maps/` and `../assets/` are
relative to it):

```bash
bash setup.sh          # first time / fresh environment only
python3 build_map.py
```

## Data

All of it comes from NOAA's public AWS Open Data buckets, read
anonymously:

- **GLM-L2-LCFA** from `noaa-goes18` (GOES-West) and `noaa-goes19`
  (GOES-East): the 20-second file starting 10:17:20 UTC. GLM is a
  lightning sensor, but it also records bright bolides. GOES-18 saw
  227 groups from 16.00 to 16.58 s into the file, and GOES-19 saw 86
  groups from 16.25 to 16.55 s. That makes the flash about 0.6 s long,
  starting at 10:17:36.0 UTC.
- **ABI-L2-CMIPC band 13** (10.3 µm clean IR) from GOES-18, for the CONUS
  scan starting 10:16:18 UTC. This is the satellite backdrop.

## Methodology: parallax and triangulation

GLM puts every detection on a "lightning ellipsoid" (WGS84 + 14 km at the
equator, + 6 km at the poles), the height of typical cloud tops. A fireball
is much higher than that, roughly 80 km up, so each satellite places it on
the ground well away from where it really was. The offset points away from
that satellite's sub-point:

- GOES-18 (137.0°W) put it near Prineville, about 44.1–44.3°N, 120.4–120.6°W.
- GOES-19 (75.2°W) put it near Eugene, about 44.1–44.3°N, 122.8–123.1°W.

Both satellites saw the same flash from opposite sides, so the script
triangulates it. For each 50 ms bin with detections from both satellites,
it takes the energy-weighted group centroid from each one, then casts a ray
from each satellite through that point on the lightning ellipsoid. The
fireball's position is the midpoint of the rays' closest approach. In
every bin the two rays pass within 0.2–4.5 km of each other, which is a
consistent fix.

Result: the fireball was over northwest Lake County, between Fort Rock,
Silver Lake, and Christmas Valley, near **43.2°N, 121.0°W**, at an
**altitude of about 89 km falling to 78 km** (55 → 48 mi). It moved
slightly to the southwest while the satellites could see it.

Caveats:
- This is an estimate. It depends on GLM navigation, the lightning
  ellipsoid assumption, and GLM's ~8–14 km pixels. The track is only
  ~10 km long, so the direction of travel is not reliable. Speed isn't
  reported because it can't be resolved at this scale.
- GLM captures only the brightest part of the fireball. Ground observers
  may have seen it for longer and along a longer path.
