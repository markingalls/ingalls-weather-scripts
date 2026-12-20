# Radar snow level rose

A 1080 x 1080 Ingalls Weather card of snow level and freezing level in
eight 45° sectors around one radar: the square, posting version of the
compass rose the `radar-snow` skill draws. You give it a small JSON file
with the skill's numbers.

Each wedge shows `F` (freezing level, bold) above `S` (snow level) in ft MSL,
shaded by the skill's confidence: **Clean** (green), **Low confidence**
(amber), **No usable data** (gray). The legend lists only the ones used.

```
./setup.sh                                  # once: matplotlib + Poppins
python build_graphic.py examples/kpdt.json  # -> output/kpdt.png
python build_graphic.py my.json -o rose.png
```

## JSON

```json
{
  "site": "KPDT",
  "place": "Pendleton, OR",
  "date": "Saturday, December 19",
  "time": "11:16 PT",
  "footer": "NEXRAD KPDT dual-pol correlation coefficient · 4 tilts",
  "sectors": [
    {"f": 4800, "s": 2900, "status": "clean"},
    {"f": 4800, "s": 2400, "status": "clean"},
    {"f": 4200, "s": 2200, "status": "low"},
    {"f": 4400, "s": "<=2300", "status": "low"},
    {"f": 4400, "s": "<=2700", "status": "low"},
    {"f": 4400, "s": 2600, "status": "clean"},
    {"f": 4900, "s": 2700, "status": "clean"},
    {"f": 4400, "s": 2400, "status": "clean"}
  ]
}
```

| Key | Default | |
|---|---|---|
| `site` | (required) | radar ID, shown in the center and the kicker |
| `place` | none | added to the kicker (`KPDT · PENDLETON, OR`) |
| `date`, `time` | none | subtitle `date · time`; `time` also goes under the site in the center. Volume scan start time, local, 24-hour, with the skill's zone label (`11:16 PT`) |
| `title` | `Radar derived snow & freezing levels` | big title |
| `subtitle`, `kicker` | built from the above | override either line |
| `footer` | `NEXRAD dual-pol correlation coefficient` | bottom left: source; `SAMPLE DATA` when made up |
| `caption` | `F freezing level · S snow level · ft MSL` | bottom right |
| `sectors` | (required) | exactly 8, **clockwise from north**: 0–45°, 45–90°, ... 315–360° |

Each sector:

- `f`, `s`: a number (rounded to 100 ft, shown `4,800`), a bound as text
  (`"<=2700"` → `≤2,700`, `">=4400"` → `≥4,400`), or a flag word
  (`"cluttered"`, `"no data"`), shown smaller.
- `flag`: one flag for the whole wedge in place of both lines
  (`no snow`, `too cluttered`, `no precip`, `no data`).
- `status`: `clean`, `low` or `none` (the skill's teal / amber / gray also work).

## Examples

- `examples/kpdt.json`: KPDT, 2026-12-19 11:16 PT, from the skill.
- `examples/flags.json`: made-up numbers that show every flag and status.

## Runs

Put the values from each `radar-snow` run in `runs/<site>-<date>-<HHMM>.json`
(e.g. `runs/katx-2026-12-19-1630.json`). `runs/` and `output/` are
gitignored: they're per-event data and images, not source.

```
python build_graphic.py runs/katx-2026-12-19-1630.json   # -> output/katx-2026-12-19-1630.png
```
