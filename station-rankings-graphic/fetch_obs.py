"""Pull today's station observations for a region preset from api.weather.gov
(plus MesoWest for gaps) and write a station-rankings card JSON
(see README.md, "Fetching observations").

    python fetch_obs.py --metric wind_gust          # peak gusts, today so far
    python fetch_obs.py --metric low                # coldest temperatures
    python fetch_obs.py --metric high               # warmest temperatures
    python fetch_obs.py --metric rain               # rain totals since 00:00
    python fetch_obs.py --metric snow_depth         # latest snow depth
    python fetch_obs.py --metric low --date 2026-12-21 -o lows.json
    python build_graphic.py examples/columbia-basin-lows-2026-12-21.json

Station picking (CLAUDE.md, "Station rankings card: picking stations"):
- stations in the preset's counties only (from each station's NWS county);
- temperatures leave out railroad stations (Union Pacific), which are
  notoriously bad;
- api.weather.gov values come from every observation in the window, plus
  the METAR remarks: "PK WND" for gusts, the 6-hour max/min groups for
  temperatures, the hourly "P" groups for airport rain, "4/sss" for snow depth;
- for today (and past days for gusts and temperatures), stations that could make the card (or that api.weather.gov had
  no value for) are also checked against MesoWest's station table, which
  fills the gaps api.weather.gov has in some mesonet feeds; the more
  extreme value wins;
- temperature and rain values far off their neighbors' median are dropped as
  bad sensors (neighbor_check); gusts are not checked;
- one station per 10 miles (or the preset's spacing_mi, or --spacing): walking
  from most to least extreme, a station closer than that to one already
  listed is skipped (stations in the preset's spacing_exempt never are);
- equal values (as shown on the card): airports, then other government,
  then ski areas, then utilities, then other, then amateur (CWOP/APRS);
  still tied, the station closer to KPSC wins.
"""
import argparse
import concurrent.futures as cf
import csv
import html
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://api.weather.gov"
HEADERS = {"User-Agent": "(ingallswx.com, contact@ingallswx.com)", "Accept": "application/geo+json"}
TZ = ZoneInfo("America/Los_Angeles")
KPSC = (46.2647, -119.1190)
SPACING_MI = 10.0  # default; a preset's spacing_mi or --spacing overrides it
AIRPORT_ID = re.compile(r"K[A-Z0-9]{3}")

# sign: +1 ranks highest first, -1 lowest first. margin: how close to the
# cutoff (in the metric's units) a station must be to get a MesoWest check.
METRICS = {
    "wind_gust": dict(card="wind_gust", units="mph", sign=1, decimals=0, margin=15, file="gusts",
                      title="Peak Wind Gusts", what="Strongest gusts", fmt="{:.0f} mph"),
    "high": dict(card="temperature", units="F", sign=1, decimals=0, margin=12, file="highs",
                 title="Warmest Temperatures", what="Highest temperatures", fmt="{:.0f}°F"),
    "low": dict(card="temperature", units="F", sign=-1, decimals=0, margin=12, file="lows",
                title="Coldest Temperatures", what="Lowest temperatures", fmt="{:.0f}°F"),
    "rain": dict(card="rain", units="in", sign=1, decimals=2, margin=0.5, file="rain",
                 title="Rain Totals", what="Precipitation", fmt='{:.2f}"'),
    "snow_depth": dict(card="snow_depth", units="in", sign=1, decimals=0, margin=12, file="snow-depth",
                       title="Snow Depth", what="Latest snow depth reports", fmt='{:.0f}"'),
}

