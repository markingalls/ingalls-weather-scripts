# Ingalls Weather Scripts — standing preferences

- **Always use 24-hour time** (e.g. `07:45`, `19:00`) everywhere: map and
  chart titles/subtitles, labels, axis ticks, captions, console output and
  replies. Never use am/pm unless the request explicitly asks for it.
  Older scripts in this repo may still print 12-hour times; switch them to
  24-hour when touching them.

## Droplet (deployed) projects live in `droplet/`

Anything that runs on the DigitalOcean droplet (cron jobs, live servers,
anything with a `deploy/` folder) goes in `droplet/<project>/`, never at the
repo root. The droplet's checkout is `/opt/ingalls-weather-scripts`, so its
paths are `/opt/ingalls-weather-scripts/droplet/<project>/...`.

- Shared data is two levels up: `../../maps/`, `../../assets/`.
- Build paths from the script's own location (`__file__`), not the working
  directory: cron starts in root's home folder, so cwd-relative paths like
  `"../../assets/..."` silently miss.
- Follow the existing deployed projects: `deploy/` with `crontab.example`
  and a `flock` lock on `state/run.lock` (see README "Deployment
  conventions"), and add the project under "Live site graphics (deployed)"
  in the top-level README.
- If an existing root-level project gets deployed, move it into `droplet/`
  and update the droplet's crontab/nginx/systemd paths when it ships.

## Geologic map labeling

Geologic maps (bedrock, basement, faults, basins, uplifts) don't use the
weather-map label style below. Use `maps/curved_labels.py` (`curved_text`,
`callout`); the reference map is `basement-depth-map/build_map.py`. This is for
regional structure maps: `county-geology-map/` keeps its own look unless asked.

- **Regions and structures:** PT Serif Bold, letterspaced capitals, dark ink
  with a soft pale outline; pale lettering (`light=True`) over dark areas.
  Bigger features get bigger type and wider spacing.
- **Follow the feature:** run the name along the ridge, basin or uplift it
  describes, curved where the feature curves. Two-line names use the same path
  with `offset=-1.4`.
- **Faults:** italic, upper and lower case, parallel to the fault line, not on
  top of it. Black line with a white casing, dashed where less certain.
- **No city labels** unless asked.
- **Callouts:** two lines on a semi-transparent panel, with an outlined arrow
  to a ringed point.
- **Nothing off the map:** the module stops with an error if a label would
  leave the frame or is too long for its path.
- Title, subtitle, legend and footer stay in Poppins.

## Default map labeling: a value at a location

Whenever a map shows a value at a named place (temperature, snowfall,
wind, rain total, ...), label it this way unless asked otherwise. The
reference implementation is the `# Labels --` block in
`blue-mountains-downslope-map/build_map.py`; copy it rather than
re-deriving it.

- **No dot or marker.** The place name is centered (`ha="center"`,
  `va="center"`) on the geographic point itself.
- **Name:** Poppins SemiBold, 12.5 pt, white, 0.9 pt black outline
  (`pe.withStroke(linewidth=0.9, foreground=(0, 0, 0, 0.85))`), written
  as `f" {name} "` on a black rounded box at 50% opacity:
  `bbox=dict(boxstyle="round,pad=0.04,rounding_size=0.25",
  facecolor="black", alpha=0.50, edgecolor="none")`. The tiny pad keeps the
  box short; the spaces around the name give the side padding.
- **Value:** centered just above the name (`ha="center"`, `va="bottom"`,
  offset up 7 pt with `offset_copy(..., y=7.0, units="points")`), Poppins
  Bold, 20 pt, white, thicker 2.2 pt black outline
  (`foreground=(0, 0, 0, 0.9)`), no box. Keep it short (`43°`, `58"`).
- **When there's no value** (e.g. no snow), show the name only, with no
  number.
- **Fewer, well-spaced labels.** Pick places so no box or number
  overlaps another; drop places that crowd a neighbor and say which were
  dropped. Where a label must stay but crowds something, nudge the whole
  label (name and value together) a few points up or down.
- **Clustered towns get one label.** For example, the Tri-Cities is one
  "Tri-Cities" label at the centroid of Kennewick, Pasco and Richland,
  showing the average of the three.
- **Sample the value** from the nearest native model/analysis grid point,
  not the resampled display raster.
- Fonts come from `/usr/share/fonts/truetype/google-fonts/`
  (`Poppins-SemiBold.ttf`, `Poppins-Bold.ttf`); a project's `setup.sh`
  should download them from google/fonts if missing.

## Pass snow card

When the mountain-snow skill is run for the passes and a graphic is wanted,
populate `pass-snow-graphic/` (see its README): pick the preset (e.g.
`cascade-passes`; `python build_graphic.py --list-presets`), forecast at its
points (`--show-preset <name>`), write a forecast JSON with `preset`,
`dates` and `values` per pass id, then `python build_graphic.py <file>.json`.

- **Always snow depth, not falling snow:** each row's `low`/`high` is the
  skill's estimated on-ground accumulation range, never new snowfall.
- **Always pass level** (highway summit), not the upper mountain, unless
  the request says otherwise.
- Missing highway shields: grab them from Wikipedia/Commons with
  `python fetch_shield.py <shield>`.

## Station rankings card: picking stations

Region presets live in `station-rankings-graphic/presets.json`; "Columbia
Basin" means the `columbia-basin` preset (NWS Pendleton counties minus
Deschutes, Jefferson, Wasco, Sherman, Crook; plus Adams, Grant WA, Whitman,
Garfield, Asotin, Baker; Klickitat only east of about Biggs Jct/Goldendale).
Fill a card with
`python fetch_obs.py --metric <wind_gust|low|high|rain|snow_depth> --preset <name>`;
it applies the rules below. Permanent station renames go in
`station-rankings-graphic/station_names.csv`.

When filling `station-rankings-graphic/` with observations (peak gusts,
temperatures, ...):

- **Subtitle:** once the full day is complete, show just the date
  (`Monday, December 28`), no time range. Partial days keep the range.
- **One station per 10 miles.** Walk the list from most to least extreme and
  skip any station within 10 miles of one already listed. Exception: the
  `lake-tahoe` and `tahoe-mammoth` presets use 2 miles (`spacing_mi`), and
  Ward Peak, Siberia, Mammoth Chair 1 and Mammoth Mountain Summit are always
  allowed on the latter (`spacing_exempt`).
- **Equal values** (as shown, whole mph etc.): favor airports, then other
  government stations (RAWS, DOTs, USDA-ARS, Reclamation, ...), then ski
  areas (incl. NWAC), then utilities, then everything else, with
  amateur/personal stations (CWOP, APRS, ham) last. Still tied: the station
  closer to KPSC wins. Amateur stations are allowed; they only lose ties.
- **Temperatures and rain: drop bad sensors** that are far off nearby
  stations (`fetch_obs.py`'s neighbor check). Gusts aren't checked: keep
  spiky ridge readings unless asked.
- **Temperatures: leave out railroad stations** (e.g. Union Pacific, MesoWest
  `UPR`, IDs like `UP###`). They're notoriously bad.
- For gusts, also read each METAR's `PK WND` remark, not just the gust
  group: it catches peaks between the 5-minute obs. Also check
  MesoWest's station table (`fetch_obs.py` does both, for every metric):
  api.weather.gov has gaps in mesonet feeds. MesoWest's sunset date is
  2026-12-31, and Synoptic isn't wanted as a replacement; after that, say when a card ran on api.weather.gov alone.
