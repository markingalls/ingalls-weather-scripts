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
  Have: `us-2`, `i-90`, `us-12`, `i-84`, `wa-14`, `us-97`, `or-35`. Grab
  others from Wikimedia Commons with `python fetch_shield.py US-395 WA-410`
  (it guesses the Commons file name; pass `--file "OR 35.svg"` if a guess
  misses).
- `background` is any photo; it's scaled to fill and center-cropped.
- Up to 6 rows fit above the logo. A long name shrinks to clear its value.

## Filling it from the mountain-snow skill

`passes.json` holds each pass's name, shields and lat/lon. When running
mountain-snow for this card:

1. Use the `lat`/`lon` from `passes.json` as the locations.
2. **Always use snow depth, not snowfall:** the skill's estimated
   *on-ground accumulation* (step 5b), central run's low-high range, as
   `low`/`high`. New snowfall is only for the write-up, never the card.
3. **Always at pass level** (the highway summit), not the upper-mountain
   target, unless asked otherwise.
4. Where the pass is mostly at or below the snow level, use
   `"value": "Some Mix"` or `"Rain"` instead of a number.
5. Subtitle: region and dates of the forecast window.

## Assets

Background photo and layout come from the Canva export
(`Peak_Wind_Gusts.pptx`). Shields are 512 px renders from Wikimedia Commons
(the same designs the Canva file used). The logo is the repo's
`assets/ingalls_weather_logo.png`.