# (rank in ties, label) by data provider; first match wins.
CLASSES = [
    (0, "NWS", ["ASOS", "AWOS"]),
    (1, "RAWS", ["RAWS"]),
    (1, "ODOT", ["ODOT"]),
    (1, "WSDOT", ["WA DOT"]),
    (1, "ITD", ["ITD"]),
    (1, "USBR", ["AGRIMET"]),
    (1, "USDA-ARS", ["CPCRC"]),
    (1, "Hanford", ["HMMN"]),
    (1, "NRCS", ["SNOTEL", "SCAN"]),
    (1, "NOAA", ["CRN", "HADS", "NOS", "WFO"]),
    (1, "Caltrans", ["CALTRANS"]),
    (1, "NASA/JPL", ["JPLNASA"]),
    (2, "Palisades Tahoe", ["MESOWEST:TAHOE"]),
    (2, "Mammoth Mountain", ["MESOWEST:MAMMOTH"]),
    (2, "NWAC", ["NWAVAL", "AVALANCHE"]),
    (3, "PacifiCorp", ["PACIFICORP"]),
    (3, "Avista", ["AVISTA"]),
    (3, "PGE", ["PGN"]),
    (3, "PG&E", ["MESOWEST:PGE"]),
    (3, "Liberty Utilities", ["LIBERTY"]),
    (3, "NV Energy", ["NV-ENERGY"]),
    (3, "SCE", ["SC-EDISON"]),
    (4, "Union Pacific", ["UPR"]),
    (5, "CWOP", ["APRSWXNET"]),
]
AMATEUR_ID = re.compile(r"^([CDEFG]\d{4}|AX\d{3}|APRS_)")
RAILROAD_ID = re.compile(r"^U[PR]\d{3}$")
SNOW_PROVIDERS = ("SNOTEL", "NWAVAL", "AVALANCHE", "SNOWNET")


def classify(sid, providers):
    p = " ".join(providers).upper()
    if AIRPORT_ID.fullmatch(sid):
        return 0, "NWS"
    for rank, label, keys in CLASSES:
        if any(k in p for k in keys):
            return rank, label
    if AMATEUR_ID.match(sid):
        return 5, "CWOP"
    return 4, (providers[-1].split(":")[-1] if providers and providers[-1] else "Other")


def is_railroad(station):
    return RAILROAD_ID.match(station["id"]) or "UPR" in " ".join(station["providers"]).upper()


def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(h))


def get(url, **params):
    for attempt in range(4):
        try:
            r = requests.get(url, params=params or None, headers=HEADERS, timeout=60)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
    return None


def preset_stations(preset):
    out = []
    url = f"{API}/stations?state={','.join(preset['states'])}&limit=500"
    while url:
        j = get(url)
        if not j or not j["features"]:
            break
        for f in j["features"]:
            p = f["properties"]
            county = (p.get("county") or "").rsplit("/", 1)[-1]
            zone = (p.get("forecast") or "").rsplit("/", 1)[-1]
            if county not in preset["counties"]:
                continue
            if "zones" in preset and zone not in preset["zones"]:
                continue
            lon, lat = f["geometry"]["coordinates"]
            if lon < preset.get("zone_west_of_cutoff", {}).get(zone, -999):
                continue  # e.g. the Sierra west slope below the Tahoe crest
            if lon < preset.get("west_of_cutoff", {}).get(county, -999):
                continue  # e.g. western Klickitat: Gorge/Cascade-side weather
            out.append(dict(id=p["stationIdentifier"], name=p["name"], lat=lat, lon=lon,
                            elev_m=(p.get("elevation") or {}).get("value"), county=county,
                            providers=p.get("dataProviders") or [p.get("provider") or ""]))
        url = j.get("pagination", {}).get("next")
    return out


# ---------- api.weather.gov ----------
def to_mph(q):
    v = (q or {}).get("value")
    if v is None:
        return None
    unit = q.get("unitCode", "")
    if unit.endswith("m_s-1"):
        return v * 2.236936
    if unit.endswith("kn") or unit.endswith("kt"):
        return v * 1.150779
    return v / 1.609344  # km_h-1


def to_f(q):
    v = (q or {}).get("value")
    if v is None:
        return None
    return v if q.get("unitCode", "").endswith("degF") else v * 9 / 5 + 32


PK_WND = re.compile(r"\bPK WND (\d{3})(\d{2,3})/(\d{2})?(\d{2})\b")
SIX_HR = re.compile(r"\s([12])([01])(\d{3})(?=\s)")  # 1snTTT max, 2snTTT min, tenths °C
HOURLY_P = re.compile(r"\sP(\d{4})(?=\s|$)")
SNOW_DEPTH = re.compile(r"\s4/(\d{3})(?=\s|$)")


def remarks(raw):
    i = raw.find(" RMK ")
    return " " + raw[i + 4:] + " " if i >= 0 else ""


def better(metric, a, b):
    """True if value a is more extreme than b for this metric."""
    return METRICS[metric]["sign"] * (a - b) > 0


