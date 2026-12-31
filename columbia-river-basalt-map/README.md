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
- **Gray** is land where the model has no basalt. Basalt west of the Cascades
  is outside the model, so it isn't shown.
- **Basemap:** AWS Terrain Tiles hillshade and Natural Earth rivers.
- **Labels** use `../maps/curved_labels.py` and are placed by hand at
  approximate positions, not from mapped boundaries.
