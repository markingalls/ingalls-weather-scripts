# Pass snow graphic

Rebuilds the Canva "New Cascade Snow" card (940 x 788, rendered at 2x =
1880 x 1576) from a small JSON file, so new numbers never need Canva.

```
./setup.sh                                  # once: Pillow + Roboto font
python build_graphic.py example.json        # -> output/new-cascade-snow.png
python build_graphic.py my.json -o card.png --scale 1   # 940 x 788
```

## Input JSON

```json
{
  "title": "New Cascade Snow",
  "subtitle": "Cascades – December 17-21",
  "background": "assets/backgrounds/snowy-gorge-road.jpg",
  "rows": [
    {"shields": ["US-2"], "name": "Stevens", "low": 17, "high": 24},
    {"shields": ["I-84", "WA-14"], "name": "Columbia Gorge", "value": "Some Mix"}
  ]
}
```

- `low`/`high` are inches; they're rounded and shown as `17-24"`
  (`5"` when equal, `<1"` for a trace, `0"` for none).
- `value` overrides that with any text (`Some Mix`, `Rain`, `1-3" + ice`).
- `shields` are file names in `assets/shields/` (`US-2` -> `us-2.png`).
  Available: `us-2`, `i-90`, `us-12`, `i-84`, `wa-14`. Add more as
  square PNGs with transparent corners.
- `background` is any photo; it's scaled to fill and center-cropped.
- Up to 6 rows fit above the logo. A long name shrinks to clear its value.

## Filling it from the mountain-snow skill

`passes.json` holds each pass's name, shields and lat/lon. When running
mountain-snow for these passes:

1. Use the `lat`/`lon` from `passes.json` as the locations.
2. For each pass, take the skill's low-high range of **new snowfall** at the
   highway pass elevation (not the upper mountain) and write it as
   `low`/`high` in a row, with `name`/`shields` copied from `passes.json`.
   If you'd rather post the on-ground estimate, use that range and change
   the title (e.g. "Estimated Snow on the Ground").
3. Where the skill finds the site mostly at or below the snow level, use
   `"value": "Some Mix"` or `"Rain"` instead of a number.
4. Subtitle: region and dates of the forecast window.

## Assets

Background photo, shields and layout come from the Canva export
(`Peak_Wind_Gusts.pptx`). The logo is the repo's `assets/ingalls_weather_logo.png`
(higher resolution than the Canva copy). The I-90 and WA-14 shields in the
Canva file are only 100 px, so they're slightly soft at 2x; swap in larger
PNGs with the same names to sharpen them.