def api_value(metric, station, start, end):
    """(value, time) for the window from api.weather.gov, or None."""
    j = get(f"{API}/stations/{station['id']}/observations",
            start=start.strftime("%Y-%m-%dT%H:%M:%SZ"), end=end.strftime("%Y-%m-%dT%H:%M:%SZ"), limit=500)
    feats = (j or {}).get("features", [])
    best = None

    def offer(v, t):
        nonlocal best
        if v is not None and (best is None or better(metric, v, best[0])):
            best = (v, t)

    if metric == "rain":
        total, seen = 0.0, False
        for f in feats:
            p = f["properties"]
            raw = p.get("rawMessage") or ""
            if " SLP" not in raw:  # routine hourly METARs only; a SPECI's P overlaps the next routine one
                continue
            m = HOURLY_P.search(remarks(raw))
            if m:
                total += int(m.group(1)) / 100
                seen = True
            elif raw:
                seen = True  # no P group: no measurable precip that hour
        return (total, end) if seen else None

    if metric == "snow_depth":
        latest = None
        for f in feats:
            p = f["properties"]
            m = SNOW_DEPTH.search(remarks(p.get("rawMessage") or ""))
            t = datetime.fromisoformat(p["timestamp"])
            if m and (latest is None or t > latest[1]):
                latest = (float(int(m.group(1))), t)
        return latest

    for f in feats:
        p = f["properties"]
        t = datetime.fromisoformat(p["timestamp"])
        raw = p.get("rawMessage") or ""
        if metric == "wind_gust":
            offer(to_mph(p.get("windGust")), t)
            m = PK_WND.search(raw)
            if m:
                hh = int(m.group(3)) if m.group(3) else t.hour
                pt = t.replace(hour=hh, minute=int(m.group(4)), second=0)
                if pt > t:  # minute-only remark from the previous hour
                    pt -= timedelta(hours=1)
                if pt >= start:
                    offer(int(m.group(2)) * 1.150779, pt)
        else:  # high / low
            offer(to_f(p.get("temperature")), t)
            if t - timedelta(hours=6) >= start - timedelta(minutes=10):  # 6-hour group inside the window
                for kind, sgn, tenths in SIX_HR.findall(remarks(raw)):
                    if (kind == "1") == (metric == "high"):
                        c = (-1 if sgn == "1" else 1) * int(tenths) / 10
                        offer(c * 9 / 5 + 32, t)
    return best


# ---------- MesoWest ----------
MESOWEST = "https://mesowest.utah.edu/cgi-bin/droman/meso_table_mesodyn.cgi"
MW_DATE = re.compile(r"Most Recent Weather Conditions at: (\d{2})/(\d{2})/(\d{4})")
MW_SUMMARY = {  # summary row label -> column (0 = max since 0:00, 1 = min since 0:00)
    "wind_gust": (r"(?:[\d.]+m )?Wind Gust", 0),
    "high": (r"(?:[\d.]+m )?Temperature", 0),
    "low": (r"(?:[\d.]+m )?Temperature", 1),
}
MW_RAIN = re.compile(r"\nPrecipitation since local midnight\n([\d.]+)\s*in\n")


def mesowest_today(metric, sid, day):
    """(value, local datetime) for today from MesoWest's station table, or None."""
    try:
        r = requests.get(MESOWEST, params=dict(stn=sid, unit=0, time="LOCAL", day1=0, hour1="00",
                                               hours=24, past=0, order=1),
                         headers={"User-Agent": HEADERS["User-Agent"]}, timeout=60)
    except requests.RequestException:
        return None
    if r.status_code != 200 or "Max Since 0:00" not in r.text:
        return None
    page = html.unescape(r.text)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", r.text))
    text = "\n" + "\n".join(l.strip() for l in text.splitlines() if l.strip()) + "\n"
    d = MW_DATE.search(text)
    if not d or (int(d.group(3)), int(d.group(1)), int(d.group(2))) != (day.year, day.month, day.day):
        return None

    def at(hh, mm):
        return datetime(day.year, day.month, day.day, int(hh), int(mm), tzinfo=TZ)

    if metric in MW_SUMMARY:
        label, col = MW_SUMMARY[metric]
        summary = text[:text.find("Tabular Listing")]
        m = re.search(rf"\n{label}\n[^\n]*\n(-?[\d.]+) at (\d+):(\d+)\n(-?[\d.]+) at (\d+):(\d+)\n", summary)
        if not m:
            return None
        v, hh, mm = m.group(1 + 3 * col), m.group(2 + 3 * col), m.group(3 + 3 * col)
        return float(v), at(hh, mm)

    if metric == "rain":
        m = MW_RAIN.search(text)
        return (float(m.group(1)), datetime.now(TZ)) if m else None

    if metric == "snow_depth":  # latest non-empty "Snow depth" in the table
        table = page[page.find("Tabular Listing"):]
        hdr = None
        for chunk in re.split(r"<tr[^>]*>", table, flags=re.I)[1:]:
            cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip()
                     for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", chunk, re.S | re.I)]
            if not cells:
                continue
            if hdr is None:
                hdr = cells
                col = next((i for i, h in enumerate(hdr) if h.lower().startswith("snow depth")), None)
                if col is None:
                    return None
                continue
            if re.fullmatch(r"\d{1,2}:\d{2}", cells[0]) and col < len(cells) and re.fullmatch(r"[\d.]+", cells[col]):
                return float(cells[col]), at(*cells[0].split(":"))  # rows run newest first
        return None
    return None


