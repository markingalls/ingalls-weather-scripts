# Northeast Oregon Snow Depth Map

Square (Instagram) map of **snow on the ground** across northeast Oregon,
framed on the I-84 corridor from Hermiston over the Blue Mountains,
through La Grande, North Powder and Baker City, down the Burnt River to
Huntington and Ontario at the Idaho line. It also takes in the Wallowas,
the Elkhorns and the Strawberries. Title "Northeast Oregon Snow Depth";
the subtitle is just the valid time in PT (24-hour), which is the newest
report used. Hillshaded terrain sits under the depth colors, and the station
reports used are drawn as markers colored by their own measured depth.

## Usage

```bash
bash setup.sh                 # first time / fresh environment only
python build_map.py           # fetch every source live, then render
python build_map.py --cached  # re-render from data/ without re-fetching
python build_map.py --title "Snow Along I-84 This Morning"   # override the title
```

No API keys. `fetch_data.py` can also be run on its own to refresh `data/`.
Output lands in `output/`. The console prints the numbers for a caption:
each report used (and those QC threw out), each label's value beside the
raw SNODAS and HRRR values, and recent NWS Local Storm Reports.

## Sources

| Source | Role |
| --- | --- |
| NOHRSC **SNODAS** 1 km snow depth (NSIDC G02158, 06z daily) | Background field. NOAA's operational snow model, which already assimilates ground and satellite obs. |
| **AWS Terrain Tiles** (Terrarium, zoom 10, ~110 m) | Hillshade, and the DEM SNODAS is downscaled to. |
| **CoCoRaHS** daily reports (`TotalSnowDepth`) | Point reports, today's and yesterday's. |
| **NWS COOP** (IEM daily summaries) and the **NWS NOHRSC** snow-depth obs list | Point reports. The NOHRSC list fills in COOP, CoCoRaHS, SNOTEL and MADIS stations the direct pulls miss. |
| NRCS **SNOTEL** (AWDB hourly `SNWD`) | Point reports for mountain sites. |
| **NWS Local Storm Reports** (WFO Pendleton and Boise, via IEM) | Printed for context only, because they report new snowfall, not depth. |
| NOAA **HRRR** analysis snow depth | Printed beside each label as a cross-check. Not blended into the map. |

## How the depth field is built

1. **SNODAS background.** The newest daily snapshot (06z, 22:00 PST the
   evening before).
2. **Terrain downscaling.** Inside a ~5 km Gaussian window, SNODAS depth is
   regressed on each 1 km cell's mean elevation. That local
   depth-per-meter slope (clipped to 0–0.06 in/m) is then applied to the
   ~160 m display grid's DEM height above or below the cell mean. Ridges
   gain snow and canyon bottoms lose it, at the rate the surrounding 1 km
   field shows. The result is capped at 1.15× the local SNODAS maximum
   (+0.5"), and it stays zero where SNODAS has no snow nearby, so it never
   invents snow.
3. **Report adjustment.** Each report is compared with the downscaled
   field at its spot. A report is **rejected** when it differs by more than
   10" and by more than 60% of the larger value. That catches failed SNOTEL
   depth sensors, such as the 148" and 143" readings at Moss Springs and
   Schneider Meadows against ~20–25" around them. The remaining residuals
   are spread with a kernel weighted by distance (8 km) and by elevation
   difference (250 m). A valley CoCoRaHS report therefore corrects the
   valley floor but not the ridge above it. Reports taken before the
   SNODAS snapshot count half.

## Labels

Repo default (see `CLAUDE.md`): no dots, Poppins name on a 50% black box,
value above it. Places: the I-84 towns (Hermiston, Pendleton, Meacham, La
Grande, North Powder, Baker City, Durkee, Huntington, Ontario) plus towns
off the corridor so the map isn't bare between them: Heppner, Pilot Rock, Ukiah,
Tollgate, Elgin, Wallowa, Enterprise, Imnaha, Anthony Lakes, Sumpter,
Halfway, Long Creek, John Day, Unity, Ironside, Seneca, Cambridge and
Weiser. Left off: Deadman Pass, Stanfield, Union, Haines, Joseph, Prairie
City, Richland and Farewell Bend, which crowd a neighbor. Nudges: North Powder 6 pt up; Anthony
Lakes 18 pt, Pilot Rock 16 pt, Sumpter 14 pt and Weiser 8 pt down.
Values come from the **nearest native SNODAS cell** plus the
report adjustment at that cell, not from the downscaled display raster.
When the value rounds to 0" the label shows the name only.

## Hand-entered reports

`MANUAL_REPORTS` in `build_map.py` holds reports that aren't in any feed.
For example, Anthony Lakes is set to 27", the resort's posted base depth.
Each one is blended into the field like any other report (it goes through
the same QC), and it sets its own place's label exactly. Update or remove
these entries before each run; they don't expire on their own.

## Notes

- Every download retries up to 4 times on connection errors. If a point-report
  source is still down after that, the run warns and goes on without it.
  SNODAS and terrain are required.

- The map frame spans the canvas from the title's left edge (3%) to a
  matching 3% margin on the right; the domain is sized to fill that box.

- Times are 24-hour throughout. The subtitle gives the newest report time
  used, in PT; the footer gives the SNODAS snapshot time.
- Report coverage is thin along the interstate itself. Most reports are
  SNOTEL sites up high, plus CoCoRaHS around La Grande and Wallowa. Between
  reports the map is SNODAS plus terrain.
- Domain, labels, bins, downscaling and QC constants are near the top of
  `build_map.py`.
