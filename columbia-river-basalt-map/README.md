# Columbia River Basalt Depth Map

Square map of the Columbia Basin showing the depth from the ground surface to
the bottom of the Columbia River Basalt.

```bash
bash setup.sh         # first time / fresh environment only
python build_map.py   # writes output/columbia_river_basalt.png
```

No API keys. The first run downloads about 100 MB into `data/`.

- **Depth:** sediment on top plus the three basalt layers (Saddle Mountains,
  Wanapum, Grande Ronde, with their interbeds) from the USGS Columbia Plateau
  geologic model (Burns and others, 2011,
  [SIR 2010-5246](https://pubs.usgs.gov/sir/2010/5246/)), 500 ft grid.
- **Modeled, not measured, in the middle:** few wells reach the bottom of the
  basalt there; the report calls the Grande Ronde's thickness "largely unknown"
  away from the edges. The deepest-point marker is the model's maximum.
- **Hatched** is Columbia River Basalt beyond the USGS model (west to Portland,
  south to SE Oregon). No thickness grid was found for it, so it is flat-colored.
  `basalt_extent.geojson` combines the generalized extent traced from Morriss
  and others (2020, *Geosphere*, fig. 1, after Camp and others, 2017;
  <https://doi.org/10.1130/GES02173.1>) with outcrops from
  [Macrostrat](https://macrostrat.org). About 96% of those outcrops fall inside
  the traced extent. The Wallowa core was cut out by hand (no basalt mapped
  there), and the hatching is extended up to 14 km to meet the model's edge.
- **Gray** has no Columbia River Basalt mapped. Other, younger basalts (e.g. in
  the Cascades) aren't shown.
- **Basemap:** AWS Terrain Tiles hillshade, USGS National Hydrography Dataset
  rivers (1:100,000) and Census Bureau state lines (1:500,000). Where a border
  follows the Columbia or Snake it is moved onto the river's centerline, so it
  is for looks there, not the exact legal line.
- **Labels** use `../maps/curved_labels.py` and are placed by hand at
  approximate positions, not from mapped boundaries.