MW_PAST = re.compile(r"\nWeather Conditions at: (\d{2})/(\d{2})/(\d{4}) (\d{1,2}):(\d{2})")


def mesowest_past(metric, sid, day):
    """(value, local datetime) for a past day, or None: the 24-hour max/min
    columns of the table ending 00:00 the next day. Gusts and temperatures only."""
    if metric not in MW_SUMMARY:
        return None
    nxt = day + timedelta(days=1)
    try:
        r = requests.get(MESOWEST, params=dict(stn=sid, unit=0, time="LOCAL", year1=nxt.year, month1=nxt.month,
                                               day1=nxt.day, hour1=0, hours=24, past=1, order=1),
                         headers={"User-Agent": HEADERS["User-Agent"]}, timeout=60)
    except requests.RequestException:
        return None
    if r.status_code != 200 or "24 Hour Maximum" not in r.text:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "\n", r.text))
    text = "\n" + "\n".join(l.strip() for l in text.splitlines() if l.strip()) + "\n"
    d = MW_PAST.search(text)
    if not d:
        return None
    mo, dd, yy, hh, mm = map(int, d.groups())
    latest = datetime(yy, mo, dd, hh, mm, tzinfo=TZ)
    day_start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    if not day_start <= latest <= day_start + timedelta(days=1):
        return None
    label, col = MW_SUMMARY[metric]
    summary = text[:text.find("Tabular Listing")]
    # rows: current, max since 0:00, min since 0:00, 24 h max, 24 h min ("-" when empty)
    m = re.search(rf"\n{label}\n[^\n]*\n[^\n]*\n[^\n]*\n(-?[\d.]+) at (\d+):(\d+)\n(-?[\d.]+) at (\d+):(\d+)\n",
                  summary)
    if not m:
        return None
    v, h, mi = float(m.group(1 + 3 * col)), int(m.group(2 + 3 * col)), int(m.group(3 + 3 * col))
    t = day_start.replace(hour=h, minute=mi)
    if t > latest:  # the station went quiet and this reading is from the day before
        return None
    return v, t


# ---------- neighbor check (temperature, rain) ----------
NEIGHBOR_MI = 25
NEIGHBOR_MIN = 3
TEMP_ELEV_FT = 1500   # temperature neighbors must be within this much elevation
TEMP_OFF_F = 12       # a temperature this far past the neighbors' median is dropped
RAIN_OFF = lambda med: 3 * med + 0.5  # rain above this (inches) is dropped


