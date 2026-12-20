# Columbia Basin Snow Depth Map

Map of **snow on the ground** across the Columbia Basin. It uses the same
frame as the `columbia-basin-temps` current-temperature map: Snoqualmie
Pass, White Pass and The Dalles on the west, Spokane, Pullman and Lewiston
on the east, and the Blue Mountains and Wallowas on the south. Title
"Columbia Basin Snow Depth"; the subtitle is the valid time in PT (24-hour).

It's built exactly like [`i84-snow-depth-map/`](../i84-snow-depth-map/)
(see that README for the sources and method). SNODAS 1 km depth is
downscaled to the terrain, then adjusted to CoCoRaHS, NWS/COOP and SNOTEL
reports with a distance- and elevation-weighted kernel. On top of that,
**hand-entered observer reports are favored**.

One change from the I-84 method: a report *below* the analysis scales nearby
snow down by its ratio instead of subtracting its full deficit. Bluewood
reading half of SNODAS (16" vs 33") halves nearby snow; with the old
additive correction it subtracted ~17" everywhere at that elevation and
erased the thinner snow on the ridges north of it. Reports above the
analysis still add inches.

## Usage

```bash
bash setup.sh                 # first time / fresh environment only
python build_map.py           # fetch every source live, then render
python build_map.py --cached  # re-render from data/ without re-fetching
python build_map.py --title "Snow on the Ground This Morning"
```

## Observer reports (`MANUAL_REPORTS`)

Each entry is `(name, lon, lat, depth, elev_ft, label)`. `depth` is inches
or `"T"` for a trace. `MANUAL_TIME` is the local time they stand for (it
drives the subtitle). These reports are favored over every other source:

- They skip QC and count `MANUAL_WEIGHT` (4×) as much as a feed report in
  the adjustment.
- Feed reports within `MANUAL_EXCLUSION_KM` (3 km) and 150 m of elevation
  of one are dropped. Upper-mountain sites next to a base report stay.
- With `label` set, the report sets that label's value exactly. Several
  reports on one label are averaged (the Tri-Cities is Kennewick, Pasco and
  West Richland).
- `elev_ft` sets the report's elevation for the elevation weighting where
  the DEM point may be off, as at the Bluewood base and summit.

Update or remove these before each run. They don't expire on their own.

## Labels

These are the temperature map's towns and nudges, with Snoqualmie Pass in
place of Stampede Pass and White Pass added (set from the base depth),
in the repo default style (see `CLAUDE.md`). Label values are:

- An observer report, where one is tied to the label: shown as given, a
  trace as `<0.5"`, and 0" as the name only.
- Otherwise, the nearest native SNODAS cell plus the report adjustment:
  under 0.25" is the name only, under 0.5" is `<0.5"`, under 3" is rounded
  to the nearest 0.5", and above that to whole inches.

The console prints each label's map value, raw SNODAS and HRRR, and
whether it came from an observer report or the analysis.
