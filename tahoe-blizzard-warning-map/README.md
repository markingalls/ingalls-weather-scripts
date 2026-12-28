# Tahoe Blizzard Warning Map

Square map of the NWS **Blizzard Warning for the Greater Lake Tahoe Area**
(zones CAZ072 and NVZ002, NWS Reno) and any other blizzard warnings in the
frame. A window in the map's top right corner quotes the Tahoe warning's
ADDITIONAL DETAILS section word for word, with one sentence highlighted.

```bash
bash setup.sh                 # first time / fresh environment only
python build_map.py           # fetch the active warning, then render
python build_map.py --cached  # re-render the saved warning
python build_map.py --highlight "Stock up on food and water"
```

No API keys. Output lands in `output/`.

- **Warning:** text, times and zone shapes come from api.weather.gov. Other
  active blizzard warnings in California and Nevada get the same shading.
  Their times can differ from the subtitle's, which are for the Tahoe zones
  only. The color is NWS's own for a Blizzard Warning.
- **Saved warning:** `data/alerts.json` and `data/zones.json` are tracked, so
  `--cached` still works after the warning expires. A normal run overwrites
  them.
- **Text style:** weather.gov shows alert text in Menlo / Monaco / Consolas /
  Courier New, `#333` on `#f5f5f5`. The window uses DejaVu Sans Mono, the free
  font Menlo is derived from. The words are
  NWS's, but the lines are re-wrapped to fit the window.
- **Highlight:** must match the warning's text (line wraps don't matter). The
  script stops if it doesn't, so the graphic can't show words NWS didn't write.
- **Basemap:** AWS Terrain Tiles hillshade, Census TIGERweb roads and lakes,
  fetched once into `data/`. If you change the map domain, delete
  `terrain.npz`, `roads.json` and `lakes.json` there.
- Highway shields are shared with `../pass-snow-graphic/assets/shields/`.
