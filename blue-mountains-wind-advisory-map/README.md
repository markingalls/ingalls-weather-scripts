# Blue Mountains Wind Advisory Map

Square map of the NWS **Wind Advisory for the foothills of the Blue
Mountains** (zones WAZ029, ORZ507 and ORZ508, NWS Pendleton) and any other
wind advisories in the frame. A window in the map's top left corner quotes the
WHAT and WHEN sections, with the wind speeds and gusts highlighted. Same
design as [`../tahoe-blizzard-warning-map/`](../tahoe-blizzard-warning-map/).

```bash
bash setup.sh                    # first time / fresh environment only
python build_map.py              # fetch the active advisories, then render
python build_map.py --cached     # re-render the saved advisories
python build_map.py --nws-times  # keep NWS's 12-hour times in the quote
```

No API keys. Output lands in `output/`.

- **Text:** NWS can issue the foothill zones separately with different winds,
  so the window has one WHAT per advisory. WHEN is shown once if they all
  match. The words are NWS's, re-wrapped to fit; only clock times are
  changed, to 24-hour form (the footer says so).
- **Other advisories** in the frame (e.g. Grande Ronde Valley) get the same
  shading, but their winds and times can differ from the window's.
- **Color:** NWS's own for a Wind Advisory.
- **Saved advisories:** `data/alerts.json` and `data/zones.json` are tracked,
  so `--cached` still works after they expire. A normal run overwrites them.
- **Basemap:** AWS Terrain Tiles hillshade, Census TIGERweb roads and water,
  fetched once into `data/`. If you change the map domain, delete
  `terrain.npz`, `roads.json` and `lakes.json` there.
- Highway shields are shared with `../pass-snow-graphic/assets/shields/`.
