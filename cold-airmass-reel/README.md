# Cold Airmass Reel

A 1080x1920 (9:16) MP4 for Facebook/Instagram Reels that **follows an
arctic airmass** across the North Pacific to the Pacific Northwest and
Northern Rockies, from WindBorne's WeatherMesh-6 (WM-6). 700 mb
temperatures below −15 °C are shaded on darkened satellite imagery, and
the camera rides the air itself instead of sitting on a fixed map,
widening out while the air crosses the ocean. Also
writes a PNG of the arrival frame for the reel's cover.

Same reel conventions as
[`../low-tracking-radar-loop/`](../low-tracking-radar-loop/): full-bleed,
all text between the top 14% and bottom 35% of the frame (Facebook's
reel UI covers the rest), the round logo badge, a camera on a smoothed
track, and 24-hour Pacific time.

First made for "Siberian Air Coming for the PNW" (WM-6 run
2026-12-18 15Z): air over interior northeastern Siberia on Dec 12–13
(700 mb ≈ −30 °C) crossed the Bering Sea and the Gulf of Alaska and
reached WA/OR/ID and western Montana on Dec 21–23 (≈ −17 to −23 °C).

## Files

- `build_reel.py`: loads the fields, runs the back-trajectories, builds
  the camera track, fetches the basemap, and renders/encodes the reel.
- `wm6_fetch.py`: WM-6 700 mb temperature and wind, for a whole run
  (`fetch_run`) and for WM-6's own analyses of the days before it
  (`fetch_history`). Cached under `output/cache/`, as are the Esri tiles,
  so re-renders don't re-fetch anything.
- `requirements.txt` / `setup.sh`: Python dependencies (all pip;
  imageio-ffmpeg ships its own ffmpeg) plus the Poppins fonts.

## Usage

```bash
bash setup.sh                       # first time / fresh environment only
export WB_API_KEY=...
python3 build_reel.py --start 2026-12-13T00            # the Siberian-air reel
python3 build_reel.py --start 2026-12-13T00 --still 2026-12-19T12   # one PNG, to check layout
```

Everything has a default, so `python3 build_reel.py` alone works:

- `--init`: WM-6 run (default: latest complete one).
- `--start` (UTC): first frame. Default is 5 days before the run's
  forecast zero. Anything before the run comes from WM-6 analyses, and
  the time stamp is tagged **ANALYSIS** or **FORECAST** to say which.
  Pick it from the trajectory log (below): the time the air was where
  you want the story to begin.
- `--arrive` (UTC): when the air reaches the target box, where the
  trajectories are released. Default is the forecast time, in the first
  `--search-days` (7), when the most of the box is below −15 °C.
- `--after-hours` (12): keep playing past arrival with the camera parked,
  so the cold settles over the Rockies before the final hold.
- `--box lat0,lat1,lon0,lon1`: target box (default 42–50 N, 123–108 W:
  WA, OR, ID, western MT).
- `--title` (`Siberian Air|Coming for the PNW`): `|` breaks the line.
- `--loops` (2): play the whole loop, holds included, this many times
  in the MP4. The copies are joined without re-encoding.
- `--view-km` (1700) and `--ocean-view-km` (2400): frame width at the
  start and arrival, and mid-trip over the ocean (see Rendering). Set
  them equal for a fixed zoom.
- `--product mean|det` (mean), `--fps` (30),
  `--frames-per-step` (6 frames per 3-hour step), `--hold-start` (1 s),
  `--hold` (2.5 s), `--max-frames` (debug: a sparse preview).

Check the console log. It prints the trajectories' median position and
700 mb temperature every 12 h. If the air didn't come from where the
title says, the log will show it.

Output: `output/cold_airmass_700mb_<arrival>z.mp4` and `..._cover.png`.

## Methodology

### Data

- WM-6 global (0.25°), ensemble mean by default: `temperature_700`,
  `wind_u_700`, `wind_v_700`. Fetched like
  [`../wm6-synoptic-maps/`](../wm6-synoptic-maps/): the gridded API hands
  back a presigned URL to each step's full zarr zip, and `remotezip`
  range-reads just these arrays (~1 MB each), cropped to 80°E–100°W,
  25–85°N, a box that runs across the antimeridian.
