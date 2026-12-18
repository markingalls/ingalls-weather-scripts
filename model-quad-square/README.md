# Model quad → square graphic

Turns a SatelliteWx four-model "quad" screenshot (2×2 maps, about 2.1:1) into a
square 2160×2160 posting graphic in the house style.

1. Save the SatelliteWx quad PNG into `input/`.
2. Copy `input/example_20261220_15z.json` and fill in `image` (relative to the
   JSON), `title`, `valid` (UTC) and the four `panels` in quad order
   (top-left, top-right, bottom-left, bottom-right) with each model's `init`
   (UTC) and `t850: true` if that panel also has 850 hPa temperature contours.
3. `bash setup.sh` (first time), then
   `python build_graphic.py input/<your>.json`.
4. Output: `output/model_quad_valid_YYYYMMDD_HHMMPT.png`.

The script finds the four maps on its own (dark divider and header bars),
cuts off SatelliteWx's header bars and colorbars, and captions each map with
the model, init and lead. The subtitle gives the valid time in Pacific time
(24-hour). Because the colorbars are cut, the footer redraws a precip-type
key, says which panels have 850 hPa contours, and credits SatelliteWx (plus
ECMWF CC BY 4.0 and ECCC when those models are in the quad). The in-map
notices (ECMWF, ECCC and the satellitewx.com badge) stay where they are.

Each map is trimmed east-west only (north-south is never cut) to keep the
focus on Washington and Oregon: a strip of ocean on the west, the Idaho
panhandle on the east, and the ECMWF/ECCC notices along the bottom intact.
The default is `CROP_X` in `build_graphic.py`; set `"crop_x": [left, right]`
(fractions of the full panel width) in a run's JSON to widen it, e.g. when a
low far offshore matters. The left trim cuts into the satellitewx.com badge
on the bottom-left map, so the badge is lifted out and pasted back into the
trimmed map's corner. The title shrinks if needed to clear the logo. A full-size SatelliteWx PNG is sharper than a downscaled copy (the
script warns when the source is under 2000 px wide).