def neighbor_check(metric, rows, n_check):
    """Mark rows whose value is far off the median of nearby stations. Only the
    first n_check rows (the ones that could make the card) are checked;
    returns the ids dropped, with a reason."""
    if metric not in ("high", "low", "rain"):
        return {}
    sign = METRICS[metric]["sign"]
    dropped = {}
    for r in rows[:n_check]:
        for radius in (NEIGHBOR_MI, 2 * NEIGHBOR_MI):  # widen once where stations are sparse
            nb = []
            for o in rows:
                if o is r or miles((r["lat"], r["lon"]), (o["lat"], o["lon"])) > radius:
                    continue
                if metric != "rain":
                    if r["elev_m"] is None or o["elev_m"] is None or abs(r["elev_m"] - o["elev_m"]) * 3.28084 > TEMP_ELEV_FT:
                        continue
                nb.append(o["value"])
            if len(nb) >= NEIGHBOR_MIN:
                break
        if len(nb) < NEIGHBOR_MIN:
            continue
        nb.sort()
        med = nb[len(nb) // 2] if len(nb) % 2 else (nb[len(nb) // 2 - 1] + nb[len(nb) // 2]) / 2
        if metric == "rain":
            bad = r["value"] > RAIN_OFF(med)
        else:
            bad = sign * (r["value"] - med) > TEMP_OFF_F
        if bad:
            dropped[r["id"]] = f"neighbor check: {METRICS[metric]['fmt'].format(r['value'])} vs median " \
                               f"{METRICS[metric]['fmt'].format(med)} of {len(nb)} within {radius} mi"
    return dropped


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--metric", default="wind_gust", choices=list(METRICS))
    ap.add_argument("--preset", default="columbia-basin")
    ap.add_argument("--date", help="local date, YYYY-MM-DD (default today); window is 00:00 to now or 24:00")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--spacing", type=float, help="miles between listed stations (default: the preset's spacing_mi, or 10)")
    ap.add_argument("--all-csv", help="also write every station's value, rank order and skip reason here")
    ap.add_argument("-o", "--output", help="card JSON path (default examples/<preset>-<metric>-<date>.json)")
    args = ap.parse_args()
    metric, M = args.metric, METRICS[args.metric]
    sign = M["sign"]

    presets = json.load(open(os.path.join(HERE, "presets.json")))
    preset = presets[args.preset]
    spacing = args.spacing if args.spacing is not None else preset.get("spacing_mi", SPACING_MI)
    with open(os.path.join(HERE, "station_names.csv"), newline="") as f:
        renames = [r for r in csv.DictReader(f) if r.get("id")]
    names = {r["id"].strip(): r["name"].strip() for r in renames}
    elevs = {r["id"].strip(): float(r["elev_ft"]) for r in renames if r.get("elev_ft")}  # corrections

    now = datetime.now(TZ)
    day = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else now.date()
    today = day == now.date()
    start_l = datetime(day.year, day.month, day.day, tzinfo=TZ)
    end_l = min(now, start_l + timedelta(days=1))
    start, end = start_l.astimezone(timezone.utc), end_l.astimezone(timezone.utc)

    stations = preset_stations(preset)
    if metric in ("high", "low"):
        rr = [s["id"] for s in stations if is_railroad(s)]
        stations = [s for s in stations if not is_railroad(s)]
        print(f"left out {len(rr)} railroad stations")
    print(f"{len(stations)} stations in {args.preset}; {metric} {start_l:%Y-%m-%d %H:%M}-{end_l:%H:%M} {end_l:%Z}")
    with cf.ThreadPoolExecutor(8) as ex:
        vals = list(ex.map(lambda s: api_value(metric, s, start, end), stations))

    if today or metric in MW_SUMMARY:
        mesowest = mesowest_today if today else mesowest_past
        known = sorted((v[0] for v in vals if v), key=lambda x: -sign * x)
        cutoff = known[args.limit - 1] if len(known) >= args.limit else (0 if sign > 0 else 200)
        floor = cutoff - sign * M["margin"]

        def worth_checking(s, v):
            if AIRPORT_ID.fullmatch(s["id"]):
                return False  # airports: the METAR remarks already cover the gaps
            if metric == "snow_depth" and not any(k in " ".join(s["providers"]).upper() for k in SNOW_PROVIDERS):
                return False  # only snow networks report depth
            return v is None or sign * (v[0] - floor) >= 0

        check = [i for i, (s, v) in enumerate(zip(stations, vals)) if worth_checking(s, v)]
        print(f"checking {len(check)} stations against MesoWest (near the {M['fmt'].format(cutoff)} cutoff, or no value)")
        with cf.ThreadPoolExecutor(4) as ex:
            mw = list(ex.map(lambda i: mesowest(metric, stations[i]["id"], day), check))
        if check and not any(mw):
            print("WARNING: no usable MesoWest data (its sunset date was 2026-12-31); this card is api.weather.gov"
                  " alone and can miss peaks from mesonet stations")
        tol = 0.005 if metric == "rain" else 0.5
        for i, m in zip(check, mw):
            if m and (vals[i] is None or sign * (m[0] - vals[i][0]) > tol):
                if vals[i] is not None and sign * (m[0] - cutoff) >= 0:
                    print(f"  MesoWest {stations[i]['id']:7s} {M['fmt'].format(m[0])} at {m[1]:%H:%M}"
                          f" (api.weather.gov: {M['fmt'].format(vals[i][0])})")
                vals[i] = (m[0], m[1], "MesoWest")
    else:
        print(f"past date: MesoWest isn't checked for {metric}")

    rows = []
    for s, v in zip(stations, vals):
        if not v:
            continue
        rank, label = classify(s["id"], s["providers"])
        rows.append(dict(s, value=round(v[0], M["decimals"]), time=v[1], cls=rank, source=label,
                         via=v[2] if len(v) > 2 else "api.weather.gov",
                         d_psc=miles((s["lat"], s["lon"]), KPSC)))
    rows.sort(key=lambda r: (-sign * r["value"], r["cls"], r["d_psc"]))

    dropped = neighbor_check(metric, rows, n_check=6 * args.limit)
    for r in rows:
        if r["id"] in dropped:
            r["status"] = dropped[r["id"]]
            print(f"  drop {r['id']:7s} {r['name']} ({dropped[r['id']]})")

    picked = []
    for r in rows:
        if r["id"] in dropped:
            continue
        if len(picked) == args.limit:
            r["status"] = "below cutoff"
            continue
        near = next((p for p in picked if miles((r["lat"], r["lon"]), (p["lat"], p["lon"])) < spacing), None)
        if near and r["id"] not in preset.get("spacing_exempt", []):
            d = miles((r["lat"], r["lon"]), (near["lat"], near["lon"]))
            r["status"] = f"within {d:.1f} mi of {near['id']}"
            print(f"  skip {r['id']:7s} {M['fmt'].format(r['value']):>7s} {r['name']} ({d:.1f} mi from {near['id']})")
            continue
        r["status"] = "listed"
        picked.append(r)

    if args.all_csv:
        with open(args.all_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "name", "county", "source", metric, "time", "via", "status"])
            for r in rows:
                w.writerow([r["id"], r["name"], preset["counties"][r["county"]], r["source"], r["value"],
                            r["time"].astimezone(TZ).strftime("%H:%M"), r["via"], r["status"]])

    entries = []
    for r in picked:
        name = names.get(r["id"]) or re.sub(r"^[A-Z]{1,2}\d{4} ", "", r["name"]).title()  # drop CWOP "DW5434 " prefix
        elev = elevs.get(r["id"]) or (r["elev_m"] * 3.28084 if r["elev_m"] is not None else None)
        ft = f" · {round(elev / 10) * 10:,} ft" if elev is not None else ""
        t = r["time"].astimezone(TZ)
        when = "" if metric == "rain" else f" · {t:%H:%M %Z}"  # a rain total has no single time
        entries.append({"name": name, "id": r["id"],
                        "detail": f"{preset['counties'][r['county']]} · {r['source']}{ft}{when}",
                        "value": r["value"]})
        print(f"{r['id']:7s} {M['fmt'].format(r['value']):>7s}  {t:%H:%M}  {r['source']:10s} {name}")

    end_txt = f"{end_l:%H:%M}"
    date_txt = f"{start_l:%A, %B} {start_l.day}"
    if end_l == start_l + timedelta(days=1):  # full day: the date says it all
        subtitle = date_txt
    elif metric == "snow_depth":
        subtitle = f"{M['what']} as of {end_txt} {end_l:%Z} · {date_txt}"
    else:
        subtitle = f"{M['what']} 00:00\u2013{end_txt} {end_l:%Z} · {date_txt}"
    card = {
        "metric": M["card"], "units": M["units"], "order": "desc" if sign > 0 else "asc",
        "kicker": preset["kicker"],
        "title": M["title"] + (" Today" if today and metric != "snow_depth" else ""),
        "subtitle": subtitle,
        "footer": "Source: NWS + MesoWest" if any(r["via"] == "MesoWest" for r in picked) else "Source: NWS",
        "scale_note": "",
        "entries": entries,
    }
    out = args.output or os.path.join(HERE, "examples", f"{args.preset}-{M['file']}-{day}.json")
    with open(out, "w") as f:
        json.dump(card, f, indent=2, ensure_ascii=False)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