- **History:** steps before the run are requested by valid time
  (`time=`), which the API serves from the newest run with that forecast
  zero. 00/06/12/18Z are hour-0 analyses; the steps between are 3-hour
  forecasts from them.
- On the first case the ensemble mean and deterministic run matched
  closely through day 4. The mean is the default, as on the other WM-6
  maps here.

### Following the air

- **Back-trajectories:** a parcel every 0.5° in the target box that's
  below −15 °C at the arrival time, run backward on the 700 mb wind
  (RK2, 30-minute steps, winds bilinear in space and linear in time) to
  the first frame. They're isobaric: they ignore the sinking and rising
  real air does, so read them as the airmass's path, not an exact parcel
  history.
- **Camera:** the parcels' median position at each step, taken on the
  sphere (component-wise median of unit vectors, so it's fine across the
  antimeridian), then gaussian-smoothed with a 36 h sigma and splined in
  time. Parcels circle inside lows along the way. On the first case the
  median made a 2-day V over the Bering Sea, and with 12 h smoothing the
  camera swung south and back with it. At 36 h it's one arc at a
  near-even pace.
- **Trail:** a thin line behind the camera shows the path so far,
  brightening toward the present.

### Rendering

- **Zoom:** the frame is 1,700 km wide at the start and at arrival, and
  widens to 2,400 km while the air crosses the Bering Sea and the Gulf of
  Alaska, so the lows it swirls through and the −15 °C edge's surges
  stay in view. It eases out over 5–30% of the start-to-arrival trip,
  holds, and eases back over 70–92% (cosine ramps), so the arrival and
  cover frame keep the tighter framing. Labels keep their size.
- **Projection:** a north-up orthographic view centered on the camera,
  re-centered every frame, so the globe turns under the camera. Web
  mercator (the radar reel's) would stretch the ~3,000 km-tall frame by
  3x top to bottom at 60–75 °N.
- **Shading:** Ingalls Weather's standard temperature color table (the
  fixed Kelvin curve from `../columbia-basin-temps/`), only below −15 °C.
  It fades in over the first 1.5 °C. Opacity grows with coldness, from
  50% at the edge to 88% at −32 °C, so terrain shows through the
  marginal air. A thin ice-blue outline marks the −15 °C edge, which over
  dark ocean was nearly invisible from the shading alone.
- **Between 3-hourly steps** the temperature is carried by the 700 mb
  wind: step k is sampled upstream by a·Δt and step k+1 downstream by
  (1−a)·Δt, then blended. Plain linear blending cross-fades a moving
  front into two ghost edges mid-step.
- Fields are computed at 1/3 the frame resolution and upsampled. WM-6's
  grid is ~18 output pixels, so nothing is lost.
- **Basemap:** Esri World Imagery, every tile any frame touches,
  mosaicked once at the coarsest zoom whose pixels are at most 0.8 of an
  output pixel at the path's median latitude, then darkened to 72%.
  Coastlines (`world_countries_50m.json`) and state/province lines
  (`na_admin1_lines_50m.json`) from [`../maps/`](../maps/) are drawn on
  top.
- **Labels:** places use the house name-only style (CLAUDE.md), at 0.75x
  its 12.5 pt (9.4 pt) so the Seattle/Vancouver/Portland/Tri-Cities
  cluster fits at this zoom. There's no value to show here, and 700 mb
  temperatures next to town names would read as surface temperatures.
  Tri-Cities is nudged up and Portland down so their boxes don't touch.
  Regions (SIBERIA, BERING SEA, GULF OF ALASKA, PACIFIC OCEAN) are
  spaced caps with no box. There are no state or province names. Labels
  fade where they'd overlap the header, as in the radar reel.
- Encoded H.264 / yuv420p / faststart at CRF 21, 30 fps, then repeated
  `--loops` times with ffmpeg's concat demuxer (stream copy).
