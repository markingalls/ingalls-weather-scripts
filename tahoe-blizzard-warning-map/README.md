# Tahoe Blizzard Warning Map

Portrait (4:5 Instagram) map of the NWS **Blizzard Warning for the Greater
Lake Tahoe Area** (zones CAZ072 and NVZ002, NWS Reno). Under it, a window
quotes the warning's ADDITIONAL DETAILS section word for word, with one
sentence highlighted.

```bash
bash setup.sh                 # first time / fresh environment only
python build_map.py           # fetch the active warning, then render
python build_map.py --cached  # re-render the saved warning
python build_map.py --highlight "Stock up on food and water"
```

No API keys. Output lands in `output/`.

- **Warning:** text, times and zone shapes come from api.weather.gov. Other
  active blizzard warnings in California and Nevada are drawn paler as
  "Neighboring areas"; their times can differ from the subtitle's, which are
  for the Tahoe zones only. The color is NWS's own for a Blizzard Warning.
- **Saved warning:** `data/alerts.json` and `data/zones.json` are tracked, so
  `--cached` still works after the warning expires. A normal run overwrites
  them.
- **Text style:** weather.gov shows alert text in Menlo / Monaco / Consolas /
  Courier New, `#333` on `#f5f5f5`. The window uses DejaVu Sans Mono, the free
  font Menlo is derived from. NWS's line breaks are kept.
- **Highlight:** must match the warning's text (line wraps don't matter). The
  script stops if it doesn't, so the graphic can't show words NWS didn't write.
- **Basemap:** AWS Terrain Tiles hillshade, Census TIGERweb roads and lakes,
  fetched once into `data/`. If you change the map domain, delete
  `terrain.npz`, `roads.json` and `lakes.json` there.
- Highway shields are shared with `../pass-snow-graphic/assets/shields/`.
