# Basement Depth Map (Nemaha Ridge)

Square map of the depth down to Precambrian basement rock across the central
U.S., showing the Nemaha Ridge, the Humboldt fault zone and the surrounding
basins and uplifts. It is also the reference for the repo's geologic map
labeling (see `CLAUDE.md`); the lettering code is `../maps/curved_labels.py`.

```bash
bash setup.sh         # first time / fresh environment only
python build_map.py   # writes output/nemaha_ridge.png
```

No API keys. The first run downloads the USGS grids (7 MB) into `data/`.

- **Depth:** land surface minus top of basement, from the USGS 3-layer
  national model (Sweetkind and others, 2024,
  <https://doi.org/10.5066/P9LGSI6Q>), 2.5 km grid.
- **Color steps are uneven** so the ridge isn't washed out by the Anadarko
  Basin.
- **Humboldt fault zone:** no public GIS trace was found, so it is traced
  along the steepest basement drop in the USGS grid. It is dashed in southern
  Kansas, where the drop fades and the line follows the general axis in Gay
  (2003, *Shale Shaker*). It stops at Oklahoma, where the faulting splits up.
- **Shallowest point:** the 600 ft is the Kansas Geological Survey's figure
  for Nemaha County (Bulletin 229). The marker's exact spot is approximate:
  the shallowest part of the smoothed grid in that county, which reads about
  775 ft.
- **Region names** are placed by hand at approximate centers, not from mapped
  boundaries.
- **Map area:** the bottom edge stays north of the Ouachitas, where the USGS
  "basement" is folded Paleozoic rock rather than Precambrian. Some shallow
  rock on the Amarillo–Wichita Uplift may be Cambrian.
