# Pass snow graphic

Rebuilds the Canva "New Cascade Snow" card (940 x 788, rendered at 2x =
1880 x 1576) from a small JSON file, so new numbers never need Canva.

```
./setup.sh                                  # once: Pillow + Roboto font
python build_graphic.py example.json        # -> output/new-cascade-snow.png
python build_graphic.py my.json -o card.png --scale 1   # 940 x 788
```

## Presets

A preset (`presets/<name>.json`) fixes everything but the numbers: title,
region, background photo, and the passes in order, each with an `id`,
display name, shields and pass-level lat/lon.

| Preset | Title | Passes |
|---|---|---|
| `cascade-passes` | New Cascade Snow | Stevens (US-2), Snoqualmie (I-90), White (US-12), Columbia Gorge (I-84 / WA-14) |
| `blue-mountains` | Blue Mountain Snow | Tollgate (OR-204), Meacham (I-84), Battle Mtn (US-395), Heppner–Spray (OR-207) |
| `oregon-cascades` | Oregon Cascade Snow | Government Camp (US-26), Santiam (US-20), Willamette (OR-58), Lake of the Woods (OR-140) |

```
python build_graphic.py --list-presets
python build_graphic.py --show-preset cascade-passes   # points to feed mountain-snow
```

To add a preset, copy `cascade-passes.json`, change the title, region,
background and `passes`, and fetch any new shields (below). Put each pass
at its highway's high point: the Blue Mountains points were found by
tracing the roads (OpenStreetMap) over Terrarium terrain.

## Forecast JSON

```json
{
  "preset": "cascade-passes",
  "dates": "December 17-21",
  "values": {
    "stevens":    {"low": 17, "high": 24},
    "snoqualmie": {"low": 10, "high": 16},
    "white":      {"low": 18, "high": 25},
    "gorge":      {"value": "Some Mix"}
  }
}
```

- The subtitle is `<region> – <dates>` ("Cascades – December 17-21").
  Give `subtitle`, `title` or `background` to override the preset.
- `low`/`high` are inches; they're rounded and shown as `17-24"`
  (`5"` when equal, `<1"` for a trace, `0"` for none).
- `value` overrides that with any text (`Some Mix`, `Rain`, `1-3" + ice`).
- A pass left out of `values` is left off the card.
- Up to 6 rows fit above the logo. A long name shrinks to clear its value.
- No preset? Give `title`, `subtitle` and a `rows` list instead, each row
  `{"shields": [...], "name": ..., "low"/"high" or "value"}`.

## Shields

`shields` are file names in `assets/shields/` (`US-2` -> `us-2.png`).
Have: `us-2`, `i-90`, `us-12`, `i-84`, `wa-14`, `us-97`, `or-35`,
`or-204`, `or-207`, `us-395`, `us-26`, `us-20`, `or-58`, `or-140`. Grab
others from Wikimedia Commons with `python fetch_shield.py US-395 WA-410`
(it guesses the Commons file name; pass `--file "OR 35.svg"` if a guess
misses).

## Filling it from the mountain-snow skill

1. Run mountain-snow at the preset's points
   (`python build_graphic.py --show-preset cascade-passes`).
2. **Always use snow depth, not snowfall:** the skill's estimated
   *on-ground accumulation* (step 5b), central run's low-high range, as
   `low`/`high`. New snowfall is only for the write-up, never the card.
3. **Always at pass level** (the highway summit), not the upper-mountain
   target, unless asked otherwise.
4. Where the pass is mostly at or below the snow level, use
   `"value": "Some Mix"` or `"Rain"` instead of a number.
5. Put the forecast window in `dates`.

## Assets

Background photo and layout come from the Canva export
(`Peak_Wind_Gusts.pptx`). Shields are 512 px renders from Wikimedia Commons
(the same designs the Canva file used). The logo is the repo's
`assets/ingalls_weather_logo.png`.
