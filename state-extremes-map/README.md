# State extremes map

Square map (2160 × 2160 PNG) of a year's hottest, coldest, wettest, snowiest
and driest spots in Washington, Oregon or British Columbia.

```bash
./setup.sh                                # once: packages and Poppins
python fetch_extremes.py WA 2026          # candidates for each extreme
python build_map.py washington-2026.json  # -> output/washington-2026.png

python fetch_extremes_bc.py 2026                  # BC: Environment Canada
python fetch_extremes_bc.py 2026 --snow-stations  # BC: provincial snow stations
python build_map.py british-columbia-2026.json    # or -us-units.json
```

`fetch_extremes.py` only lists candidates; pick them by hand and put them in
the JSON (`tiles` across the top, `labels` on the map; `dx`/`dy` nudge a label
in pixels; `"leader": true` ties a moved label to its point). `smooth` (degrees)
simplifies a fjord coast.

## Checking the candidates

- **Wettest** and **driest** are total precipitation: rain plus melted snow.
- **SNOTEL precipitation:** use the SNOTEL (AWDB) total. The ACIS copy drops
  days (Swift Creek 2026: 156.4" against 161.2").
- **Newer SNOTELs** such as Anthony Lake aren't in ACIS at all.
- **Missing days:** a dry or snow total can be low because reports are missing.
  Compare those days with nearby stations.
- **Temperatures:** compare the day with nearby stations.
- **RAWS** reach ACIS about two months late, so check late-year cold in the
  IEM `WA_DCP` / `OR_DCP` daily data.

## 2026 notes

- **Washington hottest:** Priest Rapids Dam (July 22), Chelan (July 23) and
  Hatton 9 SE (August 21) all reached 106°.
- **Washington driest:** Priest Rapids Dam is missing February 16, when nearby
  stations had 0.01–0.33". Next driest is Ephrata, 5.91".
- **Washington snowiest:** Paradise is missing 36 days. Its snow depth went from
  63" on December 18 to 103" on December 25 with no snowfall reported between.
- **Oregon coldest:** Anthony Lake −12.8°. West Eagle Meadows had −11.6° the
  same morning.
- **Oregon driest:** Powell Butte 6.4 SSW (CoCoRaHS) 4.94"; Redmond Airport 4.99".
- **BC wettest:** Palisade Lake (snow station 3A09P) is about 4,500 mm, added up
  from an unchecked gauge. Its months and big storms match Port Mellon. Orchid
  Lake's higher total is a December gauge glitch. The wettest Environment Canada
  station is Zeballos Muraude Creek, 3,978 mm with 55 days missing.
- **BC driest:** Dawson Creek's 119 mm was thrown out: its gauge read 0 in July
  and August while Fort St. John had about 90 mm. Kamloops Airport has two
  gauges, 133.7 mm (complete, used) and 128.7 mm (3 days missing).
- **BC snowiest:** Whistler Roundhouse is missing 118 days, mostly April to
  November but also 13 in December.
