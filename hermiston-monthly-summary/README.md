# Hermiston Monthly Summary

Generates a square (1600x1600) monthly weather summary graphic for the
Hermiston, OR station, from the **Hermiston Weather** Google Sheet. It shows
the same set of figures as the monthly text posts on Mastodon:

- Temperature, dew point, humidity, wind speed, pressure -- month low (with
  date), monthly mean, month high (with date)
- Peak solar radiation
- Precipitation -- max rate, wettest day, monthly total
- Lightning -- most strikes in a day, total strikes
- Snow -- snowiest day, max depth, total new snow
- Air quality (AQI) -- best, mean, worst

Each tile is filled with the **exact cell color the sheet uses for that
value** (and the sheet's own black/white text color for it), read straight
from the exported workbook -- extremes take the color of the day cell they
came from, means and totals take the color of the sheet's `Summary` row. So
the graphic always matches the sheet's color scales, including the EPA AQI
categories.

The sheet stores US units (°F, mph, in); the graphic leads with metric (°C,
km/h, mm, cm), as the text posts do, with the US value underneath.

## Files

- `build_graphic.py` -- reads one month's tab from the exported workbook
  and renders `hermiston_summary_<month>_<year>.png`.
- `requirements.txt` / `setup.sh` -- Python deps and the Poppins font.

## Usage

1. In Google Sheets, open **Hermiston Weather** and choose *File ->
   Download -> Microsoft Excel (.xlsx)*. Save it here as
   `hermiston_weather.xlsx` (it's gitignored).
2. Render:

```bash
bash setup.sh                       # first time / fresh environment only
python3 build_graphic.py            # defaults to last month's tab
python3 build_graphic.py --sheet "November 2026"
python3 build_graphic.py --xlsx ~/Downloads/Hermiston\ Weather.xlsx --sheet "October 2026"
```

## Notes

- Ties are labeled with both dates (`Nov 5 & 8`) or, for three or more,
  a day count (`6 days`).
- Trace precip (`T`) is treated as zero when picking the wettest day.
- The sheet's `Summary` row note (`Days w/o data: N, ...`) is added to the
  footer only when any of those counts is nonzero.
- The snow-total and lightning-total `Summary` cells can be formulas
  (`=SUM(...)`) that openpyxl can't evaluate; those are summed from the
  daily cells instead, still colored by the `Summary` cell.
